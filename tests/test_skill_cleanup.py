"""specs/013 FR-013 to FR-015: the library clean-up changes nothing until approved. Offline."""
import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_tmp}/t.db")
os.environ.setdefault("UPLOAD_DIR", f"{_tmp}/up")

from fastapi.testclient import TestClient  # noqa: E402

from app import skill_library as lib  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app, hash_pw  # noqa: E402
from app.models import AuditLog, CompositeSkill, Job, Recruiter  # noqa: E402

Base.metadata.create_all(engine)
EMAIL = "cleanup@x.com"


def setup_module():
    with SessionLocal() as db:
        lib.seed_if_empty(db)
        if not db.query(Recruiter).filter_by(email=EMAIL).first():
            db.add(Recruiter(email=EMAIL, password_hash=hash_pw("pw")))
        for key, parts, reviewed in (("cl outer", ["cl inner"], True), ("cl inner", ["x1"], True),
                                     ("cl made", ["y1", "y2"], False)):
            if not db.query(CompositeSkill).filter_by(key=key).first():
                db.add(CompositeSkill(key=key, name=key, alt_names=[], components=parts, source="job",
                                      reviewed=reviewed))
        db.add(Job(title="Cleanup Job", required_skills=["cl inner"], is_open=True))
        db.commit()


def _parts(key):
    with SessionLocal() as db:
        return db.query(CompositeSkill).filter_by(key=key).one().components


def test_propose_reject_then_approve():
    c = TestClient(app)
    c.post("/recruiter/login", data={"email": EMAIL, "password": "pw"}, follow_redirects=False)
    with SessionLocal() as db:
        found = {p["key"]: p["problem"] for p in lib.cleanup_proposals(db)}
    assert found["cl inner"] == "chain" and found["cl made"] == "invented" and "cl outer" not in found
    page = c.get("/recruiter/skills/cleanup").text
    assert "cl inner" in page and "Cleanup Job" in page and _parts("cl inner") == ["x1"]   # nothing changed

    r = c.post("/recruiter/skills/cleanup/reject", data={"key": "cl inner", "problem": "chain"},
               follow_redirects=False)
    assert "rejected" in r.headers["location"] and _parts("cl inner") == ["x1"]
    assert "Rejected on" in c.get("/recruiter/skills/cleanup").text

    r = c.post("/recruiter/skills/cleanup/approve", data={"key": "cl inner", "problem": "chain"},
               follow_redirects=False)
    assert "approved" in r.headers["location"] and _parts("cl inner") == []
    assert _parts("cl outer") == ["cl inner"] and _parts("cl made") == ["y1", "y2"]
    with SessionLocal() as db:
        actions = [a.action for a in db.query(AuditLog).filter_by(actor=EMAIL)]
    assert {"skill_cleanup_rejected", "skill_cleanup_approved", "rescore_job"} <= set(actions)

    r = c.post("/recruiter/skills/cleanup/approve", data={"key": "cl inner", "problem": "chain"},
               follow_redirects=False)
    assert "stale" in r.headers["location"]


def test_job_form_shows_the_narrowing_saves_the_undo_and_refuses_nesting():
    c = TestClient(app)
    c.post("/recruiter/login", data={"email": EMAIL, "password": "pw"}, follow_redirects=False)
    form = {"job_id": "0", "title": "Narrow Job", "required_skills": "cl outer, cl inner", "nice_skills": "",
            "knockouts": "", "min_years": "0", "education_level": "", "shortlist_threshold": "70",
            "reject_threshold": "35", "is_open": "on", "interview_difficulty": "medium"}
    r = c.post("/recruiter/jobs/save", data={**form, "whole_skills": ["cl outer"]}, follow_redirects=False)
    assert r.status_code == 303
    with SessionLocal() as db:
        job = db.query(Job).filter_by(title="Narrow Job").one()
        assert job.whole_skills == ["cl outer"]
        assert db.query(AuditLog).filter_by(action="job_whole_skill_kept").count() == 1
    edit = c.get(f"/recruiter/jobs/{job.id}/edit").text
    assert "listed separately" in edit and 'name="whole_skills" value="cl outer" checked' in edit

    bad = {**form, "job_id": str(job.id), "required_skills": "cl made", "sk_key": ["cl made"], "sk_name": ["cl made"],
           "sk_components": ["cl outer"], "sk_orig_name": ["cl made"], "sk_orig_components": ["y1, y2"],
           "sk_proposed": ["0"], "sk_alts": [""]}
    page = c.post("/recruiter/jobs/save", data=bad)
    assert "Not saved." in page.text and "has its own parts" in page.text and _parts("cl made") == ["y1", "y2"]
