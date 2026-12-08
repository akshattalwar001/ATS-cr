"""Web plumbing shared by every router: templates, recruiter auth, audit trail."""
import os
from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates

from .models import AuditLog

BASE = Path(__file__).parent

templates = Jinja2Templates(directory=str(BASE / "templates"))
templates.env.globals["company"] = os.getenv("COMPANY_NAME", "Cloud Reboot")


class NeedLogin(Exception):
    pass


def current_user(request: Request) -> str:
    u = request.session.get("user")
    if not u:
        raise NeedLogin()
    return u


def audit(db, actor, action, app_id=None, detail=""):
    db.add(AuditLog(actor=actor, action=action, application_id=app_id, detail=detail))
