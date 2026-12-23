"""AI plausibility notes: claims whose scale looks out of line with the role described.

Receives identity-masked text only. Without a key it returns no notes. On a failure it raises
PlausibilityUnavailable, which run_screening catches: the other checks still finish and the
page says the review was unavailable. Notes are never factual, so they can not reject anyone.
Runs on Claude through app/claude_client.py (fast tier, specs/011).
"""
from pydantic import BaseModel

from .. import ai_calls, claude_client, tracing
from .base import Finding

STEP = "plausibility"
MAX_NOTES = 3


class PlausibilityUnavailable(Exception):
    """The AI review could not run (network error, rate limit, bad reply)."""


class _Note(BaseModel):
    quote: str
    reason: str


class _Notes(BaseModel):
    notes: list[_Note]


def available() -> bool:
    return claude_client.available()


def plausibility_notes(masked: str, job_title: str) -> list[Finding]:
    """See _plausibility_notes; this wrapper opens the AI span (specs/006), so skipped calls are spans too."""
    with tracing.ai_span(STEP, "anthropic", claude_client.model_for(STEP)) as sp:
        return _plausibility_notes(masked, job_title, sp)


def _plausibility_notes(masked: str, job_title: str, sp) -> list[Finding]:
    if not available():
        ai_calls.record(STEP, "skipped")
        return []
    t = ai_calls.Timer()
    prompt = (
        "You help a recruiter spot resume claims that may need a question. Look only for claims "
        "whose scale looks out of line with the role and seniority described, for example an "
        "entry-level individual contributor claiming sole ownership of company-wide results. "
        "Ignore writing style and personal attributes. Do not judge whether the text was written "
        "by AI.\n\n"
        f"JOB APPLIED FOR: {job_title}\n\nRESUME (identity masked):\n{masked[:6000]}\n\n"
        f"List at most {MAX_NOTES} notes, each with the exact words from the resume as `quote` and one "
        "sentence as `reason`. Return an empty list when nothing stands out."
    )
    try:
        data = claude_client.structured(STEP, prompt, _Notes, max_tokens=4000, span=sp)
    except claude_client.ClaudeError as e:
        ai_calls.record(STEP, e.outcome, t.ms)
        raise PlausibilityUnavailable(str(e)) from e
    except Exception as e:
        ai_calls.record(STEP, "failed", t.ms)
        raise PlausibilityUnavailable(str(e)) from e
    out = []
    for n in data.notes[:MAX_NOTES]:
        quote, reason = n.quote.strip()[:200], n.reason.strip()[:200]
        if quote and reason:
            out.append(Finding(kind="plausibility", factual=False,
                               summary=f"This claim may need a question: {reason}"[:300],
                               evidence={"quote": quote, "reason": reason}))
    ai_calls.record(STEP, "ok", t.ms)
    return out
