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
    "no_job_match": "The subject is not close to any open job title. It stays unread for a person.",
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


def start(db, user: str, job_id: int | None = None, job_title: str = "", limit: int | None = None
          ) -> tuple[ProcessingRun, bool]:
    """Create a run, or return the one already running. The bool says whether a new run was created.

    ``job_id`` None means all open jobs. ``limit`` is the most new applications this run may create (specs/009).
    """
    existing = current_run(db)
    if existing:
        return existing, False
    run = ProcessingRun(kind="mailbox", status="running", started_by=user,
                        retrieve={"state": "running", "found": 0, "downloaded": 0, "error": "",
                                  "job_id": job_id, "job_title": job_title or "All open jobs", "limit": limit,
                                  "scanned": 0, "ceiling_hit": False},
                        items=[], tally={})
    db.add(run)
    db.add(AuditLog(actor=user, action="run_started",
                    detail=f"mailbox job={job_id if job_id is not None else 'all'} limit={limit}"))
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
    from .email_intake import WEB_SCAN_LIMIT, poll_mailbox
    poll = poll or poll_mailbox
    with SessionLocal() as db:
        r0 = db.get(ProcessingRun, run_id)
        opts = dict((r0.retrieve or {}) if r0 else {})
    job_id, limit = opts.get("job_id"), opts.get("limit")

    def retrieved(messages):
        def f(run):
            found = (run.retrieve or {}).get("found", 0) + len(messages)
            run.retrieve = {**(run.retrieve or {}), "found": found, "downloaded": found}
        _update(run_id, f)

    def created(msg, application_id):
        _update(run_id, lambda run: _put(run, _item(msg, outcome="processing", application_id=application_id)))

    def result(msg, res):
        status = res.get("status", "error")
        _update(run_id, lambda run: _put(run, _item(
            msg, outcome=status, application_id=res.get("application_id"), match=res.get("match"),
            reason=OUTCOME_REASONS.get(status, (res.get("error") or "")[:120] if status == "error" else ""))))

    summary: dict = {}
    try:
        results = poll(run_id=run_id, on_retrieved=retrieved, on_created=created, on_result=result,
                       job_id=job_id, limit=limit, scan=WEB_SCAN_LIMIT, summary=summary)
    except Exception as e:
        def failed(run):
            run.status = "failed"
            run.finished_at = _now()
            run.retrieve = {**(run.retrieve or {}), "state": "failed", "error": str(e)[:200]}
        _update(run_id, failed)
        _audit("email_fetch_failed", str(e)[:500], run_id)
        return

    counts = Counter(r.get("status", "error") for r in results)

    scanned, ceiling = summary.get("scanned", len(results)), bool(summary.get("ceiling_hit"))

    def done(run):
        run.status = "done"
        run.finished_at = _now()
        run.tally = dict(counts)
        run.retrieve = {**(run.retrieve or {}), "state": "done", "error": "",
                        "scanned": scanned, "ceiling_hit": ceiling}
    _update(run_id, done)
    _audit("email_fetched", f"{len(results)} messages: {dict(counts)} other_job={counts.get('other_job', 0)} "
                            f"left_at_limit={counts.get('left_at_limit', 0)} scanned={scanned} "
                            f"ceiling_hit={ceiling}", run_id)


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
    limit = (run.retrieve or {}).get("limit")
    expected = min(found, limit) if limit else found
    return {
        "id": run.id, "status": status,
        "updated_at": (_aware(run.updated_at) or _now()).isoformat(timespec="seconds"),
        "retrieve": run.retrieve or {}, "tally": run.tally or {},
        "progress": {"resumes_done": resumes_done, "resumes_total": max(expected, len(items)),
                     "steps_done": steps_done, "steps_total": steps_total},
        "items": items,
    }


_SUMMARY_ORDER = [("ingested", "new"), ("duplicate", "duplicate"), ("no_resume", "no resume"),
                  ("already_seen", "already seen"), ("no_job_match", "no job match"), ("error", "error")]


def summary_line(run: ProcessingRun) -> str:
    """One line on what the fetch did (specs/009 FR-010a). Zero parts are left out."""
    tally = run.tally or {}
    retrieve = run.retrieve or {}
    if run.status == "failed":
        return "Could not reach the mailbox: " + retrieve.get("error", "")
    limit = retrieve.get("limit")
    head = retrieve.get("job_title") or "All open jobs"
    head += f", up to {limit}" if limit else ""
    counted = ", ".join(f"{tally[k]} {label}" for k, label in _SUMMARY_ORDER if tally.get(k))
    left = []
    if tally.get("other_job"):
        left.append(f"{tally['other_job']} for other jobs")
    if tally.get("left_at_limit"):
        left.append(f"{tally['left_at_limit']} after reaching the limit")
    if not counted and not left:
        line = f"{head}: no new applicants in the mailbox."
    else:
        line = f"{head}: {counted or '0 new'}."
        if left:
            line += " Left unread: " + ", ".join(left) + "."
    if retrieve.get("ceiling_hit"):
        line += f" Stopped after checking {retrieve.get('scanned', 0)} emails; fetch again for more."
    return line
