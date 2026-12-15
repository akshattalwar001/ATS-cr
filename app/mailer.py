"""Candidate email delivery shared by interview invitations and rejection notices.

Sending is off unless INVITE_SEND=1, so a fresh install never emails a candidate by accident.
In dry-run mode the message is written to the outbox folder instead.
"""
import os
import re
from datetime import datetime, timezone
from pathlib import Path


def sending_enabled() -> bool:
    return os.environ.get("INVITE_SEND", "").strip().lower() in ("1", "true", "yes")


def outbox_dir() -> Path:
    return Path(os.environ.get("OUTBOX_DIR", "outbox"))


def deliver(to: str, subject: str, body: str, label: str) -> str:
    """Send the email, or write it to the outbox. Returns "sent" or "dry_run". Raises on send failure.

    `label` names the dry-run file, for example "interview4" or "notice12".
    """
    if sending_enabled():
        from . import graph_client
        graph_client.send_mail(to, subject, body)
        return "sent"
    folder = outbox_dir()
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", to)
    (folder / f"{stamp}-{label}-{safe}.txt").write_text(
        f"To: {to}\nSubject: {subject}\n\n{body}", encoding="utf-8")
    return "dry_run"
