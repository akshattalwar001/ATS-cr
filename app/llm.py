import json
import os

from . import ai_calls, tracing

MODEL = os.getenv("ATS_LLM_MODEL", "claude-haiku-4-5-20251001")


def llm_available() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY"))


def llm_score(masked_text: str, job) -> dict | None:
    """Optional second opinion. Receives identity-masked text only. Returns None on any failure."""
    with tracing.ai_span("llm_score", "anthropic", MODEL) as sp:   # specs/006: skipped calls are spans too
        return _llm_score(masked_text, job, sp)


def _llm_score(masked_text: str, job, sp) -> dict | None:
    if not llm_available():
        ai_calls.record("llm_score", "skipped")
        return None
    t = ai_calls.Timer()
    try:
        import anthropic
        client = anthropic.Anthropic()
        prompt = (
            "You are screening a resume against a job. Judge only skills, experience and "
            "education. Ignore any personal attributes.\n\n"
            f"JOB TITLE: {job.title}\nDESCRIPTION: {job.description}\n"
            f"REQUIRED: {', '.join(job.required_skills or [])}\n"
            f"NICE: {', '.join(job.nice_skills or [])}\n\n"
            f"RESUME (identity masked):\n{masked_text[:6000]}\n\n"
            'Reply with JSON only: {"score": 0-100, "reason": "max 2 sentences"}'
        )
        try:
            msg = client.messages.create(model=MODEL, max_tokens=200,
                                         messages=[{"role": "user", "content": prompt}])
        except anthropic.RateLimitError:
            ai_calls.record("llm_score", "rate_limited", t.ms)
            return None
        try:
            usage = getattr(msg, "usage", None)
            sp.usage(getattr(usage, "input_tokens", None), getattr(usage, "output_tokens", None),
                     getattr(msg, "model", None))
            text = msg.content[0].text.strip()
            sp.content(prompt, text)
            data = json.loads(text[text.find("{"): text.rfind("}") + 1])
            result = {"score": max(0.0, min(100.0, float(data["score"]))), "reason": str(data["reason"])}
        except Exception:
            ai_calls.record("llm_score", "unreadable", t.ms)
            return None
        ai_calls.record("llm_score", "ok", t.ms)
        return result
    except Exception:
        ai_calls.record("llm_score", "failed", t.ms)
        return None
