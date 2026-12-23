"""Shared prompt pieces for the four interview agents (Preparation, Follow-up, Evaluation,
Overall Evaluation).

Each agent module turns its inputs into a (system, prompt) pair with these pieces; app/interview/graph.py
runs them as LangGraph nodes on Claude through app/claude_client.py (specs/011). Nothing here calls a
model.
"""

# Shared tone contract for every agent's backstory/task description, so voice
# doesn't drift between teams or between runs.
STYLE_GUIDE = (
    "Style: professional, concise, and encouraging. No filler, no excessive "
    "hedging, no rambling -- get to the point in as few words as the content "
    "allows while staying constructive."
)

# Single source of truth for what each difficulty tier means, so Preparation,
# Follow-up, and Evaluation can't drift from each other on what "medium"
# actually implies. Worded as calibration guidance, not rigid pass/fail
# criteria -- overly literal rules (e.g. "must include an edge case") make the
# LLM force artificial edge cases into every question at that tier.
DIFFICULTY_RUBRIC = {
    "easy": (
        "Easy: tests one well-known, self-contained concept. Expect a single "
        "clearly correct approach; a textbook-level answer should generally "
        "count as a full pass. No tradeoff discussion or edge-case handling "
        "should be required to pass, though a candidate may offer it."
    ),
    "medium": (
        "Medium: combines two or three concepts, or applies a familiar "
        "concept to a realistic production scenario with some ambiguity to "
        "resolve. Expect the candidate to make a reasonable assumption where "
        "the problem is underspecified, and to generally mention at least "
        "one tradeoff or edge case relevant to the scenario."
    ),
    "hard": (
        "Hard: open-ended and system-scale, with multiple valid approaches "
        "and real tradeoffs (performance, cost, reliability, ambiguous "
        "requirements). Expect the candidate to reason about tradeoffs and "
        "surface relevant edge cases largely unprompted, and to justify "
        "design choices rather than just state a working approach."
    ),
}


def job_posting_block(job: dict) -> str:
    """The ATS job posting, as the only source of role requirements for question writing.

    Built from the Job record by engine.job_posting(). Written by the recruiter in the ATS.
    """
    def items(values):
        return "".join(f"<item>{v}</item>" for v in values) or "<item>(none listed)</item>"

    return (
        "<job_posting>\n"
        f"<title>{job['title']}</title>\n"
        f"<location>{job.get('location') or '(not stated)'}</location>\n"
        f"<description>{job.get('description') or '(no description)'}</description>\n"
        f"<required_skills>{items(job.get('required_skills') or [])}</required_skills>\n"
        f"<nice_to_have_skills>{items(job.get('nice_skills') or [])}</nice_to_have_skills>\n"
        f"<minimum_years>{job.get('min_years') or 0:g}</minimum_years>\n"
        f"<education>{job.get('education_level') or 'not required'}</education>\n"
        "</job_posting>\n"
        "Only the <job_posting> defines what the role requires. Do not add requirements, "
        "technologies or responsibilities it does not mention.\n\n"
    )


def personalisation_block(candidate_context: dict | None, competency: str) -> str:
    """Prompt fragment for question-writing agents (Preparation, Follow-up) only.

    Evaluation and Overall Evaluation never call this, so grading never sees resume
    evidence. Returns "" for non-personalised interviews, leaving prompts unchanged.
    The evidence has already been identity-masked by candidate_context.build_context().
    """
    if not competency and not candidate_context:
        return ""
    parts = []
    if competency:
        parts.append(
            f"<target_competency>{competency}</target_competency>\n"
            "The question must test this competency."
        )
    evidence = (candidate_context or {}).get("evidence") or []
    if evidence:
        items = "".join(f"<item>{e}</item>" for e in evidence)
        parts.append(
            f"<candidate_background>{items}</candidate_background>\n"
            "Use the background only to make the question concrete (for example, a system the "
            "candidate says they built). Never mention, quote or infer the candidate's name, "
            "identity, age, gender, ethnicity, family, location or any other personal attribute."
        )
    return "\n".join(parts) + "\n\n"
