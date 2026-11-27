import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/t.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/up"

from app.db import SessionLocal  # noqa: E402
from app.models import Base, Job, Application, Candidate  # noqa: E402
from app.db import engine  # noqa: E402
from app import email_intake  # noqa: E402

Base.metadata.create_all(engine)

RESUME = b"Ann Lee\nSenior Python developer\nExperience 2018 - Present\nSkills: Python, SQL, Docker"


def _seed_job(title):
    """Create an open job with a unique title so match_job resolves unambiguously."""
    db = SessionLocal()
    job = Job(title=title, required_skills=["python"], min_years=1)
    db.add(job)
    db.commit()
    jid = job.id
    db.close()
    return jid


def _msg(mid, subject, from_email="ann@example.com", from_name="Ann Lee", has=True):
    return {"id": mid, "subject": subject, "from_email": from_email,
            "from_name": from_name, "received": "2026-01-01T00:00:00Z", "has_attachments": has}


def test_ingests_resume_and_scores():
    jid = _seed_job("Backend Engineer")
    db = SessionLocal()
    res = email_intake.ingest_message(
        db, _msg("m1", "Application for Backend Engineer", from_email="scores@example.com"),
        [{"name": "ann.txt", "bytes": RESUME}])
    assert res["status"] == "ingested"
    app = db.get(Application, res["application_id"])
    assert app.job_id == jid
    assert app.source_message_id == "m1"
    assert app.score is not None            # pipeline ran
    assert app.candidate.consent is True    # implied consent
    db.close()


def test_duplicate_same_candidate_and_job():
    _seed_job("Data Analyst")
    db = SessionLocal()
    email_intake.ingest_message(db, _msg("d1", "Data Analyst role", from_email="dup@example.com"),
                                [{"name": "r.txt", "bytes": RESUME}])
    res = email_intake.ingest_message(db, _msg("d2", "Data Analyst role again", from_email="dup@example.com"),
                                      [{"name": "r.txt", "bytes": RESUME}])
    assert res["status"] == "duplicate"
    db.close()


def test_same_message_id_is_idempotent():
    _seed_job("Platform Engineer")
    db = SessionLocal()
    r1 = email_intake.ingest_message(db, _msg("same", "Platform Engineer", from_email="idem@example.com"),
                                     [{"name": "r.txt", "bytes": RESUME}])
    assert r1["status"] == "ingested"
    res = email_intake.ingest_message(db, _msg("same", "Platform Engineer", from_email="idem@example.com"),
                                      [{"name": "r.txt", "bytes": RESUME}])
    assert res["status"] == "already_seen"
    db.close()


def test_no_resume_attachment():
    _seed_job("Mobile Developer")
    db = SessionLocal()
    res = email_intake.ingest_message(db, _msg("n1", "Mobile Developer", from_email="noatt@example.com"),
                                      [{"name": "photo.png", "bytes": b"x"}])
    assert res["status"] == "no_resume"
    db.close()


def test_no_job_match_is_skipped():
    _seed_job("Security Engineer")
    db = SessionLocal()
    res = email_intake.ingest_message(db, _msg("u1", "Hello, question about benefits", from_email="q@example.com"),
                                      [{"name": "r.txt", "bytes": RESUME}])
    assert res["status"] == "no_job_match"
    db.close()


def test_name_falls_back_to_resume_when_sender_name_missing():
    _seed_job("Cloud Architect")
    db = SessionLocal()
    res = email_intake.ingest_message(
        db, _msg("f1", "Cloud Architect", from_name="", from_email="noname@example.com"),
        [{"name": "r.txt", "bytes": RESUME}])
    cand = db.get(Candidate, res["candidate_id"])
    assert cand.name == "Ann Lee"
    db.close()
