"""Preparation Team: generates the first interview question and its reference answer."""

from crewai import Agent, Crew, Task
from pydantic import BaseModel

from ._shared import DIFFICULTY_RUBRIC, STYLE_GUIDE, build_llm, job_posting_block, kickoff, model_for, personalisation_block, unwrap


class PreparationOutput(BaseModel):
    question: str
    correct_answer: str
    research_summary: list[str]


async def run(
    company: str,
    role: str,
    difficulty: str,
    job_posting: dict,
    candidate_context: dict | None = None,
    competency: str = "",
) -> dict:
    """Write the first question from the ATS job posting, with no web lookups.

    The posting is the only source of role requirements: it is written and maintained by
    the recruiter in the ATS, so questions match what the candidate actually applied for.
    Returns {question, correct_answer, research_notes}. research_notes is a short summary of
    the posting that Follow-up and Evaluation read as context.
    """
    agent = Agent(
        role="Interview Preparation Writer",
        goal="Write a well-calibrated first interview question from a job posting.",
        backstory=(
            "An experienced technical interviewer who writes questions only from the job "
            f"requirements they are given. {STYLE_GUIDE}"
        ),
        llm=build_llm(model_for("preparation"), temperature=0.3),
    )
    task = Task(
        description=(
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
            "this summary, so keep it to the posting."
        ),
        expected_output=(
            "`question` (a string), `correct_answer` (a string), and `research_summary` "
            "(3-6 short bullet-point strings) -- never omit a field, even for a long or "
            "involved system-design-style question."
        ),
        agent=agent,
        output_pydantic=PreparationOutput,
    )
    crew = Crew(agents=[agent], tasks=[task], memory=False, tracing=False)
    result = await kickoff(crew, "Preparation")
    output = unwrap(result, "Preparation")
    bullets = output.pop("research_summary")
    output["research_notes"] = "\n".join(f"- {bullet}" for bullet in bullets)
    return output
