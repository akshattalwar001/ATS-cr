"""Follow-up Team: generates the next interview question asynchronously, in the background."""

from crewai import Agent, Crew, Task
from pydantic import BaseModel

from ._shared import DIFFICULTY_RUBRIC, STYLE_GUIDE, build_llm, job_posting_block, kickoff, model_for, personalisation_block, unwrap


class FollowupOutput(BaseModel):
    question: str
    correct_answer: str


async def run(
    previous_question: str,
    company: str,
    role: str,
    difficulty: str,
    research_notes: str,
    job_posting: dict,
    candidate_context: dict | None = None,
    competency: str = "",
) -> dict:
    """Generate a context-aware follow-up question + reference answer.

    Intended to be scheduled with asyncio.create_task() as soon as the current
    question is shown, so it is ready before the user finishes answering.

    Gets the ATS job posting and the research summary Preparation wrote from it.
    No web access.
    """
    agent = Agent(
        role="Mock Interview Follow-up Question Writer",
        goal="Write a context-aware follow-up interview question and its reference answer.",
        backstory=(
            "An experienced technical interviewer who builds each question on the last "
            f"one asked. {STYLE_GUIDE}"
        ),
        llm=build_llm(model_for("followup"), temperature=0.3),
    )
    task = Task(
        description=(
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
            "ideal/reference answer for it."
        ),
        expected_output=(
            "`question` and `correct_answer` (both strings) -- never submit one without "
            "the other."
        ),
        agent=agent,
        output_pydantic=FollowupOutput,
    )
    crew = Crew(agents=[agent], tasks=[task], memory=False, tracing=False)
    result = await kickoff(crew, "Follow-up")
    return unwrap(result, "Follow-up")
