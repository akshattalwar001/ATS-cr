"""Overall Evaluation Team: summarizes performance across the whole interview.

Runs once, after the candidate ends the session -- separate from per-question
Evaluation, which grades one answer at a time.
"""

from collections import Counter

from crewai import Agent, Crew, Task
from pydantic import BaseModel, Field

from ._shared import STYLE_GUIDE, build_llm, kickoff, model_for, unwrap

_VERDICT_LABELS = {
    "correct": "correct",
    "partially_correct": "partially correct",
    "incorrect": "incorrect",
}


class OverallEvaluationOutput(BaseModel):
    headline: str
    overall_verdict: str
    key_strengths: list[str] = Field(max_length=4)
    key_areas_to_improve: list[str] = Field(max_length=4)
    recommendation: str


def _tally(transcript: list[dict]) -> str:
    counts = Counter(t["verdict"] for t in transcript)
    total = len(transcript)
    parts = [f"{counts.get(v, 0)}/{total} {label}" for v, label in _VERDICT_LABELS.items()]
    return ", ".join(parts)


def _average_score(transcript: list[dict]) -> int:
    return round(sum(t["score"] for t in transcript) / len(transcript))


# Readiness is derived from the Python-computed average, not asked of the LLM --
# same reason the tally is: a band boundary is arithmetic, not judgement.
_READINESS_BANDS = ((75, "Interview ready"), (55, "Nearly there"), (35, "Needs practice"))


def _readiness(score: int) -> str:
    for threshold, label in _READINESS_BANDS:
        if score >= threshold:
            return label
    return "Early stage"


def _items(values: list[str]) -> str:
    return "".join(f"<item>{v}</item>" for v in values)


def _transcript_text(transcript: list[dict]) -> str:
    return "\n".join(
        f'<qa index="{i}" verdict="{t["verdict"]}" score="{t["score"]}">\n'
        f"<question>{t['question']}</question>\n"
        f"<answer>{t['answer']}</answer>\n"
        f"<strengths>{_items(t['strengths'])}</strengths>\n"
        f"<gaps>{_items(t['gaps'])}</gaps>\n"
        f"<suggestion>{t['suggestion']}</suggestion>\n"
        f"</qa>"
        for i, t in enumerate(transcript, start=1)
    )


async def run(company: str, role: str, difficulty: str, transcript: list[dict]) -> dict:
    """Summarize the candidate's performance across every question answered.

    `transcript` is a list of {question, answer, verdict, strengths, gaps,
    suggestion} dicts, one per answered question, accumulated by interview.py
    as the session runs -- kept as Evaluation's raw structured fields, not a
    formatted display string, so this stage reasons over clean data instead of
    having to re-parse markdown.
    The verdict tally is computed here in plain Python before the LLM call --
    the LLM synthesizes a narrative grounded in that precomputed tally, it
    doesn't derive the counts itself.
    """
    if not transcript:
        raise RuntimeError("Overall Evaluation agent failed: transcript is empty")

    tally = _tally(transcript)
    average = _average_score(transcript)
    agent = Agent(
        role="Mock Interview Overall Evaluator",
        goal="Summarize a candidate's performance across an entire mock interview.",
        backstory=(
            "An experienced technical interviewer who synthesizes per-question feedback "
            f"into one holistic, hiring-relevant assessment. {STYLE_GUIDE}"
        ),
        llm=build_llm(model_for("evaluation"), temperature=0.3),
    )
    task = Task(
        description=(
            f"<role>{role}</role>\n"
            f"<company>{company}</company>\n"
            f"<difficulty>{difficulty}</difficulty>\n"
            f"<question_count>{len(transcript)}</question_count>\n"
            f"<verdict_tally>{tally}</verdict_tally>\n"
            f"<average_score>{average}</average_score>\n"
            f"<transcript>\n{_transcript_text(transcript)}\n</transcript>\n\n"
            "Write one holistic summary of the candidate's overall performance across "
            "every <qa> in <transcript>, grounded exactly in <verdict_tally> and "
            "<average_score> -- don't recompute or contradict those numbers."
        ),
        expected_output=(
            "`headline` (one sentence, max 12 words, the takeaway a hiring manager would "
            "remember), `overall_verdict` (2-3 sentences referencing the verdict tally "
            "numbers directly), `key_strengths` (2-4 items) and `key_areas_to_improve` "
            "(2-4 items), each item a single standalone pattern seen across questions -- "
            "at most 20 words, no numbering, no leading bullet characters, and not a "
            "per-question recap -- and `recommendation` (one concrete next step for the "
            "candidate). Put each kind of content in its own field."
        ),
        agent=agent,
        output_pydantic=OverallEvaluationOutput,
    )
    crew = Crew(agents=[agent], tasks=[task], memory=False, tracing=False)
    result = await kickoff(crew, "Overall Evaluation")
    return {
        **unwrap(result, "Overall Evaluation"),
        "average_score": average,
        "readiness": _readiness(average),
        "question_count": len(transcript),
        "verdict_counts": dict(Counter(t["verdict"] for t in transcript)),
    }
