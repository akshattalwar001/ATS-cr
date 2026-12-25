"""Login sessions can't be forged or outlive the login, and the demo reset can't wipe a real installation."""
import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import main, session_key
from app.db import SessionLocal
from app.models import AuditLog, Recruiter

ROOT = Path(__file__).resolve().parents[1]
EMAIL = "harden@x.com"
STRONG = "q8Zt3vLr0XwN5bYc7HsKf2JmPd9RgUeA"


@pytest.fixture
def client():
    with SessionLocal() as db:
        r = db.scalar(select(Recruiter).where(Recruiter.email == EMAIL))
        if not r:
            db.add(Recruiter(email=EMAIL, password_hash=main.hash_pw("pw")))
            db.commit()
    c = TestClient(main.app, follow_redirects=False)
    assert c.post("/recruiter/login", data={"email": EMAIL, "password": "pw"}).status_code == 303
    assert c.get("/recruiter").status_code == 200
    return c


def _signed_out(c):
    r = c.get("/recruiter")
    return r.status_code == 303 and r.headers["location"] == "/recruiter/login"


def test_a_password_reset_ends_open_sessions(client):
    with SessionLocal() as db:
        r = db.scalar(select(Recruiter).where(Recruiter.email == EMAIL))
        r.session_version = (r.session_version or 0) + 1
        db.commit()
    assert _signed_out(client)


def test_a_deleted_recruiter_loses_access(client):
    with SessionLocal() as db:
        db.delete(db.scalar(select(Recruiter).where(Recruiter.email == EMAIL)))
        db.commit()
    assert _signed_out(client)


@pytest.fixture
def key_file(tmp_path, monkeypatch):
    f = tmp_path / ".session_key"
    monkeypatch.setattr(session_key, "KEY_FILE", f)
    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("PUBLIC_BASE_URL", raising=False)
    return f


@pytest.mark.parametrize("key", ["", "dev-only-change-me", "short", "a" * 40, "change-me-to-a-random-string-please-now"])
def test_a_deployed_app_refuses_a_missing_or_weak_key(key_file, monkeypatch, key):
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://ats.example.com")
    monkeypatch.setenv("SECRET_KEY", key)
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        session_key.session_key()
    monkeypatch.setenv("SECRET_KEY", STRONG)
    assert session_key.session_key() == STRONG


def test_a_developer_machine_gets_one_random_key(key_file, monkeypatch):
    monkeypatch.setenv("PUBLIC_BASE_URL", "http://localhost:8001")
    first = session_key.session_key()
    assert session_key.is_strong(first) and session_key.session_key() == first
    key_file.unlink()
    assert session_key.session_key() != first


def test_demo_reset_does_not_exist_outside_demo_mode(client, monkeypatch):
    ran = []
    monkeypatch.setattr(main, "_run_seed", lambda: ran.append(1))
    monkeypatch.delenv("ATS_DEMO_MODE", raising=False)
    assert client.post("/recruiter/seed-demo", data={"confirm": "RESET"}).status_code == 404
    assert "seed-demo" not in client.get("/recruiter").text and ran == []

    monkeypatch.setenv("ATS_DEMO_MODE", "1")
    assert "seed-demo" in client.get("/recruiter").text
    assert client.post("/recruiter/seed-demo", data={"confirm": "no"}).status_code == 400 and ran == []
    assert client.post("/recruiter/seed-demo", data={"confirm": "RESET"}).status_code == 303 and ran == [1]
    with SessionLocal() as db:
        assert db.scalar(select(AuditLog).where(AuditLog.action == "demo_reset", AuditLog.actor == EMAIL))


SEED_CHECK = """
import seed
from sqlalchemy import select
from app.db import SessionLocal
from app.main import check_pw, hash_pw
from app.models import Application, AuditLog, Job, Recruiter
seed.process_application = lambda aid: None
with SessionLocal() as db:
    db.add(Job(title="Old job"))
    db.add(Recruiter(email="real@x.com", password_hash=hash_pw("pw")))
    db.add(AuditLog(actor="real@x.com", action="kept", application_id=900))
    db.commit()
seed.main()
with SessionLocal() as db:
    assert [r.email for r in db.scalars(select(Recruiter))] == ["real@x.com"]
    assert db.scalar(select(AuditLog).where(AuditLog.action == "kept"))
    assert not db.scalar(select(Job).where(Job.title == "Old job"))
    ids = sorted(db.scalars(select(Application.id)))
    assert ids[0] == 901 and ids[-1] == 900 + len(ids)      # never an id an audit entry already uses
    db.delete(db.scalar(select(Recruiter)))
    db.commit()
seed.main()
from app import schema
assert schema.state() == "current"      # reloading keeps the database up to date
with SessionLocal() as db:
    r = db.scalar(select(Recruiter))
    assert r and not check_pw("recruiter123", r.password_hash)
"""


def test_seeding_keeps_logins_and_audit_and_makes_no_known_password(tmp_path):
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{(tmp_path / 's.db').as_posix()}", "UPLOAD_DIR": str(tmp_path / "up")}
    subprocess.run([sys.executable, "-m", "app.db_update"], cwd=ROOT, env=env, check=True, timeout=120)
    r = subprocess.run([sys.executable, "-c", SEED_CHECK], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-2000:]
    assert "shown once" in r.stdout
