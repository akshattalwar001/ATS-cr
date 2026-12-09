"""Interview invitation email: build it, then send it or (by default) write it to a file.

Sending is off unless INVITE_SEND=1, so a fresh install never emails a candidate by accident.
In dry-run mode the message is written to the outbox folder instead, so a recruiter can read
exactly what would be sent. The invitation carries the same notice the candidate must agree
to on the interview page (see notice.py), and never includes scores or resume text.
"""
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from .notice import notice_text


def sending_enabled() -> bool:
    return os.environ.get("INVITE_SEND", "").strip().lower() in ("1", "true", "yes")


def base_url(request_base: str) -> str:
    """Public address candidates can reach. PUBLIC_BASE_URL wins over the recruiter's own address."""
    return (os.environ.get("PUBLIC_BASE_URL") or request_base).rstrip("/")


def build_invitation(s, link: str) -> tuple[str, str]:
    """Subject and plain-text body for the interview's candidate. `s` needs application.candidate."""
    cand = s.application.candidate
    first = (cand.name or "").split()[0] if (cand.name or "").strip() else "there"
    minutes = s.max_questions * 4
    subject = f"Your interview for {s.role} at {s.company}"
    body = (
        f"Hi {first},\n\n"
        f"Thank you for applying for {s.role} at {s.company}. We'd like to invite you to a written "
        f"interview led by an AI interviewer. It takes about {minutes} minutes and you can do it "
        f"whenever suits you.\n\n"
        f"Start here:\n{link}\n\n"
        f"How your information is used:\n{notice_text(s.personalised)}\n"
        f"You will be asked to agree to this on the first page, before any question appears.\n\n"
        f"The link is private to you, so please don't share it.\n\n"
        f"{s.company} hiring team\n"
    )
    return subject, body


def _outbox_dir() -> Path:
    return Path(os.environ.get("OUTBOX_DIR", "outbox"))


def deliver(to: str, subject: str, body: str, interview_id: int) -> str:
    """Send the email, or write it to the outbox. Returns "sent" or "dry_run". Raises on send failure."""
    if sending_enabled():
        from .. import graph_client
        graph_client.send_mail(to, subject, body)
        return "sent"
    folder = _outbox_dir()
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", to)
    (folder / f"{stamp}-interview{interview_id}-{safe}.txt").write_text(
        f"To: {to}\nSubject: {subject}\n\n{body}", encoding="utf-8")
    return "dry_run"
