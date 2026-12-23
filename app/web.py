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


def audit(db, actor, action, app_id=None, detail=""):
    db.add(AuditLog(actor=actor, action=action, application_id=app_id, detail=detail))
