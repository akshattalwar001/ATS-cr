"""Automatic shortlisting: the system shortlists clear-cut candidates and a recruiter can confirm or overturn.

Constitution Principle II allows exactly two automated outcomes. This is the second: `status` becomes
`shortlisted` only when the rule score is at or above the job's threshold (the existing `decide()` result,
`auto_status == "shortlist"`), the resume has enough text, no screening finding of any kind exists, the
job has automatic shortlisting on and does not use the AI second score, its skills were matched by the AI, and the
fairness lock (app/fairness_gate.py) is open. Nothing here emails or invites the candidate.

Functions add audit rows and never commit; the caller owns the transaction.
"""
from datetime import datetime, timezone

from . import fairness_gate
from .models import Application, AuditLog, Job

OVERTURN_STATUSES = ("new", "hold", "rejected")


def _audit(db, actor: str, action: str, app_id: int, detail: str = ""):
    db.add(AuditLog(actor=actor, action=action, application_id=app_id, detail=detail[:500]))


def _word_count(app: Application) -> int:
    wc = (app.parsed or {}).get("word_count")
    return int(wc) if wc is not None else len((app.resume_text or "").split())


def matched_by_ai(app: Application) -> bool:
    return (app.match_data or {}).get("method") == "ai"


def basis(app: Application, job: Job, finding_count: int, word_count: int, min_words: int):
    """Whether the facts support a shortlist, ignoring who has decided. Returns (ok, reason)."""
    if not job.auto_shortlist:
        return False, "automatic shortlisting is off for this job"
    if app.auto_status != "shortlist":
        return False, "the score is below the shortlist threshold or a knockout was missed"
    if word_count < min_words:
        return False, "too little resume text"
    if finding_count:
        return False, "the application has screening findings"
    if job.use_llm:
        return False, "the job uses the AI second score"
    if not matched_by_ai(app):
        return False, "skills were matched by keywords, not by the AI"
    if fairness_gate.check().locked:
        return False, "automatic shortlisting is locked until the fairness test passes"
    return True, ""


def qualifies(app: Application, job: Job, finding_count: int, word_count: int, min_words: int):
    """Whether `app` may be shortlisted right now. Returns (ok, reason naming the first failed condition)."""
    if app.decided_by_human:
        return False, "a person has decided it"
    if app.shortlist_locked:
        return False, "a recruiter overturned an automatic shortlist"
    if app.status != "new":
        return False, f"status is {app.status}"
    return basis(app, job, finding_count, word_count, min_words)


def apply(db, app: Application, job: Job, min_words: int = 30) -> str:
    """Shortlist a qualifying application or withdraw an unconfirmed automatic one that stopped qualifying.

    Returns "shortlisted", "withdrawn" or "".
    """
    if app.decided_by_human:
        return ""  # a person's decision, or a shortlist a person confirmed, is never touched
    findings, words = len(app.findings or []), _word_count(app)

    if app.shortlist_state == "auto":
        ok, reason = basis(app, job, findings, words, min_words)
        if ok and app.status == "shortlisted":
            return ""
        if app.status == "shortlisted":
            app.status, app.decision_source = "new", ""
        app.shortlist_state = "withdrawn"
        _audit(db, "system", "shortlist_withdrawn", app.id, reason or "no longer shortlisted")
        return "withdrawn"

    ok, _ = qualifies(app, job, findings, words, min_words)
    if not ok:
        return ""
    app.status, app.decision_source = "shortlisted", "shortlist"
    app.shortlist_state = "auto"
    app.auto_shortlisted_at = datetime.now(timezone.utc)
    _audit(db, "system", "auto_shortlisted", app.id,
           f"score={app.score} threshold={job.shortlist_threshold}")
    return "shortlisted"


def confirm(db, app: Application, user: str) -> None:
    """A person agrees with an automatic shortlist: it becomes a human decision the system never changes."""
    app.shortlist_state, app.decided_by_human, app.decision_source = "confirmed", True, "recruiter"
    app.shortlist_reviewed_by, app.shortlist_reviewed_at = user, datetime.now(timezone.utc)
    _audit(db, user, "shortlist_confirmed", app.id)


def overturn(db, app: Application, user: str, status: str) -> None:
    """A person sets another status: the system never shortlists this application again."""
    app.status, app.decided_by_human, app.decision_source = status, True, "recruiter"
    app.shortlist_state, app.shortlist_locked = "overturned", True
    app.shortlist_reviewed_by, app.shortlist_reviewed_at = user, datetime.now(timezone.utc)
    _audit(db, user, "shortlist_overturned", app.id, f"new_status={status}")
