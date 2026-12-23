from pydantic import BaseModel

from . import ai_calls, claude_client, tracing

STEP = "llm_score"


class LLMScore(BaseModel):
    score: float
    reason: str


def llm_available() -> bool:
    return claude_client.available()


def llm_score(masked_text: str, job) -> dict | None:
    """Optional second opinion. Receives identity-masked text only. Returns None on any failure."""
    with tracing.ai_span(STEP, "anthropic", claude_client.model_for(STEP)) as sp:   # skipped calls are spans too
        return _llm_score(masked_text, job, sp)


def _llm_score(masked_text: str, job, sp) -> dict | None:
    if not llm_available():
        ai_calls.record(STEP, "skipped")
        return None
    t = ai_calls.Timer()
    try:
        prompt = (
            "You are screening a resume against a job. Judge only skills, experience and "
            "education. Ignore any personal attributes.\n\n"
            f"JOB TITLE: {job.title}\nDESCRIPTION: {job.description}\n"
            f"REQUIRED: {', '.join(job.required_skills or [])}\n"
            f"NICE: {', '.join(job.nice_skills or [])}\n\n"
            f"RESUME (identity masked):\n{masked_text[:6000]}\n\n"
            "Give a score from 0 to 100 and a reason of at most 2 sentences."
        )
        out = claude_client.structured(STEP, prompt, LLMScore, max_tokens=2000, span=sp)
        result = {"score": max(0.0, min(100.0, float(out.score))), "reason": str(out.reason)}
    except claude_client.ClaudeError as e:
        ai_calls.record(STEP, e.outcome, t.ms)
        return None
    except Exception:
        ai_calls.record(STEP, "failed", t.ms)
        return None
    ai_calls.record(STEP, "ok", t.ms)
    return result
