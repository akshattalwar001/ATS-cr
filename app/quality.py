"""Recruiter quality view (specs/005 US7, contracts/quality-view.md).

How often automated decisions were confirmed or overturned, and how healthy the AI steps are. Counts and rates only:
never a candidate name, contact detail, resume text or individual score.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from .ai_calls import STEPS
from .models import AICall, Application, AuditLog

PERIODS = (7, 30, 90)
MIN_RESOLVED = 10
ALERT_RATE = 0.20
STEP_LABELS = {"llm_score": "AI second-opinion score", "review": "AI written review", "plausibility": "AI notes",
               "job_autofill": "Job autofill", "skill_normalize": "Skill normalisation (jobs)",
               "skill_match": "Skill matching (resumes)",
               "interview_preparation": "Interview: first question", "interview_followup": "Interview: next questions",
               "interview_evaluation": "Interview: grading", "interview_overall": "Interview: report"}
DECISIONS = {
    "shortlist": {"label": "Automatic shortlists", "made": "auto_shortlisted", "confirmed": "shortlist_confirmed",
                  "overturned": "shortlist_overturned", "withdrawn": "shortlist_withdrawn"},
    "rejection": {"label": "Automatic screening rejections", "made": "screening_rejected",
                  "confirmed": "screening_confirmed", "overturned": "screening_overturned",
                  "withdrawn": "screening_rejection_withdrawn"},
}


def period(days) -> int:
    try:
        d = int(days)
    except (TypeError, ValueError):
        return 30
    return d if d in PERIODS else 30


def _pct(values: list[int], q: float) -> int | None:
    if not values:
        return None
    s = sorted(values)
    return s[min(len(s) - 1, int(round(q * (len(s) - 1))))]


def summary(db, days: int, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    counts = dict(db.execute(select(AuditLog.action, func.count()).where(AuditLog.at >= since)
                             .group_by(AuditLog.action)).all())
    pending = {
        "shortlist": db.scalar(select(func.count()).select_from(Application).where(Application.shortlist_state == "auto")) or 0,
        "rejection": db.scalar(select(func.count()).select_from(Application)
                               .where(Application.rejection_state == "awaiting_confirmation")) or 0,
    }
    decisions = []
    for key, d in DECISIONS.items():
        confirmed, overturned = counts.get(d["confirmed"], 0), counts.get(d["overturned"], 0)
        resolved = confirmed + overturned
        rate = overturned / resolved if resolved >= MIN_RESOLVED else None
        decisions.append({"key": key, "label": d["label"], "made": counts.get(d["made"], 0), "confirmed": confirmed,
                          "overturned": overturned, "withdrawn": counts.get(d["withdrawn"], 0),
                          "unconfirmed": pending[key], "resolved": resolved, "overturn_rate": rate,
                          "alert": rate is not None and rate > ALERT_RATE})

    first = db.scalar(select(func.min(AICall.at)))
    rows = db.execute(select(AICall.step, AICall.outcome, AICall.duration_ms).where(AICall.at >= since)).all()
    steps = []
    for step in STEPS:
        mine = [r for r in rows if r.step == step]
        tried = [r for r in mine if r.outcome != "skipped"]
        ok = [r.duration_ms for r in tried if r.outcome == "ok"]
        bad = sum(1 for r in tried if r.outcome in ("failed", "unreadable"))
        limited = sum(1 for r in tried if r.outcome == "rate_limited")
        steps.append({"step": step, "label": STEP_LABELS[step], "calls": len(tried),
                      "skipped": len(mine) - len(tried),
                      "failure_rate": bad / len(tried) if tried else None,
                      "rate_limited": limited / len(tried) if tried else None,
                      "median_ms": _pct(ok, 0.5), "p90_ms": _pct(ok, 0.9)})
    first_aware = first if first is None or first.tzinfo else first.replace(tzinfo=timezone.utc)
    return {"days": days, "periods": PERIODS, "decisions": decisions, "steps": steps,
            "min_resolved": MIN_RESOLVED, "alert_rate": ALERT_RATE,
            "recorded_since": first_aware, "partly_unrecorded": first_aware is None or first_aware > since}
