"""Evaluation Team: scores the user's answer against the reference answer and returns feedback."""

from crewai import Agent, Crew, Task
from pydantic import BaseModel, Field

from ._shared import DIFFICULTY_RUBRIC, STYLE_GUIDE, build_llm, kickoff, model_for, unwrap

# Score/verdict boundaries live in one place so the LLM-derived checklist and
# the Python-derived verdict can't drift from each other.
_VERDICT_BANDS = (("correct", 75), ("partially_correct", 40))


class Criterion(BaseModel):
    criterion: str
    met: bool


class EvaluationOutput(BaseModel):
    headline: str
    # A per-question checklist, not a bare 0-100 guess: asking the model to
    # output one holistic number is where LLM judges are least consistent
    # (the same answer can score +/-15 points run to run). Checking discrete,
    # concrete criteria is a much lower-variance judgment, and it makes the
    # resulting score auditable -- score/verdict are computed from this list
    # in Python (see run()), not asked of the model directly.
    criteria: list[Criterion] = Field(min_length=3, max_length=6)
    # Lists, not prose blobs: the frontends render these as bullets, and asking
    # the model for discrete points up front beats splitting a paragraph on
    # punctuation afterwards. max_length is a hard backstop above the count the
    # prompt asks for -- an unbounded list turns the feedback card into a wall.
    strengths: list[str] = Field(max_length=5)
    gaps: list[str] = Field(max_length=5)
    suggestion: str


def _score_and_verdict(criteria: list[dict]) -> tuple[int, str]:
    met = sum(1 for c in criteria if c["met"])
    score = round(100 * met / len(criteria))
    for verdict, threshold in _VERDICT_BANDS:
        if score >= threshold:
            return score, verdict
    return score, "incorrect"


async def run(
    question: str, answer: str, correct_answer: str, difficulty: str, research_notes: str
) -> dict:
    """Evaluate the user's answer against the reference answer and return feedback.

    No web-search access here -- research is Preparation's job. Company research notes
    (if any were gathered) are given as plain text for context. `difficulty` calibrates
    how strictly the answer is graded (see DIFFICULTY_RUBRIC) -- a shallow answer to a
    "hard" question and the same answer to an "easy" question should not grade the same.
    """
    agent = Agent(
        role="Mock Interview Evaluator",
        goal="Grade a candidate's interview answer against the reference answer and give constructive feedback.",
        backstory=(
            "An experienced technical interviewer who evaluates answers for correctness, "
            f"completeness, and relevance. {STYLE_GUIDE}"
        ),
        llm=build_llm(model_for("evaluation"), temperature=0.3),
    )
    task = Task(
        description=(
            f"<question>{question}</question>\n"
            f"<difficulty_tier name=\"{difficulty}\">{DIFFICULTY_RUBRIC[difficulty]}</difficulty_tier>\n"
            f"<reference_answer>{correct_answer}</reference_answer>\n"
            f"<candidate_answer>{answer}</candidate_answer>\n"
            f"<research_notes>\n{research_notes or '(no research notes available)'}\n</research_notes>\n\n"
            "First, derive 3-6 concrete, checkable criteria a complete answer to "
            "<question> would satisfy at the <difficulty_tier> level -- base these on "
            "what <reference_answer> actually covers, not a generic checklist. Then mark "
            "each criterion met or not met strictly by what <candidate_answer> states, not "
            "what it implies or what a strong candidate would probably know. Calibrate to "
            "<difficulty_tier> -- don't add a criterion demanding hard-tier depth for an "
            "easy-tier question."
        ),
        expected_output=(
            "`headline` (one sentence, max 12 words, summarizing the answer's quality), "
            "`criteria` (3-6 items, each `criterion` a short specific checkable statement "
            "and `met` true/false based only on <candidate_answer>), "
            "`strengths` (2-3 items, what the candidate got right), "
            "`gaps` (2-3 items, the ones that matter most -- not an exhaustive list; "
            "empty only if truly nothing is missing), "
            "`suggestion` (one concrete, actionable improvement). Each item in `strengths`, "
            "`gaps`, and `criterion` is a single standalone point of at most 20 words -- no "
            "numbering, no leading bullet characters, no sentences packed with semicolons. "
            "Put each kind of content in its own field -- do not restate the headline "
            "inside `strengths`/`gaps`/`suggestion`, and do not output a verdict or score "
            "field -- those are computed from `criteria`, not written by you."
        ),
        agent=agent,
        output_pydantic=EvaluationOutput,
    )
    crew = Crew(agents=[agent], tasks=[task], memory=False, tracing=False)
    result = await kickoff(crew, "Evaluation")
    data = unwrap(result, "Evaluation")
    score, verdict = _score_and_verdict(data["criteria"])
    return {**data, "score": score, "verdict": verdict}
