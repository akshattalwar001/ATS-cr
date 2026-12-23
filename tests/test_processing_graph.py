"""Processing as a resumable LangGraph graph (specs/011 US3, contracts/processing_graph.md). Offline.

Equivalence with the sequential pipeline (SC-002) is checked against tests/data/processing_baseline.json,
recorded from that pipeline with Claude stubbed. Resume tests use an in-memory checkpoint saver.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_tmp}/t.db")
os.environ.setdefault("UPLOAD_DIR", f"{_tmp}/up")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app import orchestration, pipeline  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app as web, hash_pw  # noqa: E402
from app.models import Application, AuditLog, Candidate, Job, Recruiter  # noqa: E402
from app.orchestration import checkpoints, processing  # noqa: E402

Base.metadata.create_all(engine)
ROOT = Path(__file__).resolve().parent.parent
RESUME = "\n".join([
    "Graph Tester", "graph.tester@example.com | +1 555 0999 1234", "", "SUMMARY",
    "Backend engineer building services in python and sql with docker and git. " * 3, "",
    "EXPERIENCE", "Senior Software Engineer, Acme  Jan 2016 - Present", "",
    "EDUCATION", "B.Sc. in Computer Science", "", "SKILLS", "python, sql, git, docker", "",
    "Authorization: I hold a valid work permit."])
FIELDS = ("score", "auto_status", "status", "decision_source", "rejection_state", "shortlist_state",
          "screening_status", "knocked_out", "explanation", "ai_review", "processing_state")


@pytest.fixture(autouse=True)
def memory_saver():
    checkpoints.use_memory()
    yield
    checkpoints._saver = None


@pytest.fixture
def ai(fake_claude):
    fake_claude.answers.update(review="REVIEW", plausibility={"notes": []})
    return fake_claude


_counter = {"n": 0}


def _new_app() -> int:
    """A fresh job with identical settings, and an application to it from the same person."""
    _counter["n"] += 1
    with SessionLocal() as db:
        job = Job(title=f"Graph Job {_counter['n']}", description="Build services.",
                  required_skills=["python", "sql", "git", "docker"], min_years=2, education_level="bachelor",
                  knockouts=["work permit"])
        cand = db.scalar(select(Candidate).where(Candidate.email == "graph.tester@example.com"))
        if cand is None:
            cand = Candidate(name="Graph Tester", email="graph.tester@example.com", phone="+1 555 0999 1234",
                             consent=True)
            db.add(cand)
        db.add(job)
        db.flush()
        path = Path(os.environ["UPLOAD_DIR"]) / f"graph{_counter['n']}.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(RESUME)
        a = Application(job_id=job.id, candidate_id=cand.id, resume_path=str(path))
        db.add(a)
        db.commit()
        return a.id


def _state(aid):
    with SessionLocal() as db:
        a = db.get(Application, aid)
        out = {f: getattr(a, f) for f in FIELDS}
        out["findings"] = sorted(f.kind for f in a.findings)
        out["pipeline"] = {k: v.get("state") for k, v in (a.pipeline or {}).items()}
        return out


def _audit(aid):
    with SessionLocal() as db:
        return sorted(db.scalars(select(AuditLog.action).where(AuditLog.application_id == aid)))


def _fail_once(monkeypatch, node):
    """Make `node` raise the first time it runs, as a crash would."""
    original = getattr(processing, node)
    hit = {"n": 0}

    def flaky(state):
        hit["n"] += 1
        if hit["n"] == 1:
            raise RuntimeError(f"crash in {node}")
        return original(state)
    monkeypatch.setattr(processing, node, flaky)


# ---------------------------------------------------------------- equivalence (SC-002)

def test_demo_data_outcomes_match_the_sequential_pipeline(tmp_path):
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{tmp_path}/snap.db", "UPLOAD_DIR": str(tmp_path / "up"),
           "ATS_RESUME_ON_STARTUP": "0"}
    out = tmp_path / "after.json"
    subprocess.run([sys.executable, str(ROOT / "tests" / "processing_snapshot.py"), str(out)], cwd=ROOT, env=env,
                   check=True, capture_output=True, timeout=600)
    before = json.loads((ROOT / "tests" / "data" / "processing_baseline.json").read_text())["applications"]
    after = json.loads(out.read_text())["applications"]
    assert before.keys() == after.keys()
    diffs = [(k, f) for k in before for f in before[k] if before[k][f] != after[k][f]]
    assert diffs == []


def test_uninterrupted_run_finishes_and_leaves_no_checkpoint(ai):
    aid = _new_app()
    pipeline.process_application(aid)
    s = _state(aid)
    assert s["processing_state"] == "done" and s["ai_review"] == "REVIEW"
    assert s["pipeline"]["done"] == "done"
    assert not checkpoints.exists(aid)
    assert _audit(aid).count("scored") == 1


# ---------------------------------------------------------------- resume (SC-008, FR-017, FR-026)

@pytest.mark.parametrize("node", ["matching", "scoring", "screening", "decisions", "review", "finish"])
def test_resume_after_a_stop_matches_an_uninterrupted_run(ai, monkeypatch, node):
    control = _new_app()
    pipeline.process_application(control)
    expected, expected_audit = _state(control), _audit(control)

    aid = _new_app()
    _fail_once(monkeypatch, node)
    with pytest.raises(RuntimeError):
        pipeline.process_application(aid)
    assert _state(aid)["processing_state"] == "running"
    assert processing.next_node(aid) == node
    assert pipeline.is_unfinished(_load(aid))

    assert pipeline.resume_application(aid, "system") is True
    got = _state(aid)
    assert got == expected
    audit = _audit(aid)
    assert [x for x in audit if x not in ("pipeline_error", "processing_resumed")] == expected_audit
    assert audit.count("processing_resumed") == 1 and audit.count("scored") == 1
    assert not checkpoints.exists(aid)


def _load(aid):
    with SessionLocal() as db:
        return db.get(Application, aid)


def test_recruiter_decision_during_a_stop_is_kept(ai, monkeypatch):
    """FR-027: a person decides while the run is stopped before `decisions`; the resumed run leaves it."""
    aid = _new_app()
    _fail_once(monkeypatch, "decisions")
    with pytest.raises(RuntimeError):
        pipeline.process_application(aid)
    with SessionLocal() as db:
        a = db.get(Application, aid)
        a.status, a.decided_by_human, a.decision_source = "hold", True, "recruiter"
        db.commit()
    assert pipeline.resume_application(aid, "recruiter@x.com")
    s = _state(aid)
    assert s["status"] == "hold" and s["decision_source"] == "recruiter" and s["shortlist_state"] == ""


def test_second_resume_while_running_is_refused(ai):
    aid = _new_app()
    assert orchestration.start(aid)          # a run is active
    try:
        assert pipeline.resume_application(aid, "system") is False
    finally:
        orchestration.finish(aid)


def test_unreadable_checkpoint_restarts_from_the_beginning(ai, monkeypatch):
    aid = _new_app()
    _fail_once(monkeypatch, "screening")
    with pytest.raises(RuntimeError):
        pipeline.process_application(aid)

    def unreadable(app_id):
        raise ValueError("checkpoint from an older graph")
    monkeypatch.setattr(processing, "next_node", unreadable)
    assert pipeline.resume_application(aid, "system")
    assert "processing_restarted" in _audit(aid)
    assert _state(aid)["processing_state"] == "done"
    assert not checkpoints.exists(aid)


def test_startup_resumes_unfinished_and_drops_orphans(ai, monkeypatch):
    aid = _new_app()
    _fail_once(monkeypatch, "review")
    with pytest.raises(RuntimeError):
        pipeline.process_application(aid)
    orphan = _new_app()                       # a checkpoint whose run already finished
    pipeline.process_application(orphan)
    saver = checkpoints.saver()
    saver.put(checkpoints.config(orphan) | {"configurable": {"thread_id": checkpoints.thread_id(orphan),
                                                             "checkpoint_ns": ""}},
              {"v": 1, "id": "x", "ts": "2026-01-01T00:00:00+00:00", "channel_values": {}, "channel_versions": {},
               "versions_seen": {}, "pending_sends": []}, {}, {})
    assert checkpoints.exists(orphan)
    assert pipeline.resume_unfinished() >= 1
    assert _state(aid)["processing_state"] == "done"
    assert not checkpoints.exists(orphan)
    assert any(a.startswith("processing_resumed") for a in _audit(aid))


def test_rescore_deletes_an_old_checkpoint_and_starts_fresh(ai, monkeypatch):
    aid = _new_app()
    _fail_once(monkeypatch, "decisions")
    with pytest.raises(RuntimeError):
        pipeline.process_application(aid)
    assert checkpoints.exists(aid)
    pipeline.process_application(aid)
    assert _state(aid)["processing_state"] == "done" and not checkpoints.exists(aid)


# ---------------------------------------------------------------- the page and route (FR-019, FR-021)

@pytest.fixture
def recruiter():
    with SessionLocal() as db:
        if not db.scalar(select(Recruiter).where(Recruiter.email == "graph-rec@x.com")):
            db.add(Recruiter(email="graph-rec@x.com", password_hash=hash_pw("pw")))
            db.commit()
    c = TestClient(web)
    c.post("/recruiter/login", data={"email": "graph-rec@x.com", "password": "pw"}, follow_redirects=False)
    return c


def test_resume_button_and_route(ai, monkeypatch, recruiter):
    aid = _new_app()
    _fail_once(monkeypatch, "review")
    with pytest.raises(RuntimeError):
        pipeline.process_application(aid)
    page = recruiter.get(f"/recruiter/applications/{aid}").text
    assert "Processing stopped before it finished" in page and "Resume processing" in page
    r = recruiter.post(f"/recruiter/applications/{aid}/resume-processing", follow_redirects=False)
    assert r.status_code == 303 and "resume=started" in r.headers["location"]
    assert _state(aid)["processing_state"] == "done"          # background task ran in the TestClient
    assert "graph-rec@x.com" in _audit_actors(aid, "processing_resumed")
    r = recruiter.post(f"/recruiter/applications/{aid}/resume-processing", follow_redirects=False)
    assert "resume=not_needed" in r.headers["location"]
    assert "Resume processing" not in recruiter.get(f"/recruiter/applications/{aid}").text
    assert recruiter.post("/recruiter/applications/999999/resume-processing").status_code == 404


def _audit_actors(aid, action):
    with SessionLocal() as db:
        return list(db.scalars(select(AuditLog.actor).where(AuditLog.application_id == aid,
                                                             AuditLog.action == action)))


def test_deleting_the_candidate_deletes_the_checkpoint(ai, monkeypatch, recruiter):
    with SessionLocal() as db:
        cand = Candidate(name="Delete Me", email="delete.me@example.com", consent=True)
        job = Job(title="Delete Job", required_skills=["python"])
        db.add_all([cand, job])
        db.flush()
        path = Path(os.environ["UPLOAD_DIR"]) / "delete-me.txt"
        path.write_text(RESUME)
        a = Application(job_id=job.id, candidate_id=cand.id, resume_path=str(path))
        db.add(a)
        db.commit()
        aid, cid = a.id, cand.id
    _fail_once(monkeypatch, "screening")
    with pytest.raises(RuntimeError):
        pipeline.process_application(aid)
    assert checkpoints.exists(aid)
    recruiter.post(f"/recruiter/candidates/{cid}/delete", follow_redirects=False)
    assert not checkpoints.exists(aid)


def test_checkpoint_holds_masked_text_only(ai, monkeypatch):
    aid = _new_app()
    _fail_once(monkeypatch, "review")
    with pytest.raises(RuntimeError):
        pipeline.process_application(aid)
    values = processing.build().get_state(checkpoints.config(aid)).values
    dump = json.dumps(values, default=str)
    assert "graph.tester@example.com" not in dump and "Graph Tester" not in dump and "0999" not in dump
    assert set(values) <= {"app_id", "stop", "masked", "score", "breakdown", "knocked_out"}


def test_saver_creates_its_tables_when_first_built(monkeypatch):
    """T042: PostgresSaver never creates its tables itself, so saver() does, in every process."""
    calls = []

    class FakeSaver:
        def setup(self):
            calls.append("setup")
    monkeypatch.setattr(checkpoints, "_saver", None)
    monkeypatch.setattr(checkpoints, "_make", lambda: FakeSaver())
    first = checkpoints.saver()
    assert checkpoints.saver() is first and calls == ["setup"]


# ---------------------------------------------------------------- specs/012 review fixes

def test_scoring_without_matches_builds_a_keyword_match_never_free_credit(ai):
    """scoring-4 / ui_ops-01: a run resumed at "scoring" from a pre-012 checkpoint has no match_data."""
    aid = _new_app()
    pipeline.process_application(aid)
    with SessionLocal() as db:
        a = db.get(Application, aid)
        a.job.required_skills = ["python", "kubernetes"]
        a.job.knockouts = ["aws"]
        a.match_data = None
        db.commit()
    processing.scoring({"app_id": aid})
    with SessionLocal() as db:
        a = db.get(Application, aid)
        assert a.match_data["method"] == "keyword"
        assert {m["skill"] for m in a.match_data["skills"]} >= {"python", "kubernetes", "aws"}
        assert a.knocked_out and a.auto_status == "review"
        assert a.breakdown["required"] < 50                          # kubernetes is not in the resume
        assert (a.pipeline or {}).get("matching", {}).get("state") == "done"


def test_use_llm_second_opinion_is_stored_and_reused(ai):
    """fr-017: the Claude second opinion is stored with the matches, so scoring them again gives the same score."""
    ai.answers["llm_score"] = {"score": 40, "reason": "first opinion"}
    aid = _new_app()
    with SessionLocal() as db:
        db.get(Application, aid).job.use_llm = True
        db.commit()
    pipeline.process_application(aid)
    with SessionLocal() as db:
        a = db.get(Application, aid)
        first = a.score
        assert a.match_data["llm"] == {"score": 40.0, "reason": "first opinion"}
        assert a.breakdown["llm_score"] == 40 and first == round((a.breakdown["rule_score"] + 40) / 2, 1)
    ai.answers["llm_score"] = {"score": 90, "reason": "changed its mind"}
    calls = len(ai.calls)
    processing.scoring({"app_id": aid})
    with SessionLocal() as db:
        assert db.get(Application, aid).score == first
    assert not [c for c in ai.calls[calls:] if c["step"] == "llm_score"]
