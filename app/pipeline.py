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


ROLLOUT_DONE, ROLLOUT_JOB = "matching_rollout_rescore", "matching_rollout_job"


def normalize_job_skills(db, job, actor: str = "system") -> None:
    """Gate 1 for a saved job's three skill fields, with one AI call. Pending work is committed first and the
    library writes right after, so the SQLite write lock is never held across a Claude call (library-07)."""
    from . import skill_library
    values = {f: list(getattr(job, f) or []) for f in ("required_skills", "nice_skills", "knockouts")}
    db.commit()
    keys = skill_library.normalize_fields(db, values, actor=actor)
    db.commit()
    for field in values:
        setattr(job, field, keys[field])


def rollout_rescore() -> int:
    """specs/012 FR-024b, FR-021a: at the first start with skill matching, normalise every open job's skills, flag
    its thresholds for review and re-score its applications that were scored before skill matching.

    Resumable: each job is committed on its own and marked done (`matching_rollout_job`) only after all its
    applications were re-scored; the whole rollout is marked done (`matching_rollout_rescore`) only after every
    job. A restart part-way continues with the jobs not yet done, and skips applications that already have
    matches. Never raises; returns the number of applications re-scored (0 when it already ran)."""
    from sqlalchemy import select
    from .models import Job
    try:
        with SessionLocal() as db:
            if db.scalar(select(AuditLog.id).where(AuditLog.action == ROLLOUT_DONE)):
                return 0
            done_jobs = {d for (d,) in db.execute(select(AuditLog.detail).where(AuditLog.action == ROLLOUT_JOB))}
            job_ids = [j for j in db.scalars(select(Job.id).where(Job.is_open.is_(True)).order_by(Job.id))
                       if f"job={j}" not in done_jobs]
    except Exception:
        log.exception("skill-matching rollout could not start")
        return 0
    total = jobs_done = 0
    for job_id in job_ids:
        try:
            with SessionLocal() as db:
                job = db.get(Job, job_id)
                if job is None:
                    continue
                normalize_job_skills(db, job)
                # Includes runs left "running": process_application starts them fresh (old checkpoint deleted).
                todo = [a.id for a in job.applications if a.match_data is None]
                if todo:
                    job.threshold_review_due = True     # its applications were scored with the old weights
                db.commit()
            for app_id in todo:
                try:
                    process_application(app_id)
                    total += 1
                except Exception:
                    log.exception("rollout re-score of application %s failed", app_id)
            with SessionLocal() as db:
                db.add(AuditLog(actor="system", action=ROLLOUT_JOB, detail=f"job={job_id}"))
                db.commit()
            jobs_done += 1
        except Exception:
            log.exception("skill-matching rollout of job %s failed; it is retried at the next start", job_id)
    if jobs_done == len(job_ids):
        try:
            with SessionLocal() as db:
                db.add(AuditLog(actor="system", action=ROLLOUT_DONE,
                                detail=f"{jobs_done} open jobs, {total} applications re-scored"))
                db.commit()
        except Exception:
            log.exception("could not record the skill-matching rollout as done")
    return total


FAIR_DONE, FAIR_JOB = "fairness_rescore", "fairness_rescore_job"


def fairness_rescore() -> int:
    """specs/013 FR-003, FR-004: once, re-score every application of every job (open and closed), so stored overlap
    findings are replaced and unconfirmed rejections with no factual finding left are withdrawn by screening itself.

    Resumable like the skill-matching rollout: a job is marked done only after its applications were re-scored.
    Recruiter decisions are never changed (screening leaves them alone). Never raises."""
    from sqlalchemy import select
    from .models import Job
    try:
        with SessionLocal() as db:
            if db.scalar(select(AuditLog.id).where(AuditLog.action == FAIR_DONE)):
                return 0
            done_jobs = {d for (d,) in db.execute(select(AuditLog.detail).where(AuditLog.action == FAIR_JOB))}
            job_ids = [j for j in db.scalars(select(Job.id).order_by(Job.id)) if f"job={j}" not in done_jobs]
    except Exception:
        log.exception("fairness re-score could not start")
        return 0
    total = jobs_done = 0
    for job_id in job_ids:
        try:
            with SessionLocal() as db:
                job = db.get(Job, job_id)
                if job is None:
                    jobs_done += 1
                    continue
                todo = [a.id for a in job.applications]
                if todo:
                    normalize_job_skills(db, job)
                db.commit()
            for app_id in todo:
                try:
                    process_application(app_id)
                    total += 1
                except Exception:
                    log.exception("fairness re-score of application %s failed", app_id)
            with SessionLocal() as db:
                db.add(AuditLog(actor="system", action=FAIR_JOB, detail=f"job={job_id}"))
                db.commit()
            jobs_done += 1
        except Exception:
            log.exception("fairness re-score of job %s failed; it is retried at the next start", job_id)
    if jobs_done == len(job_ids):
        try:
            with SessionLocal() as db:
                db.add(AuditLog(actor="system", action=FAIR_DONE,
                                detail=f"{jobs_done} jobs, {total} applications re-scored"))
                db.commit()
        except Exception:
            log.exception("could not record the fairness re-score as done")
    return total


REJECT_RULE_DONE = "auto_reject_correction"


def correct_unfair_rejections() -> int:
    """specs/016 FR-013, FR-014: once, return waiting screening rejections with no serious finding to undecided.

    Uses stored findings and the stored score only: no AI, no email, no shortlisting. Everything, with the "done" mark,
    is one transaction, so a stopped run changes nothing and is repeated at the next start. Never raises."""
    from sqlalchemy import select
    from . import screening
    from .scoring import decide
    try:
        with SessionLocal() as db:
            if db.scalar(select(AuditLog.id).where(AuditLog.action == REJECT_RULE_DONE)):
                return 0
            n = 0
            for app in db.scalars(select(Application).where(Application.rejection_state == "awaiting_confirmation")):
                if not screening.is_waiting(app) or any(f.serious for f in app.findings):
                    continue
                screening.withdraw(db, app, "rule change: only notes to check")
                too_short = len((app.resume_text or "").split()) < MIN_WORDS
                app.auto_status = ("review" if app.score is None or too_short
                                   else decide(app.score, bool(app.knocked_out), app.job))
                n += 1
            db.add(AuditLog(actor="system", action=REJECT_RULE_DONE, detail=f"{n} rejections withdrawn"))
            db.commit()
            return n
    except Exception:
        log.exception("could not correct past automatic rejections; it is retried at the next start")
        return 0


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
