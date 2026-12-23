import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/t.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/up"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app, hash_pw  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models import Application, Candidate, InterviewSession, Job, Recruiter  # noqa: E402
from app import graph_client  # noqa: E402

EMAIL, PW = "invite-recruiter@x.com", "pw"
JOB = "Invite Test Data Engineer"


def setup_module():
    with SessionLocal() as db:
        db.add(Recruiter(email=EMAIL, password_hash=hash_pw(PW)))
        job = Job(title=JOB, required_skills=["python"], nice_skills=[], min_years=1)
        cand = Candidate(name="Priya Nair", email="priya@example.com", phone="", consent=True)
        db.add_all([job, cand])
        db.flush()
        db.add(Application(job_id=job.id, candidate_id=cand.id, resume_path="a.txt", resume_text="",
                           parsed={}, status="shortlisted"))
        db.add(Application(job_id=job.id, candidate_id=cand.id, resume_path="b.txt", resume_text="",
                           parsed={}, status="new"))
        db.commit()


def _app_id(status):
    with SessionLocal() as db:
        job = db.query(Job).filter_by(title=JOB).one()
        return db.query(Application).filter_by(job_id=job.id, status=status).first().id


@pytest.fixture
def recruiter():
    c = TestClient(app)
    assert c.post("/recruiter/login", data={"email": EMAIL, "password": PW}, follow_redirects=False).status_code == 303
    return c


@pytest.fixture
def outbox(monkeypatch, tmp_path):
    monkeypatch.delenv("INVITE_SEND", raising=False)
    monkeypatch.setenv("OUTBOX_DIR", str(tmp_path / "outbox"))
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://ats.example.com")
    return tmp_path / "outbox"


def _create(c, app_id=None):
    data = {"company": "Cloud Reboot", "difficulty": "easy", "max_questions": 2}
    if app_id:
        data["application_id"] = app_id
    else:
        with SessionLocal() as db:
            data["job_id"] = db.query(Job).filter_by(title=JOB).one().id
    r = c.post("/recruiter/interviews", data=data, follow_redirects=False)
    assert r.status_code == 303
    return int(r.headers["location"].rsplit("/", 1)[1])


def _session(iid):
    with SessionLocal() as db:
        s = db.get(InterviewSession, iid)
        return s.invited_at, s.invited_to, s.invite_mode, s.token


def test_invite_requires_login():
    r = TestClient(app).post("/recruiter/interviews/1/invite", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/recruiter/login"


def test_dry_run_writes_outbox_and_records_it(recruiter, outbox):
    iid = _create(recruiter, _app_id("shortlisted"))
    r = recruiter.post(f"/recruiter/interviews/{iid}/invite", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].endswith("?invite=dry_run")
    at, to, mode, token = _session(iid)
    assert at is not None and to == "priya@example.com" and mode == "dry_run"
    files = list(outbox.glob("*.txt"))
    assert len(files) == 1
    text = files[0].read_text(encoding="utf-8")
    assert "To: priya@example.com" in text
    assert f"https://ats.example.com/interview/{token}" in text  # PUBLIC_BASE_URL, not the recruiter's host
    assert "How your information is used" in text and "scored by an AI interviewer" in text
    assert "Hi Priya" in text
    page = recruiter.get(r.headers["location"]).text
    assert "saved to the outbox folder" in page and "priya@example.com" in page


def test_real_send_uses_graph_and_records_sent(recruiter, outbox, monkeypatch):
    sent = []
    monkeypatch.setenv("INVITE_SEND", "1")
    monkeypatch.setattr(graph_client, "send_mail", lambda to, subject, body: sent.append((to, subject, body)))
    iid = _create(recruiter, _app_id("shortlisted"))
    r = recruiter.post(f"/recruiter/interviews/{iid}/invite", follow_redirects=False)
    assert r.headers["location"].endswith("?invite=sent")
    assert len(sent) == 1 and sent[0][0] == "priya@example.com"
    assert "Your interview for" in sent[0][1]
    assert _session(iid)[2] == "sent" and not outbox.exists()


def test_failed_send_records_nothing(recruiter, outbox, monkeypatch):
    def boom(to, subject, body):
        raise RuntimeError("403")
    monkeypatch.setenv("INVITE_SEND", "1")
    monkeypatch.setattr(graph_client, "send_mail", boom)
    iid = _create(recruiter, _app_id("shortlisted"))
    r = recruiter.post(f"/recruiter/interviews/{iid}/invite", follow_redirects=False)
    assert r.headers["location"].endswith("?invite=failed")
    assert _session(iid)[0] is None
    assert "could not be sent" in recruiter.get(r.headers["location"]).text


def test_only_shortlisted_candidates_can_be_invited(recruiter, outbox):
    iid = _create(recruiter, _app_id("new"))
    assert recruiter.post(f"/recruiter/interviews/{iid}/invite", follow_redirects=False).status_code == 400
    assert not outbox.exists()
    assert "Shortlist the candidate to send an invitation" in recruiter.get(f"/recruiter/interviews/{iid}").text


def test_interview_without_candidate_cannot_be_invited(recruiter, outbox):
    iid = _create(recruiter)
    assert recruiter.post(f"/recruiter/interviews/{iid}/invite", follow_redirects=False).status_code == 400


def test_cannot_invite_after_the_interview_started(recruiter, outbox):
    iid = _create(recruiter, _app_id("shortlisted"))
    with SessionLocal() as db:
        db.get(InterviewSession, iid).status = "awaiting_answer"
        db.commit()
    assert recruiter.post(f"/recruiter/interviews/{iid}/invite", follow_redirects=False).status_code == 400


@pytest.fixture(autouse=True)
def _claude_configured(monkeypatch):
    """Interview set-up needs the Anthropic key (specs/011); agent calls themselves are stubbed."""
    from app import claude_client
    monkeypatch.setattr(claude_client, "available", lambda: True)
