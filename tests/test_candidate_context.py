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
from app.models import Application, Candidate, InterviewSession, InterviewTurn, Job, Recruiter  # noqa: E402
from app.interview import engine, voice  # noqa: E402
from app.interview.candidate_context import _drop_sensitive_sections, build_context, plan_competencies  # noqa: E402
from app.interview.agents._shared import personalisation_block  # noqa: E402

EMAIL, PW = "ctx-recruiter@x.com", "pw"

RESUME = """Ann Lee
ann@example.com
+44 7700 900123
EXPERIENCE
Senior Python developer at Acme. Built a Flask API serving 2M requests a day on AWS and Docker.
Migrated the reporting pipeline from SQL Server to PostgreSQL, cutting nightly runs from 4h to 40m.
Volunteered every weekend at the local food bank and coached a youth football team.
INTERESTS
Hiking, painting and chess.
LANGUAGES
English, Tamil, Spanish
SKILLS
Python, SQL, Docker, AWS
"""


IDS = {}   # filled by setup_module: other test files share the database, so ids are never assumed


def setup_module():
    with SessionLocal() as db:
        db.add(Recruiter(email=EMAIL, password_hash=hash_pw(PW)))
        job = Job(title="Ctx Platform Engineer", required_skills=["python", "sql"], nice_skills=["docker", "aws"], min_years=2)
        cand = Candidate(name="Ann Lee", email="ann@example.com", phone="+44 7700 900123", consent=True)
        db.add_all([job, cand])
        db.flush()
        full = Application(job_id=job.id, candidate_id=cand.id, resume_path="x.txt", resume_text=RESUME,
                           parsed={"years_experience": 6})
        empty = Application(job_id=job.id, candidate_id=cand.id, resume_path="y.txt", resume_text="",
                            parsed={})
        db.add_all([full, empty])
        db.commit()
        IDS.update(job=job.id, cand=cand.id, full=full.id, empty=empty.id)


def _app(app_id):
    """Application with candidate and job loaded, so it still works after the session closes."""
    with SessionLocal() as db:
        a = db.get(Application, app_id)
        if a is not None:
            a.candidate, a.job
        return a


# ---------- candidate_context ----------
def test_context_removes_identity_and_sensitive_sections():
    ctx = build_context(_app(IDS["full"]))
    blob = repr(ctx)
    for leak in ("Ann", "ann@example.com", "7700", "food bank", "football", "Hiking", "chess", "Tamil", "Spanish"):
        assert leak not in blob, leak
    assert any("Flask API" in e for e in ctx["evidence"])
    assert "python" in ctx["skills_matched"] and "docker" in ctx["skills_matched"]
    assert ctx["years_experience"] == 6


def test_context_is_empty_without_usable_resume():
    assert build_context(None) == {}
    assert build_context(_app(IDS["empty"])) == {}


def test_context_snippets_are_capped():
    long = "\n".join(f"Built python service number {i} with SQL reporting and Docker deploys." for i in range(20))
    with SessionLocal() as db:
        a = Application(job_id=IDS["job"], candidate_id=IDS["cand"], resume_path="z.txt", resume_text=long + "\n" + "word " * 40,
                        parsed={})
        db.add(a); db.commit(); aid = a.id
    ctx = build_context(_app(aid))
    assert 0 < len(ctx["evidence"]) <= 6
    assert all(len(e) <= 300 for e in ctx["evidence"])


def test_sensitive_section_dropping_keeps_experience():
    out = _drop_sensitive_sections("EXPERIENCE\nBuilt a Python API.\nHOBBIES\nHiking\nSKILLS\nPython")
    assert "Built a Python API" in out and "Hiking" not in out and "Python" in out


# ---------- competency plan ----------
def test_competencies_cycle_required_then_nice():
    job = Job(title="x", required_skills=["python", "sql"], nice_skills=["docker"])
    assert plan_competencies(job, 5) == ["python", "sql", "docker", "python", "sql"]


def test_competencies_empty_without_job_and_blank_without_skills():
    assert plan_competencies(None, 3) == []
    assert plan_competencies(Job(title="x", required_skills=[], nice_skills=[]), 2) == ["", ""]


# ---------- prompt block ----------
def test_personalisation_block_empty_when_not_personalised():
    assert personalisation_block(None, "") == ""
    assert personalisation_block({}, "") == ""


def test_personalisation_block_warns_against_personal_inference():
    block = personalisation_block({"evidence": ["Built a Flask API"]}, "python")
    assert "<target_competency>python</target_competency>" in block
    assert "<item>Built a Flask API</item>" in block
    assert "Never mention, quote or infer" in block


# ---------- engine: grading never receives resume context ----------
@pytest.fixture
def spies(monkeypatch):
    seen = {"prep": None, "follow": [], "eval": [], "overall": []}

    async def prep(company, role, difficulty, posting, context=None, competency=""):
        seen["prep"] = (context, competency)
        seen["posting"] = posting
        return {"question": "Q1", "correct_answer": "R1", "research_notes": "n"}

    async def follow(question, company, role, difficulty, notes, posting, context=None, competency=""):
        seen["follow"].append((context, competency))
        n = len(seen["follow"]) + 1
        return {"question": f"Q{n}", "correct_answer": f"R{n}"}

    async def ev(question, answer, reference, difficulty, notes):
        seen["eval"].append(question)
        return {"headline": "h", "criteria": [{"criterion": "c", "met": True}], "strengths": [], "gaps": [],
                "suggestion": "s", "score": 100, "verdict": "correct"}

    async def overall(company, role, difficulty, transcript):
        seen["overall"].append(len(transcript))
        return {"headline": "h", "overall_verdict": "v", "key_strengths": [], "key_areas_to_improve": [],
                "recommendation": "r", "average_score": 100, "readiness": "x", "question_count": 1,
                "verdict_counts": {"correct": 1}}

    monkeypatch.setattr(engine, "_run_preparation", prep)
    monkeypatch.setattr(engine, "_run_followup", follow)
    monkeypatch.setattr(engine, "_run_evaluation", ev)
    monkeypatch.setattr(engine, "_run_overall", overall)
    monkeypatch.setattr(voice, "available", lambda: False)
    return seen


def _session(app_id, context, max_q=2):
    with SessionLocal() as db:
        job_id = db.query(Job).filter_by(title="Ctx Platform Engineer").one().id
        s = InterviewSession(token=engine.new_token(), application_id=app_id, job_id=job_id, company="C",
                             role="Backend Engineer", difficulty="medium", max_questions=max_q,
                             candidate_context=context, personalised=bool(context))
        db.add(s); db.commit()
        return s.id


def test_question_steps_get_context_and_competency_grading_does_not(spies):
    asyncio.run(_question_steps(spies))


async def _question_steps(spies):
    ctx = build_context(_app(IDS["full"]))
    sid = _session(IDS["full"], ctx)
    await engine.prepare(sid)
    assert spies["prep"] == (ctx, "python")
    assert spies["posting"]["required_skills"] == ["python", "sql"]

    with SessionLocal() as db:
        s = db.get(InterviewSession, sid)
        s.turns[0].answer = "my answer"
        s.status = "evaluating"; db.commit()
    await engine.evaluate(sid)

    assert spies["follow"] and spies["follow"][-1] == (ctx, "sql")
    with SessionLocal() as db:
        s = db.get(InterviewSession, sid)
        assert [t.competency for t in s.turns] == ["python", "sql"]
        assert s.status == "awaiting_answer"  # question 2 is now waiting for an answer
    assert spies["eval"] == ["Q1"]  # evaluation got only question, answer and reference


def test_non_personalised_interview_passes_no_context(spies):
    asyncio.run(_non_personalised(spies))


async def _non_personalised(spies):
    sid = _session(None, None, max_q=1)
    await engine.prepare(sid)
    # no resume context, but questions still follow the job's competencies
    assert spies["prep"] == (None, "python")


# ---------- routes ----------
@pytest.fixture
def recruiter():
    c = TestClient(app)
    assert c.post("/recruiter/login", data={"email": EMAIL, "password": PW}, follow_redirects=False).status_code == 303
    return c


def _create(c, **form):
    with SessionLocal() as db:
        job_id = db.query(Job).filter_by(title="Ctx Platform Engineer").one().id
    data = {"company": "Cloud Reboot", "job_id": job_id, "difficulty": "medium", "max_questions": 2, **form}
    r = c.post("/recruiter/interviews", data=data, follow_redirects=False)
    assert r.status_code == 303
    iid = int(r.headers["location"].rsplit("/", 1)[1])
    with SessionLocal() as db:
        return db.get(InterviewSession, iid)


def test_create_personalised_stores_context_and_shows_report_panel(recruiter):
    s = _create(recruiter, application_id=IDS["full"], personalise="on")
    assert s.personalised and s.candidate_context and s.candidate_context["evidence"]
    page = recruiter.get(f"/recruiter/interviews/{s.id}").text
    assert "Resume context given to the AI" in page and "Flask API" in page
    assert "Ann" not in page.split("Resume context given to the AI")[1].split("</details>")[0]


def test_create_without_checkbox_is_not_personalised(recruiter):
    s = _create(recruiter, application_id=IDS["full"])
    assert not s.personalised and s.candidate_context is None
    assert "Resume context given to the AI" not in recruiter.get(f"/recruiter/interviews/{s.id}").text


def test_unlinked_interview_has_no_context(recruiter):
    s = _create(recruiter, personalise="on")
    assert not s.personalised and s.candidate_context is None


def test_new_form_offers_checkbox_only_with_resume(recruiter):
    assert "Personalise questions from the resume" in recruiter.get(f"/recruiter/interviews/new?application_id={IDS['full']}").text
    assert "Personalise questions from the resume" not in recruiter.get(f"/recruiter/interviews/new?application_id={IDS['empty']}").text


def test_intro_note_for_personalised_candidate():
    s_id = _session(IDS["full"], build_context(_app(IDS["full"])))
    with SessionLocal() as db:
        token = db.get(InterviewSession, s_id).token
    page = TestClient(app).get(f"/interview/{token}").text
    assert "Your resume is used to help write some of the questions" in page and 'name="agree"' in page


def test_skills_line_is_not_used_as_evidence():
    from app.interview.candidate_context import _snippets
    text = "Python, SQL, Docker, AWS\nBuilt a Python service that reconciles shipment events for the warehouse team."
    snippets = _snippets(text, ["python", "sql", "docker", "aws"])
    assert snippets and all("reconciles" in s for s in snippets)


def test_prompts_frame_questions_around_background_only_when_present():
    from app.interview.agents._shared import personalisation_block as block
    with_bg = block({"evidence": ["Built a Python event pipeline"]}, "python")
    assert "<candidate_background>" in with_bg and "<target_competency>python" in with_bg
    assert block({}, "") == ""
    assert "<candidate_background>" not in block({}, "python")


@pytest.fixture(autouse=True)
def _claude_configured(monkeypatch):
    """Interview set-up needs the Anthropic key (specs/011); agent calls themselves are stubbed."""
    from app import claude_client
    monkeypatch.setattr(claude_client, "available", lambda: True)
