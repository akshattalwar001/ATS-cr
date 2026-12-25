"""Web plumbing shared by every router: templates, recruiter auth, audit trail."""
import os
from pathlib import Path

from fastapi import Depends, Request
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .models import AuditLog, Recruiter

BASE = Path(__file__).parent

templates = Jinja2Templates(directory=str(BASE / "templates"))
templates.env.globals["company"] = os.getenv("COMPANY_NAME", "Cloud Reboot")


class NeedLogin(Exception):
    pass


def current_user(request: Request, db: Session = Depends(get_db)) -> str:
    """The signed-in recruiter's email. The login must still exist and the session must carry its current version,
    so deleting a recruiter or resetting their password ends their sessions at once."""
    u = request.session.get("user")
    if not u:
        raise NeedLogin()
    row = db.execute(select(Recruiter.session_version).where(Recruiter.email == u)).first()
    if row is None or request.session.get("v") != (row[0] or 0):
        request.session.clear()
        raise NeedLogin()
    return u


class NoNullCharacters:
    """Remove null characters typed into an address or a plain form before anything reads them.

    PostgreSQL refuses them even in a search. Multipart forms (with a file) are cleaned by their handler.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            if b"%00" in scope["query_string"]:
                scope = {**scope, "query_string": scope["query_string"].replace(b"%00", b"")}
            headers = dict(scope["headers"])
            if headers.get(b"content-type", b"").startswith(b"application/x-www-form-urlencoded"):
                receive = await _without_nulls(receive)
        await self.app(scope, receive, send)


async def _without_nulls(receive):
    """A `receive` that hands on the whole form body in one piece, cleaned."""
    body, more = b"", True
    while more:
        message = await receive()
        if message["type"] != "http.request":
            break
        body, more = body + message.get("body", b""), message.get("more_body", False)
    pending = [{"type": "http.request", "body": body.replace(b"%00", b"").replace(b"\x00", b""), "more_body": False}]

    async def cleaned():
        return pending.pop() if pending else await receive()
    return cleaned


def audit(db, actor, action, app_id=None, detail=""):
    db.add(AuditLog(actor=actor, action=action, application_id=app_id, detail=detail))
