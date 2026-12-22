"""Job form autofill from pasted text (specs/008-job-form-autofill). Offline: Groq is stubbed."""
import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_tmp}/t.db")
os.environ.setdefault("UPLOAD_DIR", f"{_tmp}/up")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import job_autofill  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.main import app, hash_pw  # noqa: E402
from app.models import AICall, AuditLog, Job, Recruiter  # noqa: E402

client = TestClient(app)
EMAIL = "autofill@x.com"
POSTING = ("We are hiring a Senior Data Engineer in Berlin (hybrid). You will build batch and streaming "
           "pipelines for our analytics team. Required: Python, SQL, Spark. Nice to have: Kafka, Airflow. "
           "You need 5+ years of experience, a bachelor's degree and a valid EU work permit.")
AI_FIELDS = {"title": "Senior Data Engineer", "location": "Berlin (hybrid)",
             "description": "Build batch and streaming pipelines.", "required_skills": ["Python", "SQL", "Spark"],
             "nice_skills": ["Kafka", "Airflow"], "knockouts": ["EU work permit"], "min_years": 5.0,
             "education_level": "bachelor"}


def setup_module():
    db = SessionLocal()
    if not db.query(Recruiter).filter_by(email=EMAIL).first():
        db.add(Recruiter(email=EMAIL, password_hash=hash_pw("pw")))
    db.commit()
    db.close()


@pytest.fixture
def logged_in():
    client.post("/recruiter/login", data={"email": EMAIL, "password": "pw"}, follow_redirects=False)
    yield
    client.cookies.clear()


@pytest.fixture
def groq_on(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")


def _count(model, **kw):
    db = SessionLocal()
    try:
        return db.query(model).filter_by(**kw).count()
    finally:
        db.close()


def _form(**over):
    data = {"job_id": "0", "title": "", "location": "", "description": "", "required_skills": "",
            "nice_skills": "", "knockouts": "", "min_years": "0", "education_level": "",
            "shortlist_threshold": "70", "reject_threshold": "35", "is_open": "on", "auto_shortlist": "on",
            "interview_difficulty": "medium", "source_text": POSTING}
    data.update(over)
    return data


# ---------- pure helpers ----------

def test_clean_fields_drops_junk_and_dedups():
    out = job_autofill.clean_fields({
        "title": "  Data Engineer ", "location": "", "description": 42,
        "required_skills": ["Python", "python", " SQL ", "", None, True, "a, b"],
        "nice_skills": "Kafka, Airflow, kafka", "knockouts": {"x": 1},
        "min_years": "3-5 years", "education_level": "Master's", "shortlist_threshold": 99,
        "interview_difficulty": "hard"})
    assert out == {"title": "Data Engineer", "required_skills": ["Python", "SQL", "a b"],
                   "nice_skills": ["Kafka", "Airflow"], "min_years": 3.0, "education_level": "master"}


@pytest.mark.parametrize("raw,expected", [(2.3, 2.5), (-1, None), (80, None), ("none", None), (True, None), (0, None)])
def test_clean_years(raw, expected):
    assert job_autofill.clean_fields({"min_years": raw}).get("min_years") == expected


def test_clean_education_rejects_unknown_level():
    assert "education_level" not in job_autofill.clean_fields({"education_level": "high school"})


def test_clean_fields_handles_non_dict():
    assert job_autofill.clean_fields(["x"]) == {}


def test_merge_fills_only_empty_or_default_fields():
    form = {"title": "My title", "location": "", "min_years": "0", "education_level": "", "required_skills": "Go"}
    merged, filled = job_autofill.merge(form, AI_FIELDS)
    assert merged["title"] == "My title" and merged["required_skills"] == "Go"
    assert merged["location"] == "Berlin (hybrid)" and merged["min_years"] == "5"
    assert merged["nice_skills"] == "Kafka, Airflow" and merged["education_level"] == "bachelor"
    assert "title" not in filled and "required_skills" not in filled and "location" in filled


def test_merge_keeps_typed_years():
    merged, filled = job_autofill.merge({"min_years": "2"}, {"min_years": 5.0})
    assert merged["min_years"] == "2" and filled == []


# ---------- the Groq call ----------

class _Resp:
    def __init__(self, status=200, payload=None, headers=None):
        self.status_code, self._payload, self.headers = status, payload, headers or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)

    def json(self):
        return self._payload


def _reply(content):
    return _Resp(payload={"choices": [{"message": {"content": content}}], "usage": {}, "model": "m"})


def test_extract_ok_parses_and_cleans(monkeypatch, groq_on):
    import httpx
    seen = {}

    def post(url, headers, json, timeout):
        seen["body"] = json
        return _reply('Here you go: {"title": "Data Engineer", "min_years": "4+", "education_level": "phd"}')
    monkeypatch.setattr(httpx, "post", post)
    before = _count(AICall, step="job_autofill", outcome="ok")
    r = job_autofill.extract_job_fields(POSTING)
    assert r.outcome == "ok" and r.fields == {"title": "Data Engineer", "min_years": 4.0, "education_level": "phd"}
    assert seen["body"]["response_format"] == {"type": "json_object"}
    assert POSTING in seen["body"]["messages"][1]["content"]
    assert _count(AICall, step="job_autofill", outcome="ok") == before + 1


def test_extract_unreadable(monkeypatch, groq_on):
    import httpx
    monkeypatch.setattr(httpx, "post", lambda *a, **k: _reply("sorry, I can't"))
    assert job_autofill.extract_job_fields(POSTING).outcome == "unreadable"


def test_extract_server_error_fails_softly(monkeypatch, groq_on):
    import httpx
    monkeypatch.setattr(httpx, "post", lambda *a, **k: _Resp(500, headers={"retry-after": "0"}))
    monkeypatch.setattr("time.sleep", lambda s: None)
    before = _count(AICall, step="job_autofill", outcome="failed")
    assert job_autofill.extract_job_fields(POSTING).outcome == "failed"
    assert _count(AICall, step="job_autofill", outcome="failed") == before + 1


def test_extract_long_rate_limit_does_not_wait(monkeypatch, groq_on):
    import httpx
    monkeypatch.setattr(httpx, "post", lambda *a, **k: _Resp(429, headers={"retry-after": "3600"}))
    monkeypatch.setattr("time.sleep", lambda s: pytest.fail("should not sleep"))
    assert job_autofill.extract_job_fields(POSTING).outcome == "rate_limited"


def test_extract_exception_fails_softly(monkeypatch, groq_on):
    import httpx

    def boom(*a, **k):
        raise httpx.ConnectError("down")
    monkeypatch.setattr(httpx, "post", boom)
    assert job_autofill.extract_job_fields(POSTING).outcome == "failed"


def test_extract_truncates_long_text(monkeypatch, groq_on):
    import httpx
    seen = {}

    def post(url, headers, json, timeout):
        seen["n"] = len(json["messages"][1]["content"])
        return _reply("{}")
    monkeypatch.setattr(httpx, "post", post)
    r = job_autofill.extract_job_fields("word " * 10_000)
    assert r.truncated and seen["n"] < job_autofill.MAX_CHARS + 100


def test_extract_without_key_is_skipped():
    assert job_autofill.extract_job_fields(POSTING).outcome == "skipped"


# ---------- the route and page ----------

def test_route_requires_login():
    r = TestClient(app).post("/recruiter/jobs/autofill", data=_form(), follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/recruiter/login"


def test_route_fills_empty_fields_and_saves_nothing(monkeypatch, logged_in, groq_on):
    monkeypatch.setattr(job_autofill, "extract_job_fields",
                        lambda text: job_autofill.AutofillResult("ok", dict(AI_FIELDS)))
    jobs = _count(Job)
    r = client.post("/recruiter/jobs/autofill", data=_form(title="Typed title"))
    assert r.status_code == 200
    assert 'value="Typed title"' in r.text and 'value="Berlin (hybrid)"' in r.text
    assert 'value="Python, SQL, Spark"' in r.text and 'value="5"' in r.text
    assert '<option value="bachelor" selected' in r.text
    assert "Check every field before saving" in r.text
    assert POSTING[:40] in r.text                          # pasted text is echoed back for a retry
    assert _count(Job) == jobs                             # FR-005: nothing saved
    db = SessionLocal()
    row = db.query(AuditLog).filter_by(action="job_autofill").order_by(AuditLog.id.desc()).first()
    db.close()
    assert row.detail.startswith("filled;") and "location" in row.detail and "title" not in row.detail.split(";")[1]
    assert "Berlin" not in row.detail                      # FR-010: no pasted text in the audit


def test_route_keeps_settings_ai_must_not_touch(monkeypatch, logged_in, groq_on):
    monkeypatch.setattr(job_autofill, "extract_job_fields",
                        lambda text: job_autofill.AutofillResult("ok", dict(AI_FIELDS)))
    r = client.post("/recruiter/jobs/autofill", data=_form(shortlist_threshold="80", interview_difficulty="hard",
                                                           auto_shortlist=""))
    assert 'name="shortlist_threshold" value="80"' in r.text
    assert '<option value="hard" selected' in r.text
    assert 'name="auto_shortlist" checked' not in r.text


def test_route_too_short_makes_no_ai_call(monkeypatch, logged_in, groq_on):
    monkeypatch.setattr(job_autofill, "extract_job_fields", lambda text: pytest.fail("AI called"))
    r = client.post("/recruiter/jobs/autofill", data=_form(source_text="hello world", title="Keep me"))
    assert "at least 30 words" in r.text and 'value="Keep me"' in r.text


def test_route_failure_keeps_typed_values(monkeypatch, logged_in, groq_on):
    monkeypatch.setattr(job_autofill, "extract_job_fields", lambda text: job_autofill.AutofillResult("failed"))
    r = client.post("/recruiter/jobs/autofill", data=_form(title="Mine", required_skills="Go, Rust"))
    assert "isn&#39;t available right now" in r.text or "isn't available right now" in r.text
    assert 'value="Mine"' in r.text and 'value="Go, Rust"' in r.text and POSTING[:40] in r.text


def test_route_without_key_is_unavailable(logged_in):
    r = client.post("/recruiter/jobs/autofill", data=_form())
    assert "set up (no AI key)" in r.text


def test_route_rejects_existing_job(logged_in, groq_on):
    assert client.post("/recruiter/jobs/autofill", data=_form(job_id="5")).status_code == 400


def test_new_page_shows_card_edit_page_does_not(logged_in, groq_on):
    assert "Fill the form" in client.get("/recruiter/jobs/new").text
    db = SessionLocal()
    job = Job(title="Existing", required_skills=["x"])
    db.add(job)
    db.commit()
    jid = job.id
    db.close()
    page = client.get(f"/recruiter/jobs/{jid}/edit").text
    assert "Fill the form" not in page and "Autofill from text" not in page and 'value="Existing"' in page


def test_new_page_without_key_says_not_set_up(logged_in):
    page = client.get("/recruiter/jobs/new").text
    assert "Autofill isn" in page and "Fill the form</button>" not in page
