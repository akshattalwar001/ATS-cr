import asyncio
import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/t.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/up"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app, hash_pw  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models import InterviewSession, Job, Recruiter  # noqa: E402
from app.interview import engine, voice  # noqa: E402

EMAIL, PW = "iv-recruiter@x.com", "pw"


JOB_TITLE = "Interview Test Backend Engineer"


def setup_module():
    with SessionLocal() as db:
        db.add(Recruiter(email=EMAIL, password_hash=hash_pw(PW)))
        db.add(Job(title=JOB_TITLE, description="Own our Postgres services.",
                   required_skills=["postgres", "indexing"], nice_skills=["redis"], min_years=3))
        db.commit()


@pytest.fixture
def agents(monkeypatch):
    """Stand-ins for the four interview agents; records how often each ran."""
    calls = {"prep": 0, "followup": 0, "eval": 0, "overall": 0, "fail_prep": False}

    async def prep(company, role, difficulty, posting, context=None, competency=""):
        calls["prep"] += 1
        calls["posting"] = posting
        if calls["fail_prep"]:
            raise RuntimeError("Preparation agent failed: boom")
        return {"question": "Q1: explain indexes", "correct_answer": "REF-1 b-trees", "research_notes": "- notes"}

    async def followup(question, company, role, difficulty, notes, posting, context=None, competency=""):
        calls["followup"] += 1
        assert notes == "- notes"
        assert posting["title"] == JOB_TITLE
        n = int(question[1]) + 1
        return {"question": f"Q{n}: follow-up", "correct_answer": f"REF-{n}"}

    async def evaluation(question, answer, reference, difficulty, notes):
        calls["eval"] += 1
        return {"headline": f"Solid on {question[:2]}", "criteria": [{"criterion": "Mentions b-trees", "met": True},
                {"criterion": "Covers write cost", "met": False}], "strengths": ["Clear"], "gaps": ["Write cost"],
                "suggestion": "Discuss tradeoffs", "score": 50, "verdict": "partially_correct"}

    async def overall(company, role, difficulty, transcript):
        calls["overall"] += 1
        return {"headline": "Promising backend candidate", "overall_verdict": f"{len(transcript)} answers reviewed.",
                "key_strengths": ["Fundamentals"], "key_areas_to_improve": ["Tradeoffs"],
                "recommendation": "Advance to a technical round", "average_score": 50, "readiness": "Needs practice",
                "question_count": len(transcript), "verdict_counts": {"partially_correct": len(transcript)}}

    monkeypatch.setattr(engine, "_run_preparation", prep)
    monkeypatch.setattr(engine, "_run_followup", followup)
    monkeypatch.setattr(engine, "_run_evaluation", evaluation)
    monkeypatch.setattr(engine, "_run_overall", overall)
    monkeypatch.setattr(voice, "available", lambda: False)
    return calls


@pytest.fixture
def recruiter():
    c = TestClient(app)
    assert c.post("/recruiter/login", data={"email": EMAIL, "password": PW}, follow_redirects=False).status_code == 303
    return c


def _job_id():
    with SessionLocal() as db:
        return db.query(Job).filter_by(title=JOB_TITLE).one().id


def _create(recruiter, **form):
    data = {"company": "Cloud Reboot", "job_id": _job_id(), "difficulty": "medium", "max_questions": 2, **form}
    r = recruiter.post("/recruiter/interviews", data=data, follow_redirects=False)
    assert r.status_code == 303
    iid = int(r.headers["location"].rsplit("/", 1)[1])
    with SessionLocal() as db:
        return iid, db.get(InterviewSession, iid).token


def test_recruiter_interview_pages_require_login():
    c = TestClient(app)
    for path in ("/recruiter/interviews", "/recruiter/interviews/new", "/recruiter/interviews/1"):
        r = c.get(path, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/recruiter/login"


def test_interview_needs_an_ats_job(recruiter):
    r = recruiter.post("/recruiter/interviews", data={"company": "Cloud Reboot", "difficulty": "easy",
                                                       "max_questions": 1}, follow_redirects=False)
    assert r.status_code == 400 and "ATS job" in r.text


def test_new_form_asks_for_a_job_when_not_linked(recruiter):
    page = recruiter.get("/recruiter/interviews/new").text
    assert 'name="job_id"' in page and JOB_TITLE in page
    assert 'name="role"' in page and "required" not in page.split('name="role"')[1].split(">")[0]


def test_questions_are_built_from_the_posting(agents, recruiter):
    iid, token = _create(recruiter)
    asyncio.run(engine.prepare(_session_id(token)))
    assert agents["posting"]["required_skills"] == ["postgres", "indexing"]
    assert agents["posting"]["description"] == "Own our Postgres services."


def _session_id(token):
    with SessionLocal() as db:
        return db.query(InterviewSession).filter_by(token=token).one().id


def test_interview_does_not_start_without_agreement(agents, recruiter):
    iid, token = _create(recruiter)
    c = TestClient(app)
    c.post(f"/interview/{token}/begin", follow_redirects=False)
    with SessionLocal() as db:
        s = db.get(InterviewSession, iid)
        assert s.status == "ready" and s.consented_at is None and s.consent_notice == ""
    assert agents["prep"] == 0


def test_agreement_stores_notice_and_time_and_shows_in_report(agents, recruiter):
    iid, token = _create(recruiter)
    TestClient(app).post(f"/interview/{token}/begin", data={"agree": "on"}, follow_redirects=False)
    with SessionLocal() as db:
        s = db.get(InterviewSession, iid)
        assert s.status != "ready" and s.consented_at is not None
        assert "scored by an AI interviewer" in s.consent_notice
        assert "resume" not in s.consent_notice  # not personalised: no resume sentence
    page = recruiter.get(f"/recruiter/interviews/{iid}").text
    assert "Notice the candidate agreed to" in page and "Agreed" in page


def test_unknown_token_is_404():
    assert TestClient(app).get("/interview/not-a-real-token").status_code == 404


def test_full_interview(agents, recruiter):
    iid, token = _create(recruiter)
    candidate = TestClient(app)  # no recruiter session: the link alone gets you in
    assert "I agree, begin interview" in candidate.get(f"/interview/{token}").text

    candidate.post(f"/interview/{token}/begin", data={"agree": "on"})
    page = candidate.get(f"/interview/{token}").text
    assert "Q1: explain indexes" in page and "Question 1 of 2" in page
    assert "REF-1" not in page  # reference answers stay with the recruiter
    assert agents["followup"] == 1  # question 2 was prefetched while the candidate reads question 1

    candidate.post(f"/interview/{token}/answer", data={"answer": "Indexes use b-trees."})
    page = candidate.get(f"/interview/{token}").text
    assert "Q2: follow-up" in page and "Indexes use b-trees." in page
    assert agents["followup"] == 1  # used the prefetched question instead of generating another

    candidate.post(f"/interview/{token}/answer", data={"answer": "Second answer."})
    page = candidate.get(f"/interview/{token}").text
    assert "Your interview is complete" in page
    # Candidates never see the report, verdicts or scores.
    assert "Promising backend candidate" not in page and "partially" not in page.lower()
    assert (agents["prep"], agents["eval"], agents["overall"]) == (1, 2, 1)

    report = recruiter.get(f"/recruiter/interviews/{iid}").text
    for text in ("Promising backend candidate", "Advance to a technical round", "REF-1", "REF-2",
                 "Indexes use b-trees.", "Mentions b-trees", "Partially correct", "Completed"):
        assert text in report
    assert "Backend Engineer" in recruiter.get("/recruiter/interviews").text
    assert "interview_completed" in recruiter.get("/recruiter/audit").text


def test_answers_ignored_outside_answer_step(agents, recruiter):
    _, token = _create(recruiter)
    c = TestClient(app)
    c.post(f"/interview/{token}/answer", data={"answer": "too early"})
    with SessionLocal() as db:
        s = db.query(InterviewSession).filter_by(token=token).one()
        assert s.status == "ready" and not s.turns
    c.post(f"/interview/{token}/begin", data={"agree": "on"})
    c.post(f"/interview/{token}/answer", data={"answer": "   "})  # blank answers are not accepted
    with SessionLocal() as db:
        s = db.query(InterviewSession).filter_by(token=token).one()
        assert s.status == "awaiting_answer" and s.turns[0].answer is None
    assert agents["eval"] == 0


def test_finish_early_without_answers(agents, recruiter):
    iid, token = _create(recruiter)
    c = TestClient(app)
    c.post(f"/interview/{token}/begin", data={"agree": "on"})
    c.post(f"/interview/{token}/finish")
    assert "Your interview is complete" in c.get(f"/interview/{token}").text
    assert agents["overall"] == 0
    assert "finished without answering" in recruiter.get(f"/recruiter/interviews/{iid}").text


def test_agent_failure_can_be_retried(agents, recruiter):
    iid, token = _create(recruiter)
    c = TestClient(app)
    agents["fail_prep"] = True
    c.post(f"/interview/{token}/begin", data={"agree": "on"})
    assert "Try again" in c.get(f"/interview/{token}").text
    assert "boom" in recruiter.get(f"/recruiter/interviews/{iid}").text

    agents["fail_prep"] = False
    c.post(f"/interview/{token}/retry")
    assert "Q1: explain indexes" in c.get(f"/interview/{token}").text


def test_overall_failure_still_completes(agents, recruiter, monkeypatch):
    async def broken(*a):
        raise RuntimeError("overall down")
    monkeypatch.setattr(engine, "_run_overall", broken)
    iid, token = _create(recruiter, max_questions=1)
    c = TestClient(app)
    c.post(f"/interview/{token}/begin", data={"agree": "on"})
    c.post(f"/interview/{token}/answer", data={"answer": "Only answer."})
    assert "Your interview is complete" in c.get(f"/interview/{token}").text
    report = recruiter.get(f"/recruiter/interviews/{iid}").text
    assert "Summary unavailable" in report and "Only answer." in report


def test_voice_endpoints_degrade_when_server_down(agents, recruiter, monkeypatch):
    _, token = _create(recruiter)
    c = TestClient(app)
    c.post(f"/interview/{token}/begin", data={"agree": "on"})

    def down(*a, **k):
        raise ConnectionError("no server")
    monkeypatch.setattr(voice, "synthesize", down)
    monkeypatch.setattr(voice, "transcribe", down)
    assert c.get(f"/interview/{token}/question.wav").status_code == 503
    r = c.post(f"/interview/{token}/transcribe", files={"audio": ("a.webm", b"xx", "audio/webm")})
    assert r.status_code == 503 and "type your answer" in r.json()["error"]


def _set_job_difficulty(level):
    with SessionLocal() as db:
        db.query(Job).filter_by(title=JOB_TITLE).one().interview_difficulty = level
        db.commit()


def test_difficulty_comes_from_the_job_not_the_form(recruiter):
    _set_job_difficulty("hard")
    try:
        iid, _ = _create(recruiter, difficulty="easy")  # a posted level is ignored
        with SessionLocal() as db:
            assert db.get(InterviewSession, iid).difficulty == "hard"
        page = recruiter.get("/recruiter/interviews/new").text
        assert 'name="difficulty"' not in page and f"{JOB_TITLE} · Hard" in page
    finally:
        _set_job_difficulty("medium")


def test_job_form_saves_interview_difficulty(recruiter):
    base = {"job_id": _job_id(), "title": JOB_TITLE, "description": "Own our Postgres services.",
            "required_skills": "postgres, indexing", "nice_skills": "redis", "min_years": 3, "is_open": "on"}
    try:
        assert recruiter.post("/recruiter/jobs/save", data={**base, "interview_difficulty": "easy"},
                              follow_redirects=False).status_code == 303
        with SessionLocal() as db:
            assert db.get(Job, _job_id()).interview_difficulty == "easy"
        assert 'value="easy" selected' in recruiter.get(f"/recruiter/jobs/{_job_id()}/edit").text
        r = recruiter.post("/recruiter/jobs/save", data={**base, "interview_difficulty": "extreme"},
                           follow_redirects=False)
        assert r.status_code == 400
    finally:
        _set_job_difficulty("medium")


@pytest.fixture(autouse=True)
def _claude_configured(monkeypatch):
    """Interview set-up needs the Anthropic key (specs/011); agent calls themselves are stubbed."""
    from app import claude_client
    monkeypatch.setattr(claude_client, "available", lambda: True)
