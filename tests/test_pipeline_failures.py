"""Pipeline failure handling found in code review: no stuck progress, no false 'Passed'. Offline."""
import os
import tempfile
import uuid
from pathlib import Path

_tmp = tempfile.mkdtemp()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_tmp}/t.db")
os.environ.setdefault("UPLOAD_DIR", f"{_tmp}/up")

import pytest  # noqa: E402

import app.pipeline as pipeline  # noqa: E402
from app.orchestration import processing  # noqa: E402
from app import progress  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models import Application, AuditLog, Candidate, Job  # noqa: E402
from app.screening import checks_summary  # noqa: E402

Base.metadata.create_all(engine)
DROP_RESUME = "\n".join(["Summary", "steady engineer " * 20, "Experience",
                            "Director of Engineering, Acme  Jan 2015 - Dec 2018", "Software Engineer, Beta  Jan 2019 - Present",
                            "- Built python services and data tooling for internal teams " * 2,
                            "Skills", "python, sql"])


def _new_app(text: str) -> int:
    path = Path(tempfile.mkdtemp()) / f"{uuid.uuid4().hex}.txt"
    path.write_text(text, encoding="utf-8")
    with SessionLocal() as db:
        job = Job(title=f"Failure test {uuid.uuid4().hex[:6]}", required_skills=["python"], min_years=1)
        cand = Candidate(name="Pat Example", email=f"{uuid.uuid4().hex[:8]}@example.com", phone="", consent=True)
        db.add_all([job, cand])
        db.flush()
        a = Application(job_id=job.id, candidate_id=cand.id, resume_path=str(path))
        progress.init(a)
        db.add(a)
        db.commit()
        return a.id


def test_crash_marks_unfinished_stages_failed(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("scoring blew up")
    monkeypatch.setattr(processing, "score_from_matches", boom)   # the scoring step lives in the graph (specs/011, 012)
    aid = _new_app(DROP_RESUME)
    with pytest.raises(RuntimeError):
        pipeline.process_application(aid)
    with SessionLocal() as db:
        a = db.get(Application, aid)
        assert progress.finished(a)
        assert a.pipeline["scoring"]["state"] == "failed"
        assert db.query(AuditLog).filter_by(action="pipeline_error", application_id=aid).count() == 1


def test_store_failure_never_shows_passed(monkeypatch):
    def fail_store(*a, **k):
        raise RuntimeError("database write failed")
    monkeypatch.setattr(processing, "store_and_decide", fail_store)
    aid = _new_app(DROP_RESUME)
    pipeline.process_application(aid)
    with SessionLocal() as db:
        a = db.get(Application, aid)
        assert a.screening_status == "error"
        assert a.screening_checks["timeline"]["status"] == "failed"
        rows = {r["key"]: r for r in checks_summary(a)["rows"]}
        assert rows["timeline"]["status"] == "failed"
        assert all(r["status"] != "passed" for r in rows.values())
        assert progress.finished(a)
