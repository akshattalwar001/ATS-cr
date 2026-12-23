"""The single route into scoring (constitution III): every application is processed through here.

Since specs/011 the work runs as a checkpointed LangGraph graph (app/orchestration/processing.py). This
module starts runs, resumes unfinished ones (at startup or from the candidate page) and keeps the crash
handling. A run that stops partway leaves `Application.processing_state == "running"` and a checkpoint;
`resume_application` continues it from the first unfinished step, so finished steps (and any automated
decision they made) are never applied twice (FR-026).
"""
import logging

from . import ai_calls, orchestration, progress, tracing
from .db import SessionLocal
from .models import Application, AuditLog
from .orchestration import checkpoints
from .orchestration.processing import MIN_WORDS  # noqa: F401  (re-exported: app.runs reads it)

log = logging.getLogger(__name__)


def process_application(app_id: int) -> None:
    """Score and screen one application from the start (new application or re-score)."""
    if not orchestration.start(app_id):
        log.warning("application %s is already being processed; not started again", app_id)
        return
    try:
        with ai_calls.for_application(app_id), tracing.application_span(app_id):  # specs/005 and 006
            try:
                checkpoints.delete(app_id)          # a re-score always starts fresh
                if _begin(app_id, fresh=True):
                    from .orchestration import processing
                    processing.start(app_id)
            except Exception as e:
                _record_crash(app_id, e)
                raise
    finally:
        orchestration.finish(app_id)


def resume_application(app_id: int, actor: str = "system") -> bool:
    """Continue an unfinished run from its checkpoint. False if there is nothing to resume or it is running.

    `actor` is "system" for the startup resume or the recruiter's login. A checkpoint that cannot be read
    (or is missing) is deleted and the run starts again from the beginning, audited (FR-022).
    """
    if not orchestration.start(app_id):
        return False
    try:
        with ai_calls.for_application(app_id), tracing.application_span(app_id):
            with SessionLocal() as db:
                app = db.get(Application, app_id)
                if app is None or app.processing_state != "running":
                    return False
            from .orchestration import processing
            try:
                at = processing.next_node(app_id)
                unreadable = False
            except Exception:
                at, unreadable = None, True
            how = "auto" if actor == "system" else "recruiter"
            try:
                if at is None:
                    checkpoints.delete(app_id)
                    _audit(app_id, "processing_restarted",
                           "checkpoint unreadable" if unreadable else "no checkpoint", actor="system")
                    _audit(app_id, "processing_resumed", f"{how} at=read (restarted)", actor=actor)
                    if _begin(app_id, fresh=True):
                        processing.start(app_id)
                else:
                    _audit(app_id, "processing_resumed", f"{how} at={at}", actor=actor)
                    if _begin(app_id, fresh=False):
                        processing.resume(app_id)
            except Exception as e:
                _record_crash(app_id, e)
                raise
        return True
    finally:
        orchestration.finish(app_id)


def resume_unfinished() -> int:
    """Startup: drop orphan checkpoints, then resume unfinished runs one at a time, oldest first.

    Never raises; returns how many runs it resumed.
    """
    try:
        from sqlalchemy import select
        with SessionLocal() as db:
            running = list(db.scalars(select(Application.id).where(Application.processing_state == "running")
                                      .order_by(Application.id)))
        for orphan in checkpoints.application_ids() - set(running):
            checkpoints.delete(orphan)          # FR-028: no checkpoint outlives its run
    except Exception:
        log.exception("could not list unfinished processing runs")
        return 0
    done = 0
    for app_id in running:
        try:
            if resume_application(app_id, "system"):
                done += 1
        except Exception:
            log.exception("resuming application %s failed", app_id)
    return done


def is_unfinished(app: Application) -> bool:
    """True when the candidate page should offer Resume processing."""
    return app.processing_state == "running" and not orchestration.is_active(app.id)


def _begin(app_id: int, fresh: bool) -> bool:
    """Mark the run as running and point the application at this run's trace (FR-024)."""
    with SessionLocal() as db:
        app = db.get(Application, app_id)
        if app is None:
            return False
        if fresh:
            progress.init(app)       # a resume never resets progress: finished stages keep their state
        app.processing_state = "running"
        tid, sid = tracing.current_ids()   # the root span is current here (specs/007 recruiter feedback)
        if tid:
            app.trace_id, app.trace_span_id = tid, sid
        db.commit()
        return True


def _audit(app_id: int, action: str, detail: str, actor: str = "system") -> None:
    with SessionLocal() as db:
        db.add(AuditLog(actor=actor, action=action, application_id=app_id, detail=detail[:300]))
        db.commit()


def _record_crash(app_id: int, exc: Exception) -> None:
    """After an unexpected failure, mark every unfinished stage as failed so no page waits forever.

    Uses a fresh session, because the failed one may hold a broken transaction. Never raises. The run stays
    `running` with its checkpoint, so it can be resumed.
    """
    try:
        with SessionLocal() as db:
            app = db.get(Application, app_id)
            if app is None:
                return
            progress.fail_rest(app, f"Stopped: {type(exc).__name__}. A person needs to review this application.")
            db.add(AuditLog(actor="system", action="pipeline_error", application_id=app_id, detail=str(exc)[:300]))
            db.commit()
    except Exception:
        pass
