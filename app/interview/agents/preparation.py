"""Preparation: writes the first interview question and its reference answer.

`build()` returns the (system, prompt) pair; app/interview/graph.py runs it on Claude (specs/011).
"""

from pydantic import BaseModel

from ._shared import DIFFICULTY_RUBRIC, STYLE_GUIDE, job_posting_block, personalisation_block


class PreparationOutput(BaseModel):
    question: str
    correct_answer: str
    research_summary: list[str]


def build(
    company: str,
    role: str,
    difficulty: str,
    job_posting: dict,
    candidate_context: dict | None = None,
    competency: str = "",
) -> tuple[str, str]:
    """Write the first question from the ATS job posting, with no web lookups.

    The posting is the only source of role requirements: it is written and maintained by
    the recruiter in the ATS, so questions match what the candidate actually applied for.
    The result, after postprocess(), is {question, correct_answer, research_notes}. research_notes is
    a short summary of the posting that Follow-up and Evaluation read as context.
    """
    system = (
        "You are an Interview Preparation Writer: an experienced technical interviewer who writes "
        "questions only from the job requirements they are given. Your goal: write a well-calibrated "
        f"first interview question from a job posting. {STYLE_GUIDE}"
    )
    prompt = (
        f"<role>{role}</role>\n"
        f"<company>{company}</company>\n"
        f"<difficulty_tier name=\"{difficulty}\">{DIFFICULTY_RUBRIC[difficulty]}</difficulty_tier>\n"
        + job_posting_block(job_posting)
        + personalisation_block(candidate_context, competency) +
        "Produce the first interview question and an ideal/reference answer, calibrated to the "
        "requested difficulty. Two sources have distinct jobs: <job_posting> decides WHAT is "
        "tested (the question must test a requirement stated in the posting), and, when "
        "<candidate_background> is given, it decides the SCENARIO: frame the question around a "
        "specific system, metric or decision from that background, so the candidate can talk "
        "from their own experience. Do not add technologies that neither the posting nor the "
        "background mentions. Then write a `research_summary` field of 3-6 short bullets "
        "summarising the posting requirements the interview will cover -- later stages see only "
        "this summary, so keep it to the posting.\n\n"
        "Fill `question` (a string), `correct_answer` (a string), and `research_summary` "
        "(3-6 short bullet-point strings) -- never omit a field, even for a long or "
        "involved system-design-style question."
    )
    return system, prompt


def postprocess(out: PreparationOutput) -> dict:
    output = out.model_dump()
    bullets = output.pop("research_summary")
    output["research_notes"] = "\n".join(f"- {bullet}" for bullet in bullets)
    return output


OUTPUT = PreparationOutput
