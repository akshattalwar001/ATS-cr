"""Recovery after PostgreSQL restarts or is down. Run by `python tools/test_postgres.py`, skipped otherwise."""
import os
import subprocess
import time
import uuid

import pytest
from fastapi.testclient import TestClient

CONTAINER = os.getenv("ATS_TEST_PG_CONTAINER")
pytestmark = pytest.mark.skipif(not CONTAINER, reason="needs the throwaway PostgreSQL of tools/test_postgres.py")


def docker(*args: str) -> int:
    return subprocess.run(["docker", *args], capture_output=True, timeout=120).returncode


def wait_until_ready() -> None:
    for _ in range(60):
        if docker("exec", CONTAINER, "pg_isready", "-h", "127.0.0.1", "-U", "postgres") == 0:
            return
        time.sleep(1)
    raise AssertionError("PostgreSQL did not come back")


def apply_and_read_state(client) -> str:
    from app.db import SessionLocal
    from app.models import Application, Candidate, Job
    with SessionLocal() as db:
        job = Job(title=f"Restart {uuid.uuid4().hex[:8]}", required_skills=["python"])
        db.add(job)
        db.commit()
        job_id = job.id
    email = f"restart-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"/jobs/{job_id}/apply", data={"name": "Ann Lee", "email": email, "consent": "1"},
                    files={"resume": ("r.txt", b"Ann Lee\nPython developer\x00\n2018 - Present")})
    assert r.status_code == 200
    with SessionLocal() as db:
        app = db.query(Application).join(Candidate).filter(Candidate.email == email).one()
        return app.processing_state


@pytest.fixture
def client():
    from app.main import app
    from app.orchestration import checkpoints
    checkpoints._saver = None             # the real PostgreSQL saver, not an in-memory one left by another test
    yield TestClient(app)
    checkpoints._saver = None


def test_pages_and_resumes_work_straight_after_a_restart(client):
    assert apply_and_read_state(client) == "done"         # connections are now open and pooled
    assert docker("restart", CONTAINER) == 0
    wait_until_ready()
    assert client.get("/").status_code == 200              # at the first try
    assert apply_and_read_state(client) == "done"


def test_an_outage_shows_the_plain_page_and_it_recovers(client):
    assert client.get("/").status_code == 200
    assert docker("stop", CONTAINER) == 0
    try:
        r = client.get("/")
        assert r.status_code == 503 and "cannot reach its database" in r.text
    finally:
        assert docker("start", CONTAINER) == 0
        wait_until_ready()
    assert client.get("/").status_code == 200


def test_postgresql_errors_quote_no_stored_value(client):
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError
    from app.db import engine
    secret = "Zelda Testperson"
    statements = [
        "CREATE TEMP TABLE v (name text UNIQUE, needed text NOT NULL, n int)",
        "INSERT INTO v VALUES (:v, 'x', 1)",
    ]
    failing = ["INSERT INTO v VALUES (:v, 'x', 2)",                # unique: DETAIL holds the value
               "INSERT INTO v (name) VALUES (:v || 'other')",       # not null: DETAIL holds the whole row
               "SELECT CAST(:v AS integer)"]                        # the main sentence itself quotes it
    for statement in failing:
        with engine.connect() as c:
            for setup in statements:
                c.execute(text(setup), {"v": secret})
            with pytest.raises(DBAPIError) as failed:
                c.execute(text(statement), {"v": secret})
            c.rollback()
        shown = f"{failed.value} {failed.value.orig}"
        assert "Zelda" not in shown, statement


def test_an_id_too_large_for_postgresql_is_not_found(client):
    assert client.get("/jobs/99999999999").status_code == 404
