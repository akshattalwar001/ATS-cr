"""A mailbox fetch as a tracked run, so the recruiter sees real progress instead of a spinner.

The run is a display record only. It never feeds a decision, and a failure to update it never stops intake
(constitution Principle IV). Each update uses its own short session and commits at once, so it cannot hold a
write lock while scoring runs (SQLite has a single writer).
"""
from collections import Counter
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from . import progress
from .db import SessionLocal
from .models import Application, AuditLog, ProcessingRun

STALL_AFTER = timedelta(minutes=10)
OUTCOME_LABELS = {
    "processing": "In progress", "ingested": "New candidate", "duplicate": "Duplicate",
    "already_seen": "Already seen", "no_resume": "No resume attached", "no_job_match": "No matching job",
    "error": "Error",
}
OUTCOME_REASONS = {
    "duplicate": "This person has already applied to that job.",
    "already_seen": "This email was already fetched earlier.",
    "no_resume": "No PDF, Word or text resume was attached.",
    "no_job_match": "The subject shares no word with any open job title. It stays unread for a person.",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def effective_status(run: ProcessingRun) -> str:
    """The stored status, except a run that stopped updating is shown as stalled. Computed, never stored."""
    if run.status == "running" and _now() - (_aware(run.updated_at) or _now()) > STALL_AFTER:
        return "stalled"
    return run.status


def current_run(db) -> ProcessingRun | None:
    """A mailbox run that is still genuinely running (not stalled), if any."""
    for r in db.scalars(select(ProcessingRun).where(ProcessingRun.status == "running")
                        .order_by(ProcessingRun.id.desc())):
        if effective_status(r) == "running":
            return r
    return None


def start(db, user: str) -> tuple[ProcessingRun, bool]:
    """Create a run, or return the one already running. The bool says whether a new run was created."""
    existing = current_run(db)
    if existing:
        return existing, False
    run = ProcessingRun(kind="mailbox", status="running", started_by=user,
                        retrieve={"state": "running", "found": 0, "downloaded": 0, "error": ""}, items=[], tally={})
    db.add(run)
    db.add(AuditLog(actor=user, action="run_started", detail="mailbox"))
    db.commit()
    return run, True


def _update(run_id: int, fn) -> None:
    try:
        with SessionLocal() as db:
            run = db.get(ProcessingRun, run_id)
            if run is None:
                return
            fn(run)
            run.updated_at = _now()
            db.commit()
    except Exception:
        pass  # progress is display only


def _item(msg: dict, **kw) -> dict:
    base = {"message_id": msg.get("id", ""), "subject": (msg.get("subject") or "")[:90]}
    base.update({k: v for k, v in kw.items() if v is not None})
    return base


def _put(run: ProcessingRun, item: dict) -> None:
    items = list(run.items or [])
    for i, it in enumerate(items):
        if it.get("message_id") == item["message_id"]:
            items[i] = {**it, **item}
            break
    else:
        items.append(item)
    run.items = items


def run_mailbox(run_id: int, poll=None) -> None:
    """Background job: fetch the mailbox, ingest and score each resume, and record progress on the run."""
    from .email_intake import poll_mailbox
    poll = poll or poll_mailbox

    def retrieved(messages):
        def f(run):
            run.retrieve = {"state": "done", "found": len(messages), "downloaded": len(messages), "error": ""}
            run.items = [_item(m, outcome="waiting") for m in messages]
        _update(run_id, f)

    def created(msg, application_id):
        _update(run_id, lambda run: _put(run, _item(msg, outcome="processing", application_id=application_id)))

    def result(msg, res):
        status = res.get("status", "error")
        _update(run_id, lambda run: _put(run, _item(
            msg, outcome=status, application_id=res.get("application_id"),
            reason=OUTCOME_REASONS.get(status, (res.get("error") or "")[:120] if status == "error" else ""))))

    try:
        results = poll(run_id=run_id, on_retrieved=retrieved, on_created=created, on_result=result)
    except Exception as e:
        def failed(run):
            run.status = "failed"
            run.finished_at = _now()
            run.retrieve = {**(run.retrieve or {}), "state": "failed", "error": str(e)[:200]}
        _update(run_id, failed)
        _audit("email_fetch_failed", str(e)[:500], run_id)
        return

    counts = Counter(r.get("status", "error") for r in results)

    def done(run):
        run.status = "done"
        run.finished_at = _now()
        run.tally = dict(counts)
        if (run.retrieve or {}).get("state") == "running":
            run.retrieve = {"state": "done", "found": len(results), "downloaded": len(results), "error": ""}
    _update(run_id, done)
    _audit("email_fetched", f"{len(results)} messages: {dict(counts)}", run_id)


def _audit(action: str, detail: str, run_id: int) -> None:
    try:
        with SessionLocal() as db:
            run = db.get(ProcessingRun, run_id)
            db.add(AuditLog(actor=(run.started_by if run else "") or "system", action=action, detail=detail))
            db.commit()
    except Exception:
        pass


def _short_name(name: str) -> str:
    parts = (name or "").split()
    if len(parts) < 2:
        return name or ""
    return f"{parts[0][:1]}. {parts[-1]}"


def app_view(a: Application) -> dict:
    """What a pipeline row needs about one application. Counts and states only, never findings."""
    from .screening import checks_summary
    stages = {s["key"]: {k: v for k, v in s.items() if k != "key" and v not in (None, "")}
              for s in progress.stages_view(a)}
    finished = progress.finished(a)
    return {"application_id": a.id, "candidate": _short_name(a.candidate.name), "score": a.score,
            "screening": checks_summary(a)["outcome"] if finished and a.screening_status else "",
            "decision": a.status, "stages": stages, "finished": finished,
            "stage_list": progress.stages_view(a)}


def view(db, run: ProcessingRun) -> dict:
    """The run as shown on the page and returned by the status route."""
    items = []
    steps_done = steps_total = resumes_done = 0
    n = len(progress.STAGES)
    found = (run.retrieve or {}).get("found", 0)
    for it in (run.items or []):
        row = dict(it)
        row["outcome_label"] = OUTCOME_LABELS.get(it.get("outcome"), "Waiting")
        aid = it.get("application_id")
        a = db.get(Application, aid) if aid else None
        if a is not None:
            v = app_view(a)
            row.update(v)
            for s in v["stage_list"]:
                steps_done += s["state"] in ("done", "flagged", "failed")
            steps_total += n
            resumes_done += bool(v["finished"])
        else:
            steps_total += n
            if it.get("outcome") not in (None, "waiting", "processing"):
                steps_done += n
                resumes_done += 1
        items.append(row)
    status = effective_status(run)
    if status == "done":
        steps_done, resumes_done = steps_total, len(items)
    return {
        "id": run.id, "status": status,
        "updated_at": (_aware(run.updated_at) or _now()).isoformat(timespec="seconds"),
        "retrieve": run.retrieve or {}, "tally": run.tally or {},
        "progress": {"resumes_done": resumes_done, "resumes_total": max(found, len(items)),
                     "steps_done": steps_done, "steps_total": steps_total},
        "items": items,
    }


def summary_line(run: ProcessingRun) -> str:
    labels = {"ingested": "new", "duplicate": "duplicate", "already_seen": "already seen", "no_resume": "no resume",
              "no_job_match": "no job match", "error": "error"}
    tally = run.tally or {}
    if run.status == "failed":
        return "Could not reach the mailbox: " + (run.retrieve or {}).get("error", "")
    total = sum(tally.values())
    if not total:
        return "No new messages in the mailbox."
    return f"Fetched {total} message(s): " + ", ".join(
        f"{n} {labels.get(s, s)}" for s, n in sorted(tally.items(), key=lambda kv: -kv[1]))
