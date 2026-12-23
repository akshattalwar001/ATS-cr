"""Follow-up: writes the next interview question and its reference answer.

Scheduled as soon as the current question is shown, so it is usually ready before the candidate
finishes answering. `build()` returns the (system, prompt) pair; app/interview/graph.py runs it on
Claude (specs/011).
"""

from pydantic import BaseModel

from ._shared import DIFFICULTY_RUBRIC, STYLE_GUIDE, job_posting_block, personalisation_block


class FollowupOutput(BaseModel):
    question: str
    correct_answer: str


def build(
    previous_question: str,
    company: str,
    role: str,
    difficulty: str,
    research_notes: str,
    job_posting: dict,
    candidate_context: dict | None = None,
    competency: str = "",
) -> tuple[str, str]:
    """A context-aware follow-up question + reference answer.

    Gets the ATS job posting and the research summary Preparation wrote from it. No web access.
    """
    system = (
        "You are a Mock Interview Follow-up Question Writer: an experienced technical interviewer who "
        "builds each question on the last one asked. Your goal: write a context-aware follow-up "
        f"interview question and its reference answer. {STYLE_GUIDE}"
    )
    prompt = (
        f"<role>{role}</role>\n"
        f"<company>{company}</company>\n"
        f"<difficulty_tier name=\"{difficulty}\">{DIFFICULTY_RUBRIC[difficulty]}</difficulty_tier>\n"
        f"<previous_question>{previous_question}</previous_question>\n"
        f"<research_notes>\n{research_notes or '(no research notes available)'}\n</research_notes>\n\n"
        + job_posting_block(job_posting)
        + personalisation_block(candidate_context, competency) +
        "Generate a context-aware follow-up question that builds on <previous_question>, staying "
        "consistent with <research_notes> and <job_posting> (which decide WHAT is tested), adapting "
        "tone and complexity appropriately. When <candidate_background> is given, frame the "
        "follow-up around a system, metric or decision from it that the candidate has not already "
        "been asked about, so the question stays concrete to their own experience. Do not add "
        "technologies that neither the posting nor the background mentions. Produce an "
        "ideal/reference answer for it.\n\n"
        "Fill `question` and `correct_answer` (both strings) -- never submit one without the other."
    )
    return system, prompt


def postprocess(out: FollowupOutput) -> dict:
    return out.model_dump()


OUTPUT = FollowupOutput
