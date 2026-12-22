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
from .parser import extract_text, EMAIL_RE
from . import progress
from .pipeline import process_application

ALLOWED_EXT = {".pdf", ".docx", ".txt"}  # mirrors app.main
MAX_BYTES = 5 * 1024 * 1024
UPLOAD_DIR = Path(__import__("os").getenv("UPLOAD_DIR", "uploads"))

_WORD_RE = re.compile(r"[a-z0-9#+]+")
# Title words too generic to identify a specific role on their own.
_STOPWORDS = {"the", "a", "an", "and", "or", "of", "for", "to", "in", "at", "on",
              "job", "role", "position", "application", "apply", "resume", "cv",
              "senior", "junior", "lead", "staff", "i", "ii", "iii"}


# Word forms that name the same role, folded to one so "Internship" matches an "Intern" job.
_SAME_WORD = {"internship": "intern", "internships": "intern", "interns": "intern"}


def _words(text: str) -> set[str]:
    words = (_SAME_WORD.get(w, w) for w in _WORD_RE.findall((text or "").lower()))
    return {w for w in words if w not in _STOPWORDS}


def pick_resume_attachment(attachments: list[dict]) -> dict | None:
    """First attachment with an allowed extension within the size limit."""
    for a in attachments or []:
        ext = Path(a.get("name", "")).suffix.lower()
        data = a.get("bytes") or b""
        if ext in ALLOWED_EXT and 0 < len(data) <= MAX_BYTES:
            return a
    return None


def match_job(db, subject: str) -> Job | None:
    """Best open-job match by subject/title word overlap. None if no clear match."""
    subj = _words(subject)
    if not subj:
        return None
    best, best_score = None, 0
    for job in db.scalars(select(Job).where(Job.is_open == True)).all():  # noqa: E712
        overlap = len(subj & _words(job.title))
        if overlap > best_score:
            best, best_score = job, overlap
    return best if best_score > 0 else None


def _save_resume(att: dict) -> Path:
    ext = Path(att["name"]).suffix.lower()
    UPLOAD_DIR.mkdir(exist_ok=True)
    path = UPLOAD_DIR / f"{uuid.uuid4().hex}{ext}"
    path.write_bytes(att["bytes"])
    return path


def _candidate_name(msg: dict, resume_path: Path) -> str:
    """Prefer the sender display name; fall back to the resume's first text line."""
    name = (msg.get("from_name") or "").strip()
    if name and "@" not in name:
        return name
    try:
        for line in extract_text(str(resume_path)).splitlines():
            line = line.strip()
            if 2 <= len(line) <= 60 and not EMAIL_RE.search(line) and any(c.isalpha() for c in line):
                return line
    except Exception:
        pass
    return (msg.get("from_email") or "Unknown").split("@")[0]


def ingest_message(db, msg: dict, attachments: list[dict], run_id: int | None = None, on_created=None) -> dict:
    """Create one Application from an email. Returns a result dict with a ``status``.

    status: ingested | duplicate | already_seen | no_resume | no_job_match
    """
    mid = msg.get("id", "")
    if mid and db.scalar(select(Application).where(Application.source_message_id == mid)):
        return {"status": "already_seen", "message_id": mid}

    att = pick_resume_attachment(attachments)
    if not att:
        return {"status": "no_resume", "message_id": mid}

    job = match_job(db, msg.get("subject", ""))
    if not job:
        return {"status": "no_job_match", "message_id": mid, "subject": msg.get("subject", "")}

    sender = (msg.get("from_email") or "").strip()
    path = _save_resume(att)
    name = _candidate_name(msg, path)

    cand = db.scalar(select(Candidate).where(Candidate.email == sender)) if sender else None
    if not cand:
        cand = Candidate(name=name, email=sender, consent=True)  # implied consent (emailed in)
        db.add(cand)
        db.flush()

    dup = db.scalar(select(Application).where(Application.job_id == job.id,
                                             Application.candidate_id == cand.id))
    if dup:
        path.unlink(missing_ok=True)
        return {"status": "duplicate", "message_id": mid, "job_id": job.id, "candidate_id": cand.id}

    application = Application(job_id=job.id, candidate_id=cand.id,
                             resume_path=str(path), source_message_id=mid, processing_run_id=run_id)
    progress.init(application)
    db.add(application)
    db.add(AuditLog(actor="email-intake", action="ingested", application_id=None,
                    detail=f"job={job.id} from={sender} subject={msg.get('subject', '')!r}"))
    db.commit()
    if on_created:  # lets a fetch run show this application before its scoring starts; never blocks intake
        try:
            on_created(application.id)
        except Exception:
            pass
    process_application(application.id)
    return {"status": "ingested", "message_id": mid, "job_id": job.id,
            "candidate_id": cand.id, "application_id": application.id}


def poll_mailbox(mark_read: bool = True, run_id: int | None = None, on_retrieved=None, on_created=None,
                 on_result=None) -> list[dict]:
    """Fetch unread mail from the hiring mailbox and ingest each. Live Graph calls.

    The optional callbacks let a fetch run report progress (see app/runs.py): ``on_retrieved(messages)`` once the
    unread list is known, ``on_created(msg, application_id)`` when an application exists and scoring is about to
    start, and ``on_result(msg, result)`` when a message is finished. A failing callback never stops the batch.
    """
    from . import graph_client as gc

    def _safe(fn, *a):
        if fn:
            try:
                fn(*a)
            except Exception:
                pass

    results = []
    db = SessionLocal()
    try:
        messages = gc.list_unread()
        _safe(on_retrieved, messages)
        for msg in messages:
            try:
                attachments = gc.download_attachments(msg["id"]) if msg.get("has_attachments") else []
                res = ingest_message(db, msg, attachments, run_id=run_id,
                                     on_created=(lambda aid, m=msg: _safe(on_created, m, aid)))
            except Exception as e:  # one bad email must not stop the batch
                db.rollback()
                res = {"status": "error", "message_id": msg.get("id", ""), "error": str(e)}
            results.append(res)
            _safe(on_result, msg, res)
            # Mark read only once we've durably handled it, so a crash re-processes it.
            if mark_read and res["status"] in {"ingested", "duplicate", "already_seen", "no_resume"}:
                try:
                    gc.mark_read(msg["id"])
                except Exception:
                    pass  # stays unread and is skipped as already_seen next time
    finally:
        db.close()
    return results


def _cli() -> None:
    import sys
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
