"""AI plausibility notes: claims whose scale looks out of line with the role described.

Receives identity-masked text only. Without a key it returns no notes. On a failure it raises
PlausibilityUnavailable, which run_screening catches: the other checks still finish and the
page says the review was unavailable. Notes are never factual, so they can not reject anyone.
"""
import json
import os
import re
import time

from .. import ai_calls, tracing
from .base import Finding

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
MAX_NOTES = 3


class PlausibilityUnavailable(Exception):
    """The AI review could not run (network error, rate limit, bad reply)."""


def available() -> bool:
    return bool(os.getenv("GROQ_API_KEY"))


def plausibility_notes(masked: str, job_title: str) -> list[Finding]:
    """See _plausibility_notes; this wrapper opens the AI span (specs/006), so skipped calls are spans too."""
    model = os.getenv("ATS_GROQ_MODEL", "openai/gpt-oss-120b")
    with tracing.ai_span("plausibility", "groq", model) as sp:
        return _plausibility_notes(masked, job_title, sp)


def _plausibility_notes(masked: str, job_title: str, sp) -> list[Finding]:
    if not available():
        ai_calls.record("plausibility", "skipped")
        return []
    t = ai_calls.Timer()
    try:
        import httpx
        model = os.getenv("ATS_GROQ_MODEL", "openai/gpt-oss-120b")
        prompt = (
            "You help a recruiter spot resume claims that may need a question. Look only for claims "
            "whose scale looks out of line with the role and seniority described, for example an "
            "entry-level individual contributor claiming sole ownership of company-wide results. "
            "Ignore writing style and personal attributes. Do not judge whether the text was written "
            "by AI.\n\n"
            f"JOB APPLIED FOR: {job_title}\n\nRESUME (identity masked):\n{masked[:6000]}\n\n"
            f'Reply with JSON only: {{"notes": [{{"quote": "<exact words from the resume>", '
            f'"reason": "<one sentence>"}}]}} with at most {MAX_NOTES} notes, or {{"notes": []}}.'
        )
        body = {"model": model, "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 1500, "temperature": 0.2, "reasoning_effort": "low"}
        headers = {"Authorization": f"Bearer {os.environ['GROQ_API_KEY']}"}
        for attempt in range(3):
            resp = httpx.post(GROQ_URL, headers=headers, json=body, timeout=20)
            if resp.status_code == 429 or resp.status_code >= 500:
                wait = float(resp.headers.get("retry-after", 0)) or min(2 ** attempt, 6)
                if attempt == 2 or wait > 15:  # a daily quota will not clear by waiting; do not stall scoring
                    ai_calls.record("plausibility", "rate_limited" if resp.status_code == 429 else "failed", t.ms)
                    raise PlausibilityUnavailable("rate limited")
                time.sleep(wait)
                continue
            resp.raise_for_status()
            data = resp.json()
            usage = data.get("usage") or {}
            sp.usage(usage.get("prompt_tokens"), usage.get("completion_tokens"), data.get("model"))
            content = data["choices"][0]["message"]["content"]
            sp.content(prompt, content)
            try:
                data = json.loads(re.search(r"\{.*\}", content, re.S).group(0))
            except Exception as e:
                ai_calls.record("plausibility", "unreadable", t.ms)
                raise PlausibilityUnavailable("unreadable reply") from e
            out = []
            for n in (data.get("notes") or [])[:MAX_NOTES]:
                quote, reason = str(n.get("quote", "")).strip()[:200], str(n.get("reason", "")).strip()[:200]
                if quote and reason:
                    out.append(Finding(kind="plausibility", factual=False,
                                       summary=f"This claim may need a question: {reason}"[:300],
                                       evidence={"quote": quote, "reason": reason}))
            ai_calls.record("plausibility", "ok", t.ms)
            return out
        ai_calls.record("plausibility", "failed", t.ms)
        raise PlausibilityUnavailable("no reply")
    except PlausibilityUnavailable:
        raise
    except Exception as e:
        ai_calls.record("plausibility", "failed", t.ms)
        raise PlausibilityUnavailable(str(e)) from e
