"""Resume context for personalised interview questions. Pure Python, no LLM calls.

Only identity-masked text leaves this module (mask_identity() from app/parser.py), and
only short, job-relevant snippets are returned. Whole sections about interests, volunteering,
languages and personal details are dropped first, because those are the cues that let a
model infer a candidate's demographics even after names are removed.
"""
import re

from ..parser import SKILL_ALIASES, _skill_in_text, mask_identity

MAX_SNIPPETS = 6
MAX_SNIPPET_CHARS = 300
MIN_WORDS = 30

_DROP_HEADINGS = re.compile(
    r"^\s*(interests?|hobbies|volunteer\w*|languages?|references?|personal( details| information)?|"
    r"activities|extracurricular\w*|awards?|social|community|religion|nationality|pronouns?)\b.*$",
    re.I,
)
_STRICT_HEADING = re.compile(r"^\s*[A-Z][A-Z &/]{2,40}:?\s*$")  # all-caps only, e.g. "SKILLS"


def _drop_sensitive_sections(text: str) -> str:
    """Remove a sensitive section's body, up to the next heading that is not sensitive.

    A line that merely looks like a heading (e.g. "Hiking" under HOBBIES) must not end the
    skip, so only a non-sensitive heading restarts keeping lines.
    """
    kept, skipping = [], False
    for line in text.splitlines():
        if _DROP_HEADINGS.match(line):
            skipping = True
        elif skipping and _STRICT_HEADING.match(line):
            # Ends a skipped section only on a clear, all-caps heading such as "SKILLS",
            # so an ordinary body line like "Hiking" stays inside the skipped section.
            skipping = False
        if not skipping:
            kept.append(line)
    return "\n".join(kept)


def _snippets(text: str, skills: list[str]) -> list[str]:
    units = [u.strip(" \t-•*") for u in re.split(r"\n+|(?<=[.!?])\s+", text)]
    scored = []
    for u in units:
        if not u or len(u) < 20:
            continue
        # Skills lists ("Python, SQL, Docker, AWS") match many skills but describe no experience.
        if u.count(",") >= 2 and len(u.split()) < 12:
            continue
        hits = sum(1 for s in skills if _skill_in_text(s, u))
        if hits:
            scored.append((hits, u[:MAX_SNIPPET_CHARS]))
    scored.sort(key=lambda t: -t[0])
    return [u for _, u in scored[:MAX_SNIPPETS]]


def build_context(application) -> dict:
    """Return the resume evidence an interview may use, or {} if there is nothing usable."""
    if application is None or not application.resume_text:
        return {}
    cand = application.candidate
    masked = mask_identity(application.resume_text, cand.name, cand.email, cand.phone)
    if len(masked.split()) < MIN_WORDS:
        return {}
    cleaned = _drop_sensitive_sections(masked)
    job = application.job
    required = list(job.required_skills or [])
    nice = list(job.nice_skills or [])
    matched = [s for s in required + nice if _skill_in_text(s, cleaned)]
    missing = [s for s in required if s not in matched]
    return {
        "skills_matched": matched,
        "skills_missing": missing,
        "years_experience": (application.parsed or {}).get("years_experience", 0),
        "evidence": _snippets(cleaned, required + nice),
    }


def plan_competencies(job, n: int) -> list[str]:
    """Competency for each question, cycling the job's required then nice-to-have skills.

    Code decides what each question tests, so every candidate for a job is asked about
    the same competencies in the same order. Returns [] when there is no job.
    """
    if job is None:
        return []
    pool = list(job.required_skills or []) + list(job.nice_skills or [])
    if not pool:
        return [""] * n
    return [pool[i % len(pool)] for i in range(n)]


__all__ = ["build_context", "plan_competencies", "SKILL_ALIASES"]
