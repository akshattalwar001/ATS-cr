"""The interview graph on Claude (specs/011, contracts/interview_graph.md). Claude is faked; no network."""
import asyncio
import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_tmp}/t.db")
os.environ.setdefault("UPLOAD_DIR", f"{_tmp}/up")

import pytest  # noqa: E402

from app.claude_client import ClaudeError, model_for, tier  # noqa: E402
from app.db import Base, SessionLocal, engine as db_engine  # noqa: E402
from app.interview import engine, graph  # noqa: E402
from app.models import InterviewSession, InterviewTurn, Job  # noqa: E402

Base.metadata.create_all(db_engine)

POSTING = {"title": "Graph Test Engineer", "location": "Remote", "description": "POSTING-MARKER Postgres services",
           "required_skills": ["postgres"], "nice_skills": [], "min_years": 2, "education_level": ""}
CONTEXT = {"evidence": ["RESUME-MARKER built a billing system"]}
PREP = {"question": "Q1: explain indexes", "correct_answer": "REF-1", "research_summary": ["Postgres", "Indexing"]}
FOLLOW = {"question": "Q2: follow-up", "correct_answer": "REF-2"}
EVAL = {"headline": "Solid", "criteria": [{"criterion": "a", "met": True}, {"criterion": "b", "met": True},
                                         {"criterion": "c", "met": False}, {"criterion": "d", "met": True}],
        "strengths": ["Clear"], "gaps": ["Depth"], "suggestion": "Discuss tradeoffs"}
OVERALL = {"headline": "Good", "overall_verdict": "2/2 reviewed.", "key_strengths": ["Fundamentals"],
           "key_areas_to_improve": ["Tradeoffs"], "recommendation": "Advance"}


def _run(coro):
    return asyncio.run(coro)


def _all_answers(fake):
    fake.answers.update(interview_preparation=PREP, interview_followup=FOLLOW, interview_evaluation=EVAL,
                        interview_overall=OVERALL)


# ---------------------------------------------------------------- the graph itself

def test_each_agent_uses_its_step_and_tier(fake_claude):
    _all_answers(fake_claude)
    _run(graph.run("preparation", company="Acme", role="Dev", difficulty="easy", job_posting=POSTING))
    _run(graph.run("followup", previous_question="Q1", company="Acme", role="Dev", difficulty="easy",
                   research_notes="- n", job_posting=POSTING))
    _run(graph.run("evaluation", question="Q1", answer="A", correct_answer="REF", difficulty="easy",
                   research_notes="- n"))
    steps = [c["step"] for c in fake_claude.calls]
    assert steps == ["interview_preparation", "interview_followup", "interview_evaluation"]
    assert [tier(s) for s in steps] == ["strong", "fast", "strong"]
    assert model_for("interview_followup").startswith("claude-haiku")
    assert model_for("interview_evaluation").startswith("claude-sonnet")


def test_preparation_returns_research_notes(fake_claude):
    _all_answers(fake_claude)
    out = _run(graph.run("preparation", company="Acme", role="Dev", difficulty="medium", job_posting=POSTING,
                         candidate_context=CONTEXT, competency="postgres"))
    assert out == {"question": "Q1: explain indexes", "correct_answer": "REF-1",
                   "research_notes": "- Postgres\n- Indexing"}
    prompt = fake_claude.calls[0]["prompt"]
    assert "POSTING-MARKER" in prompt and "RESUME-MARKER" in prompt   # question writers may see both


def test_grading_is_resume_and_posting_blind(fake_claude):
    _all_answers(fake_claude)
    ev = _run(graph.run("evaluation", question="Q1", answer="my answer", correct_answer="REF", difficulty="hard",
                        research_notes="- Postgres"))
    assert ev["score"] == 75 and ev["verdict"] == "correct"          # computed in Python from criteria
    transcript = [{"question": "Q1", "answer": "a", "verdict": "correct", "score": 80, "strengths": ["s"],
                   "gaps": [], "suggestion": "x"}, {"question": "Q2", "answer": "b", "verdict": "incorrect",
                   "score": 20, "strengths": [], "gaps": ["g"], "suggestion": "y"}]
    ov = _run(graph.run("overall", company="Acme", role="Dev", difficulty="hard", transcript=transcript))
    assert ov["average_score"] == 50 and ov["question_count"] == 2
    assert ov["verdict_counts"] == {"correct": 1, "incorrect": 1}
    for call in fake_claude.calls:
        text = call["prompt"] + (call["system"] or "")
        assert "POSTING-MARKER" not in text and "RESUME-MARKER" not in text
        assert "<job_posting>" not in text and "<candidate_background>" not in text


def test_unknown_agent_is_rejected():
    with pytest.raises(ValueError):
        _run(graph.run("nope"))


def test_claude_failure_reaches_the_caller(fake_claude):
    fake_claude.answers["interview_evaluation"] = ClaudeError("down", "failed")
    with pytest.raises(ClaudeError):
        _run(graph.run("evaluation", question="Q", answer="A", correct_answer="R", difficulty="easy",
                       research_notes=""))


# ---------------------------------------------------------------- through the engine (real graph, fake Claude)

def _session(max_questions=2, turns=()):
    with SessionLocal() as db:
        job = Job(title=POSTING["title"], description=POSTING["description"], required_skills=["postgres"],
                  min_years=2)
        db.add(job)
        db.flush()
        s = InterviewSession(token=engine.new_token(), job_id=job.id, company="Acme", role="Dev",
                             difficulty="medium", max_questions=max_questions, created_by="t",
                             status="preparing", research_notes="- Postgres")
        for t in turns:
            s.turns.append(InterviewTurn(**t))
        db.add(s)
        db.commit()
        return s.id


def _get(sid):
    with SessionLocal() as db:
        s = db.get(InterviewSession, sid)
        return s.status, s.error_step, [(t.question, t.answer, bool(t.feedback)) for t in s.turns], s.overall


def _answer(sid, text):
    with SessionLocal() as db:
        s = db.get(InterviewSession, sid)
        s.turns[-1].answer = text
        s.status = "evaluating"
        db.commit()


def test_full_interview_through_the_graph(fake_claude):
    _all_answers(fake_claude)
    sid = _session()
    _run(engine.prepare(sid))
    assert _get(sid)[0] == "awaiting_answer"
    _answer(sid, "first answer")
    _run(engine.evaluate(sid))
    _answer(sid, "second answer")
    _run(engine.evaluate(sid))
    status, _, turns, overall = _get(sid)
    assert status == "completed" and len(turns) == 2 and all(t[2] for t in turns)
    assert overall["headline"] == "Good" and overall["question_count"] == 2


def test_failing_step_sets_error_and_retry_reruns_only_it(fake_claude):
    _all_answers(fake_claude)
    fake_claude.answers["interview_evaluation"] = ClaudeError("down", "failed")
    sid = _session(max_questions=1)
    _run(engine.prepare(sid))
    _answer(sid, "an answer")
    _run(engine.evaluate(sid))
    assert _get(sid)[:2] == ("error", "evaluate")
    prep_calls = sum(c["step"] == "interview_preparation" for c in fake_claude.calls)
    fake_claude.answers["interview_evaluation"] = EVAL
    _run(engine.STEPS["evaluate"](sid))                      # what /retry runs for error_step="evaluate"
    assert _get(sid)[0] == "completed"
    assert sum(c["step"] == "interview_preparation" for c in fake_claude.calls) == prep_calls


def test_interview_started_before_the_migration_continues(fake_claude):
    """Turns written by the old CrewAI agents are plain rows; the graph picks up from them."""
    _all_answers(fake_claude)
    sid = _session(max_questions=1, turns=[{"number": 1, "competency": "postgres", "question": "Old Q1",
                                            "reference_answer": "Old REF", "answer": "old answer"}])
    with SessionLocal() as db:
        db.get(InterviewSession, sid).status = "evaluating"
        db.commit()
    _run(engine.evaluate(sid))
    status, _, turns, overall = _get(sid)
    assert status == "completed" and turns[0][2] and overall["question_count"] == 1


def test_setup_without_key_is_refused(monkeypatch):
    from fastapi.testclient import TestClient

    from app import claude_client
    from app.main import app, hash_pw
    from app.models import Recruiter
    monkeypatch.setattr(claude_client, "available", lambda: False)
    with SessionLocal() as db:
        if not db.query(Recruiter).filter_by(email="graph@x.com").first():
            db.add(Recruiter(email="graph@x.com", password_hash=hash_pw("pw")))
            db.commit()
    c = TestClient(app)
    c.post("/recruiter/login", data={"email": "graph@x.com", "password": "pw"}, follow_redirects=False)
    r = c.post("/recruiter/interviews", data={"company": "Acme", "job_id": "1"})
    assert r.status_code == 503 and "Anthropic key" in r.text
