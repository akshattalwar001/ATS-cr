import re
from pathlib import Path

from .textlimits import clean

SKILL_ALIASES = {
    "javascript": ["javascript", "js", "ecmascript"],
    "typescript": ["typescript", "ts"],
    "python": ["python"],
    "java": ["java"],
    "c#": ["c#", "csharp", ".net", "dotnet"],
    "sql": ["sql", "postgresql", "postgres", "mysql", "sqlite"],
    "react": ["react", "reactjs", "react.js"],
    "node": ["node", "nodejs", "node.js"],
    "aws": ["aws", "amazon web services"],
    "docker": ["docker", "containers"],
    "kubernetes": ["kubernetes", "k8s"],
    "git": ["git", "github", "gitlab"],
    "excel": ["excel", "spreadsheets"],
    "communication": ["communication", "stakeholder"],
    "sales": ["sales", "business development"],
    "recruiting": ["recruiting", "recruitment", "talent acquisition", "sourcing"],
    "accounting": ["accounting", "bookkeeping", "gaap"],
    "marketing": ["marketing", "seo", "campaigns"],
    "figma": ["figma"],
    "ux": ["ux", "user experience", "usability"],
    "machine learning": ["machine learning", "ml", "deep learning"],
    # AI engineering
    "llm": ["llm", "llms", "large language model", "large language models", "gpt", "claude",
            "openai", "anthropic", "gemini", "llama"],
    "rag": ["rag", "retrieval augmented generation", "retrieval-augmented generation",
            "vector database", "vector db", "embeddings", "pinecone", "faiss", "chromadb"],
    "prompt engineering": ["prompt engineering", "prompt design", "prompting"],
    "agents": ["agentic", "ai agents", "ai agent", "langgraph", "crewai", "autogen", "multi-agent"],
    "langchain": ["langchain", "llamaindex", "llama index"],
    # Web
    "rest api": ["rest api", "rest apis", "restful", "fastapi", "flask", "django", "express"],
    # Cloud and DevOps
    "cloud": ["aws", "amazon web services", "azure", "gcp", "google cloud"],
    "azure": ["azure"],
    "gcp": ["gcp", "google cloud"],
    "ci/cd": ["ci/cd", "ci cd", "continuous integration", "github actions", "jenkins",
              "gitlab ci", "azure devops"],
    "terraform": ["terraform", "infrastructure as code", "iac"],
    "monitoring": ["monitoring", "prometheus", "grafana", "cloudwatch", "datadog", "observability"],
    "testing": ["testing", "pytest", "unit tests", "unit testing", "jest"],
}

EDU_RANK = {"": 0, "highschool": 1, "bachelor": 2, "master": 3, "phd": 4}
EDU_PATTERNS = [
    ("phd", r"\b(ph\.?d|doctorate|doctoral)\b"),
    ("master", r"\b(master'?s?|m\.?sc|m\.?s\.?|mba|m\.?tech)\b"),
    ("bachelor", r"\b(bachelor'?s?|b\.?sc|b\.?s\.?|b\.?a\.?|b\.?e\.?|b\.?tech|undergraduate degree)\b"),
]

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"(?:\+?\d[\d \t\xa0().-]{8,}\d)")  # one line; use find_phone(), which skips year ranges
YEARS_RE = re.compile(r"(\d{1,2})(?:\.\d)?\s*\+?\s*(?:years|yrs)", re.I)
RANGE_RE = re.compile(r"((?:19|20)\d{2})\s*[-–to]+\s*((?:19|20)\d{2}|present|current)", re.I)


def extract_text(path: str) -> str:
    """The resume's text, without null characters."""
    return clean(_read_text(path))


def _read_text(path: str) -> str:
    ext = Path(path).suffix.lower()
    if ext in (".pdf", ".docx"):
        # Visible text only: hidden keywords (white, tiny or off-page text) must not raise a score.
        from .screening import document
        return document.visible_text(path)
    if ext in (".txt", ".md"):
        return Path(path).read_text(errors="ignore")
    if ext in (".jpg", ".jpeg"):  # recruiter uploads only (specs/010): local OCR, never an AI
        from . import ocr
        return ocr.image_text(path)
    raise ValueError(f"Unsupported resume type: {ext}")


def _skill_in_text(skill: str, text: str) -> bool:
    key = skill.lower().strip()
    names = SKILL_ALIASES.get(key, [key])
    for n in names:
        if re.search(r"(?<![\w+#])" + re.escape(n) + r"(?![\w+#])", text, re.I):
            return True
    return False


def estimate_years(text: str) -> float:
    """Years of experience from dated ranges (merged so overlaps count once) or a stated "N years".

    Month-level ranges ("Jan 2018 - Dec 2021", "05/2022 - Present") count whole months, end month included,
    using the same date tokens as the timeline check. Year-only ranges ("2015 - 2020") keep year arithmetic.
    """
    from datetime import date

    from .screening.timeline import RANGE_RE as DATED_RANGE_RE, _parse_tok
    today = date.today()
    spans = []   # (start, end) in months; end exclusive
    for a, b in DATED_RANGE_RE.findall(text):
        start = _parse_tok(a)
        if start is None:
            continue
        sy, sm = start
        if b.strip().lower() in ("present", "current", "now", "ongoing", "till date"):
            end = (today.year, today.month) if sm else (today.year, None)
        else:
            end = _parse_tok(b)
            if end is None:
                continue
        ey, em = end
        if sm and em:
            s_idx, e_idx = sy * 12 + sm - 1, ey * 12 + em        # whole months, end month included
        else:
            s_idx, e_idx = sy * 12, ey * 12                       # year-only: year arithmetic, as before
        if e_idx >= s_idx:
            spans.append((s_idx, e_idx))
    merged = 0
    last_end = None
    for s_, e_ in sorted(spans):
        if last_end is None or s_ > last_end:
            merged += e_ - s_
            last_end = e_
        elif e_ > last_end:
            merged += e_ - last_end
            last_end = e_
    merged = round(merged / 12, 1)
    stated = [int(m) for m in YEARS_RE.findall(text)]
    return float(max([merged] + stated)) if (merged or stated) else 0.0


def detect_education(text: str) -> str:
    best = ""
    for level, pat in EDU_PATTERNS:
        if re.search(pat, text, re.I) and EDU_RANK[level] > EDU_RANK[best]:
            best = level
    return best


def parse_resume(text: str) -> dict:
    email = EMAIL_RE.search(text)
    skills = sorted(k for k in SKILL_ALIASES if _skill_in_text(k, text))
    return {
        "email": email.group(0) if email else "",
        "phone": find_phone(text),
        "skills": skills,
        "years_experience": estimate_years(text),
        "education": detect_education(text),
        "word_count": len(text.split()),
    }


def _is_dates(s: str) -> bool:
    """True for digits that are only dates, such as "2015 - 2019" or "01.2015 - 03.2019", not a phone number."""
    if s.startswith("+"):
        return False
    groups = [g for g in re.split(r"[\s().-]+", s) if g]
    years = [g for g in groups if re.fullmatch(r"(?:19|20)\d{2}", g)]
    return bool(years) and all(g in years or (len(g) <= 2 and int(g) <= 31) for g in groups)


def _is_phone(s: str) -> bool:
    return sum(c.isdigit() for c in s) >= 7 and not _is_dates(s)


def find_phone(text: str) -> str:
    """The first phone number in the text, or "". Year ranges are not phone numbers."""
    return next((m.group(0).strip() for m in PHONE_RE.finditer(text or "") if _is_phone(m.group(0))), "")


# Words that make up a heading, a role title or a skills line, so never a person's name.
_HEADING_WORDS = set("""curriculum vitae cv resume résumé biodata profile summary contact contacts objective experience
    education skills skill personal details detail information info page confidential about me professional work
    employment history career overview references projects certifications languages address email phone mobile name
    updated final copy new latest draft application""".split())
_ROLE_WORDS = set("""engineer engineering developer development manager management analyst architect administrator admin
    consultant designer design specialist lead senior junior principal staff director officer executive assistant
    coordinator scientist programmer tester technician recruiter accountant intern trainee head president founder
    technical technology software hardware data cloud web mobile frontend backend fullstack full stack devops security
    network systems system product project program business sales marketing operations support service services
    salesforce platform solutions solution digital quality assurance certified university college institute company
    corporation inc ltd llc street road avenue india usa""".split())
_SKILL_NAMES = {a for names in SKILL_ALIASES.values() for a in names} | set(SKILL_ALIASES)
_SKILL_WORDS = {w for a in _SKILL_NAMES for w in re.split(r"[\s/-]+", a)}


def _as_name(line: str, email_local: str = "") -> str:
    """The person's name on this line, or "" when the line is a heading, role, skills list, address or sentence.

    A line that shares a word with the email address may be lower-case, a single word or look like a skill.
    """
    line = re.split(r"\s*[|•·,;/\t]\s*|\s{3,}|\s+[-–—]\s+", EMAIL_RE.sub("|", line).strip(" -–—:|•·"))
    best = ""
    for part in line[:3]:
        words = re.sub(r"(?i)\b(?:name|(?:resume|résumé|cv)\s+of)\s*:?\s+", " ", part).replace(":", " ").split()
        while words and words[0].lower().strip(".") in _HEADING_WORDS:
            words.pop(0)
        while words and words[-1].lower().strip(".") in _HEADING_WORDS:
            words.pop()
        if not 1 <= len(words) <= 5 or not all(re.fullmatch(r"[^\W\d_]+(?:[.'’-][^\W\d_]*)*", w) for w in words):
            continue
        low = [w.lower().strip(".") for w in words]
        if any(w in _HEADING_WORDS or w in _ROLE_WORDS for w in low):
            continue
        matches_email = any(len(w) > 2 and w in email_local for w in low)
        if not matches_email:
            if all(w in _SKILL_WORDS for w in low) or any(w[0].islower() and len(w) > 3 for w in words):
                continue
            if len(words) == 1 and words[0].isascii():
                continue
        best = " ".join(words)
        break
    return best


def candidate_name(text: str, fallback: str = "") -> str:
    """The candidate's name as written on the resume.

    Prefers a line that matches the email address, then a name-like line close to the email, then one near the top.
    The name is removed from the text before scoring, so headings, role titles and skills must never be taken for it.
    `fallback` (a file name) is used only when it isn't made of such words; otherwise "Unknown".
    """
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    found = EMAIL_RE.search(text or "")
    local, at = "", None
    if found:
        local = found.group(0).split("@")[0].lower()
        at = next((i for i, ln in enumerate(lines) if found.group(0) in ln), None)
    names = [(i, n) for i, ln in enumerate(lines[:40]) if len(ln) <= 160 and (n := _as_name(ln, local))]
    if at is not None and at >= 40:
        names += [(i, n) for i in range(max(40, at - 6), min(len(lines), at + 3)) if (n := _as_name(lines[i], local))]
    by_email = [n for _, n in names if any(len(w) > 2 and w.lower().strip(".") in local for w in n.split())]
    near = [n for i, n in names if at is not None and at - 6 <= i <= at + 2]
    top = [n for i, n in names if i < 15]
    for group in (by_email, near, top):
        if group:
            return group[0]
    stem = re.sub(r"[\W\d_]+", " ", fallback or "").strip()
    name = _as_name(stem.title())
    if name:
        return name
    words = stem.lower().split()
    if not words or any(w in _ROLE_WORDS or w in _SKILL_WORDS for w in words):
        return "Unknown"
    return fallback


_MONTH_NAMES = {"jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec", "january",
                "february", "march", "april", "june", "july", "august", "september", "october", "november", "december"}
# A month followed by a year or by the end of a range ("May 2019", "May - Aug 2019") is a date, not a name.
_NOT_A_DATE = r"(?![.,'’]?\s*\d{2,4}\b)(?!\s*[-–—]\s*[^\W\d_]{3,9}\.?\s*\d{4})"
_URL_RE = re.compile(r"(?i)((?:[\w-]+\.)+[a-z]{2,}/)(\S+)")


def _word(token: str) -> str:
    return r"(?<!\w)" + re.escape(token) + r"(?!\w)"


def mask_identity(text: str, name: str = "", email: str = "", phone: str = "") -> str:
    """Remove identity fields before scoring so they can't influence the result.

    Names are matched as whole words, so "Ana" never touches "Analyst"; inside a web address (a profile link) any
    part of the name is removed.
    """
    out = text
    for token in filter(None, [email, phone]):
        out = out.replace(token, "[REDACTED]")
    parts = [p for p in (w.strip(".,;:()\"'") for w in (name or "").split()) if len(p) > 2]
    if parts:
        in_url = re.compile("|".join(re.escape(p) for p in parts), re.I)
        out = _URL_RE.sub(lambda m: m.group(1) + in_url.sub("[REDACTED]", m.group(2)), out)
    if (name or "").strip():
        out = re.sub(_word(name.strip()), "[REDACTED]", out, flags=re.I)
    for part in parts:
        out = re.sub(_word(part) + (_NOT_A_DATE if part.lower() in _MONTH_NAMES else ""), "[REDACTED]", out, flags=re.I)
    out = EMAIL_RE.sub("[REDACTED]", out)
    out = PHONE_RE.sub(lambda m: "[REDACTED]" if _is_phone(m.group(0)) else m.group(0), out)
    out = re.sub(r"(?im)^\s*(gender|sex|age|date of birth|dob|nationality|marital status)\s*:.*$", "", out)
    return out
