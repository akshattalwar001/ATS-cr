from . import ai_calls, claude_client, tracing

STEP = "review"


def generate_review(masked_text: str, job, score: float, breakdown: dict, explanation: str) -> str:
    """See _generate_review; this wrapper opens the AI span (specs/006), so skipped calls are spans too."""
    with tracing.ai_span(STEP, "anthropic", claude_client.model_for(STEP)) as sp:
        return _generate_review(masked_text, job, score, breakdown, explanation, sp)


def _generate_review(masked_text: str, job, score: float, breakdown: dict, explanation: str, sp) -> str:
    """Final narrative review from Claude (fast tier, specs/011).

    Receives identity-masked text only and returns a short recommendation. Returns an
    empty string on any failure or missing key, so it never blocks scoring.
    """
    if not claude_client.available():
        ai_calls.record(STEP, "skipped")
        return ""
    t = ai_calls.Timer()
    try:
        req_miss = ", ".join(breakdown.get("required_missing") or []) or "none"
        knock_miss = ", ".join(breakdown.get("knockouts_missing") or []) or "none"
        prompt = (
            "You are a hiring assistant writing the final screening note for a recruiter. "
            "Judge only skills, experience and education. Ignore any personal attributes.\n\n"
            f"JOB TITLE: {job.title}\nDESCRIPTION: {job.description}\n"
            f"REQUIRED: {', '.join(job.required_skills or [])}\n"
            f"NICE: {', '.join(job.nice_skills or [])}\n"
            f"MIN YEARS: {job.min_years:g}\nEDUCATION: {job.education_level or 'any'}\n\n"
            f"RULE SCORE: {score:g}/100\n"
            f"MISSING REQUIRED SKILLS: {req_miss}\n"
            f"MISSING MUST-HAVE KEYWORDS: {knock_miss}\n"
            f"RULE SUMMARY: {explanation}\n\n"
            f"RESUME (identity masked):\n{masked_text[:6000]}\n\n"
            "Write 3-5 sentences: strengths, gaps or risks, and a clear recommendation "
            "(shortlist / review / reject). Plain text, no markdown headers."
        )
        text = claude_client.text(STEP, prompt, max_tokens=4000, span=sp)
    except claude_client.ClaudeError as e:
        ai_calls.record(STEP, e.outcome, t.ms)
        return ""
    except Exception:
        ai_calls.record(STEP, "failed", t.ms)
        return ""
    ai_calls.record(STEP, "ok", t.ms)
    return text
