"""AI call recording (specs/005 FR-035): outcomes recorded, never raises, no content stored."""
import os
import tempfile
from types import SimpleNamespace

_tmp = tempfile.mkdtemp()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_tmp}/t.db")
os.environ.setdefault("UPLOAD_DIR", f"{_tmp}/up")

import pytest  # noqa: E402

from app import ai_calls, llm, review  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models import AICall  # noqa: E402
from app.screening import plausibility  # noqa: E402

Base.metadata.create_all(engine)

JOB = SimpleNamespace(title="Dev", description="d", required_skills=["python"], nice_skills=[], min_years=1,
                      education_level="")
SECRET_TEXT = "RESUME-TEXT-MARKER python developer"


def _last(step):
    db = SessionLocal()
    try:
        row = db.query(AICall).filter(AICall.step == step).order_by(AICall.id.desc()).first()
        return row.outcome if row else None
    finally:
        db.close()


class Resp:
    def __init__(self, status, body=None, headers=None):
        self.status_code, self._body, self.headers = status, body, headers or {}

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


def test_skipped_without_keys():
    assert llm.llm_score(SECRET_TEXT, JOB) is None
    assert _last("llm_score") == "skipped"
    assert review.generate_review(SECRET_TEXT, JOB, 50, {}, "") == ""
    assert _last("review") == "skipped"
    assert plausibility.plausibility_notes(SECRET_TEXT, "Dev") == []
    assert _last("plausibility") == "skipped"


@pytest.mark.parametrize("resp,expected,outcome", [
    (Resp(200, {"choices": [{"message": {"content": " Good fit. "}}]}), "Good fit.", "ok"),
    (Resp(429, headers={"retry-after": "60"}), "", "rate_limited"),
    (Resp(500, headers={"retry-after": "60"}), "", "failed"),
])
def test_review_outcomes(monkeypatch, resp, expected, outcome):
    import httpx
    monkeypatch.setenv("GROQ_API_KEY", "k")
    monkeypatch.setattr(httpx, "post", lambda *a, **k: resp)
    assert review.generate_review(SECRET_TEXT, JOB, 50, {}, "") == expected
    assert _last("review") == outcome


def test_review_network_error_is_failed(monkeypatch):
    import httpx
    monkeypatch.setenv("GROQ_API_KEY", "k")

    def boom(*a, **k):
        raise httpx.ConnectError("down")
    monkeypatch.setattr(httpx, "post", boom)
    assert review.generate_review(SECRET_TEXT, JOB, 50, {}, "") == ""
    assert _last("review") == "failed"


def test_plausibility_unreadable_and_ok(monkeypatch):
    import httpx
    monkeypatch.setenv("GROQ_API_KEY", "k")
    monkeypatch.setattr(httpx, "post", lambda *a, **k: Resp(200, {"choices": [{"message": {"content": "no json"}}]}))
    with pytest.raises(plausibility.PlausibilityUnavailable):
        plausibility.plausibility_notes(SECRET_TEXT, "Dev")
    assert _last("plausibility") == "unreadable"
    monkeypatch.setattr(httpx, "post", lambda *a, **k: Resp(200, {"choices": [{"message": {"content": '{"notes": []}'}}]}))
    assert plausibility.plausibility_notes(SECRET_TEXT, "Dev") == []
    assert _last("plausibility") == "ok"


def test_llm_score_ok_unreadable_failed(monkeypatch):
    import anthropic
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    reply = {"text": '{"score": 72, "reason": "fits"}'}

    class Client:
        def __init__(self, *a, **k):
            self.messages = self

        def create(self, **k):
            if reply["text"] is None:
                raise RuntimeError("down")
            return SimpleNamespace(content=[SimpleNamespace(text=reply["text"])])
    monkeypatch.setattr(anthropic, "Anthropic", Client)
    assert llm.llm_score(SECRET_TEXT, JOB) == {"score": 72.0, "reason": "fits"}
    assert _last("llm_score") == "ok"
    reply["text"] = "not json"
    assert llm.llm_score(SECRET_TEXT, JOB) is None
    assert _last("llm_score") == "unreadable"
    reply["text"] = None
    assert llm.llm_score(SECRET_TEXT, JOB) is None
    assert _last("llm_score") == "failed"


def test_record_never_raises_and_ignores_unknown(monkeypatch):
    import app.db as dbmod

    def broken():
        raise RuntimeError("db down")
    monkeypatch.setattr(dbmod, "SessionLocal", broken)
    ai_calls.record("review", "ok", 5)  # must not raise
    ai_calls.record("not_a_step", "ok", 5)


def test_rows_hold_no_text():
    db = SessionLocal()
    try:
        cols = {c.name for c in AICall.__table__.columns}
        assert cols == {"id", "at", "step", "outcome", "duration_ms", "application_id"}
    finally:
        db.close()


def test_timed_records_and_reraises():
    with ai_calls.timed("interview_evaluation"):
        pass
    assert _last("interview_evaluation") == "ok"
    with pytest.raises(ValueError):
        with ai_calls.timed("interview_evaluation"):
            raise ValueError("x")
    assert _last("interview_evaluation") == "failed"


def test_prune_returns_count():
    assert ai_calls.prune(180) >= 0


def test_application_id_comes_from_context():
    with ai_calls.for_application(4242):
        ai_calls.record("review", "skipped")
    ai_calls.record("review", "skipped")
    db = SessionLocal()
    try:
        rows = db.query(AICall).filter(AICall.step == "review").order_by(AICall.id.desc()).limit(2).all()
        assert rows[1].application_id == 4242 and rows[0].application_id is None
    finally:
        db.close()
