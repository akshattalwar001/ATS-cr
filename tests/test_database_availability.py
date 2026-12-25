"""Behaviour when the database fails (change run-properly-on-postgresql). Offline: errors are raised by the test."""
import asyncio
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DataError, IntegrityError, OperationalError

from app import email_intake, main, schema
from app.db import SessionLocal, engine as app_engine, engine_options, get_db
from app.interview import engine as interview
from app.models import InterviewSession, Job

SECRET = "Zelda Testperson"


def outage():
    return OperationalError("SELECT 1", {"name": SECRET}, Exception(f"server closed the connection {SECRET}"))


def test_postgresql_connections_are_checked_and_values_are_never_logged():
    assert engine_options("postgresql+psycopg://u@h/d") == {"hide_parameters": True, "pool_pre_ping": True}
    assert engine_options("sqlite:///x.db")["hide_parameters"] is True


def test_a_failed_statement_does_not_show_its_values(tmp_path):
    url = f"sqlite:///{(tmp_path / 'v.db').as_posix()}"
    eng = create_engine(url, **engine_options(url))
    with eng.begin() as c:
        c.execute(text("CREATE TABLE t (name TEXT UNIQUE)"))
        c.execute(text("INSERT INTO t VALUES (:n)"), {"n": SECRET})
    with pytest.raises(IntegrityError) as failed, eng.begin() as c:
        c.execute(text("INSERT INTO t VALUES (:n)"), {"n": SECRET})
    assert SECRET not in str(failed.value)
    eng.dispose()


def test_a_page_during_an_outage_is_plain(caplog):
    def broken():
        raise outage()
        yield

    main.app.dependency_overrides[get_db] = broken
    try:
        r = TestClient(main.app).get("/")
    finally:
        main.app.dependency_overrides.pop(get_db)
    assert r.status_code == 503 and "cannot reach its database" in r.text
    assert SECRET not in r.text and "OperationalError" not in r.text and SECRET not in caplog.text


def test_an_application_sent_during_an_outage_leaves_no_file(monkeypatch):
    with SessionLocal() as db:
        job = Job(title=f"Outage {uuid.uuid4().hex[:8]}")
        db.add(job)
        db.commit()
        job_id = job.id

    def broken(*args):
        raise outage()

    monkeypatch.setattr(main, "_save_application", broken)
    before = set(main.UPLOAD_DIR.iterdir())
    r = TestClient(main.app).post(f"/jobs/{job_id}/apply", data={"name": "A B", "email": "a@example.com", "consent": "1"},
                                  files={"resume": ("r.txt", b"python")})
    assert r.status_code == 503 and set(main.UPLOAD_DIR.iterdir()) == before


def test_start_during_an_outage_says_so_in_one_line(monkeypatch):
    def broken(url):
        raise outage()

    monkeypatch.setattr(schema, "state", broken)
    with pytest.raises(SystemExit) as stopped:
        schema.require_current()
    assert "cannot be reached" in str(stopped.value) and "\n" not in str(stopped.value)


# ---------------------------------------------------------------- nothing left behind, nothing held
def files(folder) -> set:
    return set(folder.iterdir()) if folder.is_dir() else set()


def test_a_mailbox_resume_is_deleted_when_the_save_fails(monkeypatch):
    title = f"Orphan {uuid.uuid4().hex[:8]}"
    with SessionLocal() as db:
        db.add(Job(title=title, required_skills=["python"]))
        db.commit()
    before = files(email_intake.UPLOAD_DIR)

    def broken():
        raise outage()

    with SessionLocal() as db:
        monkeypatch.setattr(db, "commit", broken)
        message = {"id": uuid.uuid4().hex, "subject": title, "from_email": "o@example.com", "from_name": "O",
                   "has_attachments": True}
        with pytest.raises(OperationalError):
            email_intake.ingest_message(db, message, [{"name": "r.txt", "bytes": b"python"}])
    assert files(email_intake.UPLOAD_DIR) == before


def test_an_interview_holds_no_connection_while_it_waits_for_the_ai(monkeypatch):
    with SessionLocal() as db:
        job = Job(title=f"Held {uuid.uuid4().hex[:8]}")
        db.add(job)
        db.flush()
        s = InterviewSession(token=uuid.uuid4().hex, job_id=job.id, company="Acme", role="Tester")
        db.add(s)
        db.commit()
        session_id = s.id
    held, busy_before = [], app_engine.pool.checkedout()

    async def waiting(*args, **kwargs):
        held.append(app_engine.pool.checkedout() - busy_before)
        raise RuntimeError("stop here")

    monkeypatch.setattr(interview, "_run_preparation", waiting)
    asyncio.run(interview.prepare(session_id))
    assert held == [0]
    with SessionLocal() as db:
        assert db.get(InterviewSession, session_id).status == "error"      # still recorded for Retry


def test_an_id_no_row_can_have_is_not_found_and_other_data_errors_are_not_hidden():
    class NumericValueOutOfRange(Exception):
        pass

    def broken(error):
        def dependency():
            raise DataError("SELECT 1", {}, error)
            yield
        return dependency

    try:
        main.app.dependency_overrides[get_db] = broken(NumericValueOutOfRange())
        assert TestClient(main.app).get("/jobs/99999999999").status_code == 404
        main.app.dependency_overrides[get_db] = broken(ValueError())
        assert TestClient(main.app, raise_server_exceptions=False).get("/jobs/1").status_code == 500
    finally:
        main.app.dependency_overrides.pop(get_db)
