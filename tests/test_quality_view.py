"""Recruiter quality view (spec 005 US7, T057). Offline."""
import os
import tempfile
from datetime import datetime, timedelta, timezone

_tmp = tempfile.mkdtemp()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_tmp}/t.db")
os.environ.setdefault("UPLOAD_DIR", f"{_tmp}/up")

from fastapi.testclient import TestClient  # noqa: E402

from app import quality  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.main import app, hash_pw  # noqa: E402
from app.models import AICall, AuditLog, Recruiter  # noqa: E402

client = TestClient(app)
EMAIL = "quality@x.com"


def setup_module():
    db = SessionLocal()
    if not db.query(Recruiter).filter_by(email=EMAIL).first():
        db.add(Recruiter(email=EMAIL, password_hash=hash_pw("pw")))
    db.commit()
    db.close()


def _login():
    client.post("/recruiter/login", data={"email": EMAIL, "password": "pw"}, follow_redirects=False)


def _audit(db, action, n, days_ago=1):
    for _ in range(n):
        db.add(AuditLog(actor="t", action=action, at=datetime.now(timezone.utc) - timedelta(days=days_ago)))


def test_login_required():
    c = TestClient(app)
    r = c.get("/recruiter/quality", follow_redirects=False)
    assert r.status_code == 303


def test_summary_counts_rates_and_thresholds():
    db = SessionLocal()
    try:
        base = {d["key"]: d for d in quality.summary(db, 30)["decisions"]}
        _audit(db, "auto_shortlisted", 12)
        _audit(db, "shortlist_confirmed", 7)
        _audit(db, "shortlist_overturned", 3)      # 3 of 10 resolved = 30%: above the 20% alert
        _audit(db, "screening_rejected", 4)
        _audit(db, "screening_confirmed", 2)       # only 2 resolved: not enough data
        _audit(db, "shortlist_overturned", 5, days_ago=60)   # outside a 30-day period
        db.add(AICall(step="review", outcome="ok", duration_ms=1000))
        db.add(AICall(step="review", outcome="ok", duration_ms=3000))
        db.add(AICall(step="review", outcome="rate_limited", duration_ms=500))
        db.add(AICall(step="review", outcome="failed", duration_ms=200))
        db.add(AICall(step="llm_score", outcome="skipped"))
        db.commit()
        q = quality.summary(db, 30)
        d = {x["key"]: x for x in q["decisions"]}
        s = d["shortlist"]
        assert s["made"] - base["shortlist"]["made"] == 12
        if base["shortlist"]["resolved"] == 0:
            assert s["overturn_rate"] == 0.3 and s["alert"]
        r = d["rejection"]
        if base["rejection"]["resolved"] == 0:
            assert r["overturn_rate"] is None
        steps = {x["step"]: x for x in q["steps"]}
        assert steps["review"]["calls"] >= 4
        assert steps["llm_score"]["skipped"] >= 1
    finally:
        db.close()


def test_period_falls_back_to_30():
    assert quality.period("7") == 7 and quality.period("365") == 30 and quality.period("abc") == 30


def test_page_renders_without_names_and_is_audited():
    _login()
    r = client.get("/recruiter/quality?days=bogus")
    assert r.status_code == 200
    assert "Automatic shortlists" in r.text and "AI steps" in r.text and "Last 30 days" in r.text
    assert "@" not in r.text.split("<main", 1)[-1].split("</main>")[0] if "<main" in r.text else True
    db = SessionLocal()
    try:
        last = db.query(AuditLog).filter_by(action="quality_viewed").order_by(AuditLog.id.desc()).first()
        assert last is not None and last.detail == "days=30"
    finally:
        db.close()
