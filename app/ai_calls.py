"""Record the outcome of each AI call for the recruiter quality view (specs/005, contracts/quality-view.md).

`record()` never raises and stores no prompt, response or resume text, so it can sit inside the thin AI
modules without changing how they fail (constitution Principle IV).
"""
import time
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone

STEPS = ("llm_score", "review", "plausibility", "job_autofill", "skill_normalize", "skill_match", "interview_preparation", "interview_followup",
         "interview_evaluation", "interview_overall")
OUTCOMES = ("ok", "failed", "rate_limited", "unreadable", "skipped")
current_application: ContextVar[int | None] = ContextVar("current_application", default=None)


@contextmanager
def for_application(application_id: int | None):
    """Attribute AI calls made inside the block to one application (used by the pipeline)."""
    token = current_application.set(application_id)
    try:
        yield
    finally:
        current_application.reset(token)


def record(step: str, outcome: str, duration_ms: int = 0, application_id: int | None = None) -> None:
    try:
        if step not in STEPS or outcome not in OUTCOMES:
            return
        from . import tracing
        tracing.set_outcome(outcome)   # same call site feeds the trace and the Quality page (specs/006 FR-015)
        from .db import SessionLocal
        from .models import AICall
        if application_id is None:
            application_id = current_application.get()
        db = SessionLocal()
        try:
            db.add(AICall(step=step, outcome=outcome, duration_ms=max(0, int(duration_ms)),
                          application_id=application_id))
            db.commit()
        finally:
            db.close()
    except Exception:
        pass


class Timer:
    """Milliseconds since creation."""

    def __init__(self):
        self.start = time.perf_counter()

    @property
    def ms(self) -> int:
        return int((time.perf_counter() - self.start) * 1000)


@contextmanager
def timed(step: str):
    """Record `ok` when the block finishes and `failed` when it raises; re-raises unchanged."""
    t = Timer()
    try:
        yield
    except BaseException:
        record(step, "failed", t.ms)
        raise
    record(step, "ok", t.ms)


def prune(days: int = 180) -> int:
    """Delete rows older than `days`. Returns the number removed; never raises."""
    try:
        from sqlalchemy import delete
        from .db import SessionLocal
        from .models import AICall
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        db = SessionLocal()
        try:
            n = db.execute(delete(AICall).where(AICall.at < cutoff)).rowcount or 0
            db.commit()
            return n
        finally:
            db.close()
    except Exception:
        return 0
