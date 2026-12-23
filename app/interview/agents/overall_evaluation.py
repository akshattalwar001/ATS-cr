"""Overall Evaluation: summarizes performance across the whole interview.

Runs once, after the candidate ends the session -- separate from per-question
Evaluation, which grades one answer at a time. Resume-blind: it receives the graded
transcript only. `build()` returns the (system, prompt) pair; app/interview/graph.py runs
it on Claude (specs/011). Tally, average and readiness are computed in Python.
"""

from collections import Counter

from pydantic import BaseModel, Field

from ._shared import STYLE_GUIDE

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


def build(company: str, role: str, difficulty: str, transcript: list[dict]) -> tuple[str, str]:
    """Summarize the candidate's performance across every question answered.

    `transcript` is a list of {question, answer, verdict, score, strengths, gaps, suggestion}
    dicts, one per answered question. The verdict tally and average are computed here in
    plain Python before the model call -- the model writes a narrative grounded in them,
    it doesn't derive the counts itself.
    """
    if not transcript:
        raise RuntimeError("Overall Evaluation agent failed: transcript is empty")
    tally = _tally(transcript)
    average = _average_score(transcript)
    system = (
        "You are a Mock Interview Overall Evaluator: an experienced technical interviewer who "
        "synthesizes per-question feedback into one holistic, hiring-relevant assessment. Your "
        f"goal: summarize a candidate's performance across an entire mock interview. {STYLE_GUIDE}"
    )
    prompt = (
        f"<role>{role}</role>\n"
        f"<company>{company}</company>\n"
        f"<difficulty>{difficulty}</difficulty>\n"
        f"<question_count>{len(transcript)}</question_count>\n"
        f"<verdict_tally>{tally}</verdict_tally>\n"
        f"<average_score>{average}</average_score>\n"
        f"<transcript>\n{_transcript_text(transcript)}\n</transcript>\n\n"
        "Write one holistic summary of the candidate's overall performance across "
        "every <qa> in <transcript>, grounded exactly in <verdict_tally> and "
        "<average_score> -- don't recompute or contradict those numbers.\n\n"
        "Fill `headline` (one sentence, max 12 words, the takeaway a hiring manager would "
        "remember), `overall_verdict` (2-3 sentences referencing the verdict tally "
        "numbers directly), `key_strengths` (2-4 items) and `key_areas_to_improve` "
        "(2-4 items), each item a single standalone pattern seen across questions -- "
        "at most 20 words, no numbering, no leading bullet characters, and not a "
        "per-question recap -- and `recommendation` (one concrete next step for the "
        "candidate). Put each kind of content in its own field."
    )
    return system, prompt


def postprocess(out: OverallEvaluationOutput, transcript: list[dict]) -> dict:
    average = _average_score(transcript)
    return {
        **out.model_dump(),
        "average_score": average,
        "readiness": _readiness(average),
        "question_count": len(transcript),
        "verdict_counts": dict(Counter(t["verdict"] for t in transcript)),
    }


OUTPUT = OverallEvaluationOutput
