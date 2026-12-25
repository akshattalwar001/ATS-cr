"""Ingest resumes emailed to the hiring mailbox into the ATS.

``ingest_message`` is deliberately decoupled from Microsoft Graph: it takes a
plain message dict plus already-downloaded attachments, so the whole path
(attachment -> Candidate -> Application -> scoring) is unit-testable with fakes.
``poll_mailbox`` wires the live Graph client to it.

Two policy choices (confirm with the team, easy to change here):
  * Job matching: a resume is matched to an OPEN job by overlap between the
    email subject and the job title (``match_job``). No confident match -> the
    message is left for a human (not marked read), nothing is lost.
  * Consent: emailing a resume to the hiring address is treated as implied
    consent to be considered. Candidates are created with ``consent=True``.
"""
import re
import uuid
from pathlib import Path

from sqlalchemy import select

from .db import SessionLocal
from .models import Application, Candidate, Job, AuditLog
from .parser import candidate_name, extract_text
from . import job_match, progress, textlimits
from .pipeline import process_application

ALLOWED_EXT = {".pdf", ".docx", ".txt"}  # mirrors app.main
MAX_BYTES = 5 * 1024 * 1024
UPLOAD_DIR = Path(__import__("os").getenv("UPLOAD_DIR", "uploads"))

# Kept as aliases for older imports; the rules live in app/job_match.py (specs/009).
_WORD_RE = job_match.WORD_RE
_STOPWORDS = job_match.STOPWORDS
_SAME_WORD = job_match.SAME_WORD


def _words(text: str) -> set[str]:
    return job_match.exact_words(text)


def pick_resume_attachment(attachments: list[dict]) -> dict | None:
    """First attachment with an allowed extension within the size limit."""
    for a in attachments or []:
        ext = Path(a.get("name", "")).suffix.lower()
        data = a.get("bytes") or b""
        if ext in ALLOWED_EXT and 0 < len(data) <= MAX_BYTES:
            return a
    return None


def _open_jobs(db) -> list[Job]:
    return list(db.scalars(select(Job).where(Job.is_open == True).order_by(Job.id)).all())  # noqa: E712


def match_job_detail(db, subject: str, jobs: list[Job] | None = None) -> "job_match.MatchResult | None":
    """Best open job for the subject with how it matched (exact or close words), or None."""
    return job_match.match(subject, _open_jobs(db) if jobs is None else jobs)


def match_job(db, subject: str) -> Job | None:
    """Best open-job match by subject/title words (exact, then close). None if no word in common."""
    m = match_job_detail(db, subject)
    return m.job if m else None


def _save_resume(att: dict) -> Path:
    ext = Path(att["name"]).suffix.lower()
    UPLOAD_DIR.mkdir(exist_ok=True)
    path = UPLOAD_DIR / f"{uuid.uuid4().hex}{ext}"
    path.write_bytes(att["bytes"])
    return path


def _candidate_name(msg: dict, resume_path: Path) -> str:
    """Prefer the sender display name; fall back to the name written on the resume."""
    name = (msg.get("from_name") or "").strip()
    if name and "@" not in name:
        return name
    try:
        found = candidate_name(extract_text(str(resume_path)))
        if found != "Unknown":
            return found
    except Exception:
        pass
    return (msg.get("from_email") or "Unknown").split("@")[0]


def _stored_id(message_id: str) -> str:
    """The same cut when stored and when looked up, so a second fetch still recognises the message."""
    return textlimits.shorten(message_id, textlimits.MESSAGE_ID)


def ingest_message(db, msg: dict, attachments: list[dict], run_id: int | None = None, on_created=None,
                   match=None) -> dict:
    """Create one Application from an email. Returns a result dict with a ``status``.

    status: ingested | duplicate | already_seen | no_resume | no_job_match. ``match`` is a precomputed
    ``job_match.MatchResult`` (poll_mailbox matches before downloading); without it the subject is matched here.
    The subject is checked before the resume, so an unmatched email stays unread for a person (specs/009 FR-009).
    """
    mid = msg.get("id", "")                # results keep the real identifier; the database holds it cut to fit
    if mid and db.scalar(select(Application).where(Application.source_message_id == _stored_id(mid))):
        return {"status": "already_seen", "message_id": mid}

    subject = textlimits.clean(msg.get("subject", ""))
    match = match or match_job_detail(db, subject)
    if not match:
        return {"status": "no_job_match", "message_id": mid, "subject": subject}
    job = match.job

    att = pick_resume_attachment(attachments)
    if not att:
        return {"status": "no_resume", "message_id": mid, "job_id": job.id, "match": match.kind}

    sender = textlimits.clean(msg.get("from_email")).strip()
    if len(sender) > textlimits.EMAIL:     # not an address we can use, and never shortened into a different one
        sender = ""
    path = _save_resume(att)
    try:
        name = textlimits.shorten(_candidate_name(msg, path), textlimits.NAME)

        cand = db.scalar(select(Candidate).where(Candidate.email == sender)) if sender else None
        if not cand:
            cand = Candidate(name=name, email=sender, consent=True, consent_basis="email_implied")  # emailed in
            db.add(cand)
            db.flush()

        dup = db.scalar(select(Application).where(Application.job_id == job.id,
                                                 Application.candidate_id == cand.id))
        if dup:
            path.unlink(missing_ok=True)
            return {"status": "duplicate", "message_id": mid, "job_id": job.id, "candidate_id": cand.id,
                    "match": match.kind}

        application = Application(job_id=job.id, candidate_id=cand.id,
                                 resume_path=str(path), source_message_id=_stored_id(mid), processing_run_id=run_id,
                                 job_match=match.kind, match_subject=textlimits.shorten(subject, textlimits.SUBJECT))
        progress.init(application)
        db.add(application)
        db.add(AuditLog(actor="email-intake", action="ingested", application_id=None,
                        detail=f"job={job.id} match={match.kind} from={sender} subject={subject!r}"))
        db.commit()
    except BaseException:                  # e.g. the database went away: the file has no application
        path.unlink(missing_ok=True)
        raise
    if on_created:  # lets a fetch run show this application before its scoring starts; never blocks intake
        try:
            on_created(application.id)
        except Exception:
            pass
    process_application(application.id)
    return {"status": "ingested", "message_id": mid, "job_id": job.id, "match": match.kind,
            "candidate_id": cand.id, "application_id": application.id}


WEB_SCAN_LIMIT = 500  # how far back one dashboard fetch reads (specs/009 FR-008a)
MARK_READ_STATUSES = {"ingested", "duplicate", "already_seen", "no_resume"}


def poll_mailbox(mark_read: bool = True, run_id: int | None = None, on_retrieved=None, on_created=None,
                 on_result=None, job_id: int | None = None, limit: int | None = None, scan: int | None = None,
                 summary: dict | None = None) -> list[dict]:
    """Fetch unread mail from the hiring mailbox and ingest it. Live Graph calls.

    Reads newest first, a page at a time, at most ``scan`` messages (default ``GRAPH_FETCH_LIMIT``). Each subject is
    matched before anything is downloaded:
      * already ingested -> ``already_seen``; no open job -> ``no_job_match`` (left unread);
      * ``job_id`` set and the subject matches another job -> ``other_job`` (not downloaded, left unread);
      * otherwise the attachments are downloaded and ``ingest_message`` runs.
    With ``limit`` it stops once that many applications were created; in-scope messages already read but not
    handled are ``left_at_limit`` (left unread) and no further page is read. ``summary`` (a dict) receives
    ``scanned`` and ``ceiling_hit``.

    Callbacks report progress (see app/runs.py): ``on_retrieved(messages)`` with each page's in-scope messages,
    ``on_created(msg, application_id)`` when scoring is about to start, ``on_result(msg, result)`` for each
    in-scope message handled. A failing callback never stops the batch.
    """
    from . import graph_client as gc

    def _safe(fn, *a):
        if fn:
            try:
                fn(*a)
            except Exception:
                pass

    max_read = scan or gc.fetch_limit()
    results: list[dict] = []
    scanned = ingested = 0
    stopped = False
    db = SessionLocal()
    try:
        jobs = _open_jobs(db)
        for page in gc.iter_unread_pages(max_read):
            scanned += len(page)
            todo = []
            for msg in page:
                mid = msg.get("id", "")
                if mid and db.scalar(select(Application.id).where(Application.source_message_id == _stored_id(mid))):
                    results.append({"status": "already_seen", "message_id": mid})
                    continue
                m = job_match.match(msg.get("subject", ""), jobs)
                if not m:
                    results.append({"status": "no_job_match", "message_id": mid,
                                    "subject": msg.get("subject", "")})
                elif job_id is not None and m.job.id != job_id:
                    results.append({"status": "other_job", "message_id": mid, "job_id": m.job.id})
                else:
                    todo.append((msg, m))
            _safe(on_retrieved, [msg for msg, _ in todo])
            for msg, m in todo:
                if limit and ingested >= limit:
                    results.append({"status": "left_at_limit", "message_id": msg.get("id", "")})
                    continue
                try:
                    attachments = gc.download_attachments(msg["id"]) if msg.get("has_attachments") else []
                    res = ingest_message(db, msg, attachments, run_id=run_id, match=m,
                                         on_created=(lambda aid, mm=msg: _safe(on_created, mm, aid)))
                except Exception as e:  # one bad email must not stop the batch
                    db.rollback()
                    res = {"status": "error", "message_id": msg.get("id", ""), "error": str(e)}
                results.append(res)
                ingested += res["status"] == "ingested"
                _safe(on_result, msg, res)
                # Mark read only once we've durably handled it, so a crash re-processes it.
                if mark_read and res["status"] in MARK_READ_STATUSES:
                    try:
                        gc.mark_read(msg["id"])
                    except Exception:
                        pass  # stays unread and is skipped as already_seen next time
            if limit and ingested >= limit:
                stopped = True
                break  # never read another page just to count leftovers (FR-008b)
    finally:
        db.close()
    if summary is not None:
        summary["scanned"] = scanned
        summary["ceiling_hit"] = (not stopped) and scanned >= max_read
    return results


def _cli() -> None:
    import sys
    from . import schema
    schema.require_current()
    cmd = sys.argv[1] if len(sys.argv) > 1 else "poll"
    if cmd == "login":
        from . import graph_client as gc
        gc.bootstrap_login()
    elif cmd == "send-test":
        if len(sys.argv) < 3:
            print("usage: python -m app.email_intake send-test you@yourcompany.com")
            return
        from . import graph_client as gc
        gc.send_mail(sys.argv[2], "ATS test email",
                     "This is a test message from the ATS email setup. No action is needed.")
        print("Sent test email to", sys.argv[2])
    elif cmd == "poll":
        for r in poll_mailbox():
            print(r)
    else:
        print("usage: python -m app.email_intake [login|poll|send-test <address>]")


if __name__ == "__main__":
    _cli()
