"""Null characters and too-long text (change run-properly-on-postgresql). Made-up data only."""
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import bulk_upload, claude_client, email_intake, job_autofill, parser, textlimits
from app.db import SessionLocal
from app.main import UPLOAD_DIR, app, hash_pw
from app.models import Application, Candidate, CompositeSkill, InterviewSession, Job, Recruiter


def resume(email: str = "") -> bytes:
    return f"Ann Lee\n{email}\nSenior Python developer\nExperience 2018 - Present\nSkills: Python, SQL, Docker".encode()


def new_job(prefix: str = "Limits") -> tuple[int, str]:
    title = f"{prefix} {uuid.uuid4().hex[:8]}"
    with SessionLocal() as db:
        job = Job(title=title, required_skills=["python"], min_years=1)
        db.add(job)
        db.commit()
        return job.id, title


def test_the_limits_match_the_columns():
    for limit, column in [(textlimits.NAME, Candidate.name), (textlimits.EMAIL, Candidate.email),
                          (textlimits.PHONE, Candidate.phone), (textlimits.JOB_TITLE, Job.title),
                          (textlimits.JOB_LOCATION, Job.location), (textlimits.COMPANY, InterviewSession.company),
                          (textlimits.ROLE, InterviewSession.role), (textlimits.SKILL_NAME, CompositeSkill.name),
                          (textlimits.SUBJECT, Application.match_subject),
                          (textlimits.MESSAGE_ID, Application.source_message_id)]:
        assert limit == column.type.length, column


def test_resume_text_loses_null_characters(tmp_path):
    path = tmp_path / "r.txt"
    path.write_bytes(b"Py\x00thon developer\x00")
    assert parser.extract_text(str(path)) == "Python developer"


def test_stored_text_loses_null_characters():
    with SessionLocal() as db:
        job = Job(title="No\x00 nulls", description="a\x00b")
        db.add(job)
        db.commit()
        assert (job.title, job.description) == ("No nulls", "ab")


def ingest(job_title: str, mid: str, sender: str, name: str, data: bytes) -> dict:
    with SessionLocal() as db:
        message = {"id": mid, "subject": f"{job_title}\x00", "from_email": sender, "from_name": name,
                   "received": "2026-01-01T00:00:00Z", "has_attachments": True}
        return email_intake.ingest_message(db, message, [{"name": "r.txt", "bytes": data}])


def test_long_email_text_is_shortened_and_the_application_is_saved_once():
    _, title = new_job()
    mid = "m" * 400 + uuid.uuid4().hex
    first = ingest(title, mid, f"long-{uuid.uuid4().hex}@example.com", "N" * 500, resume() + b"\x00")
    assert first["status"] == "ingested" and first["message_id"] == mid
    with SessionLocal() as db:
        app = db.get(Application, first["application_id"])
        assert len(app.candidate.name) == 200 and len(app.source_message_id) == 255
        assert app.score is not None and "\x00" not in app.resume_text + app.match_subject
    assert ingest(title, mid, "x@example.com", "A", resume())["status"] == "already_seen"


def test_a_too_long_sender_address_counts_as_none():
    _, title = new_job()
    result = ingest(title, uuid.uuid4().hex, "a" * 300 + "@example.com", "Ann Lee", resume())
    with SessionLocal() as db:
        assert db.get(Application, result["application_id"]).candidate.email == ""


def test_an_upload_with_only_a_too_long_address_has_no_email(tmp_path):
    job_id, _ = new_job()
    path = tmp_path / "r.txt"
    path.write_bytes(resume("a" * 300 + "@example.com"))
    with SessionLocal() as db:
        result = bulk_upload.ingest_file(db, db.get(Job, job_id), str(path), "r.txt", "r@x.com")
    assert result == {"status": "no_email"}


def test_an_upload_skips_a_too_long_address_for_a_usable_one(tmp_path):
    job_id, _ = new_job()
    usable = f"ok-{uuid.uuid4().hex[:8]}@example.com"
    path = tmp_path / "r.txt"
    path.write_bytes(resume("a" * 300 + "@example.com " + usable))
    with SessionLocal() as db:
        assert bulk_upload.ingest_file(db, db.get(Job, job_id), str(path), "r.txt", "r@x.com")["status"] == "new"
        assert db.scalar(select(Candidate).where(Candidate.email == usable))


# ---------------------------------------------------------------- forms
@pytest.fixture(scope="module")
def recruiter():
    email = f"limits-{uuid.uuid4().hex[:8]}@example.com"
    with SessionLocal() as db:
        db.add(Recruiter(email=email, password_hash=hash_pw("limits-pass")))
        db.commit()
    client = TestClient(app)
    assert client.post("/recruiter/login", data={"email": email, "password": "limits-pass"},
                       follow_redirects=False).status_code == 303
    return client


def count(model) -> int:
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(model))


def apply(job_id: int, **fields):
    data = {"name": "Ann Lee", "email": f"form-{uuid.uuid4().hex[:8]}@example.com", "consent": "1", **fields}
    return TestClient(app).post(f"/jobs/{job_id}/apply", data=data, files={"resume": ("r.txt", resume())},
                                follow_redirects=False)


@pytest.mark.parametrize("field, limit", [("name", 200), ("email", 255), ("phone", 50)])
def test_the_careers_form_refuses_a_long_field_and_keeps_the_rest(field, limit):
    job_id, _ = new_job("Careers")
    value = "a" * (limit + 1 - len("@example.com")) + "@example.com" if field == "email" else "a" * (limit + 1)
    before = (count(Candidate), count(Application), set(UPLOAD_DIR.iterdir()))
    r = apply(job_id, **{"phone": "555 0100", field: value})
    assert r.status_code == 400 and f"The limit is {limit}." in r.text and value in r.text
    assert field == "phone" or "555 0100" in r.text
    assert (count(Candidate), count(Application), set(UPLOAD_DIR.iterdir())) == before


def test_the_careers_form_accepts_a_field_at_its_limit():
    job_id, _ = new_job("Careers")
    assert apply(job_id, name="a" * 200, phone="1" * 50).status_code == 303


def job_data(**fields) -> dict:
    return {"title": f"Form {uuid.uuid4().hex[:8]}", "location": "Remote", "required_skills": "python", **fields}


@pytest.mark.parametrize("fields, limit", [
    ({"title": "T" * 201}, 200), ({"location": "L" * 201}, 200), ({"required_skills": "python, " + "s" * 121}, 120),
    ({"nice_skills": "s" * 121}, 120), ({"knockouts": "s" * 121}, 120),
    ({"sk_key": "python", "sk_name": "n" * 121, "sk_components": "", "sk_orig_name": "Python",
      "sk_orig_components": "", "sk_proposed": "0", "sk_alts": ""}, 120)])
def test_the_job_form_refuses_a_long_field_and_saves_nothing(recruiter, fields, limit):
    before = count(Job)
    data = job_data(description="kept description text", **fields)
    r = recruiter.post("/recruiter/jobs/save", data=data, follow_redirects=False)
    assert r.status_code == 400 and f"The limit is {limit}." in r.text and "kept description text" in r.text
    assert count(Job) == before


def test_the_job_form_accepts_a_field_at_its_limit(recruiter):
    r = recruiter.post("/recruiter/jobs/save", data=job_data(title="T" * 200, location="L" * 200), follow_redirects=False)
    assert r.status_code == 303


@pytest.mark.parametrize("field", ["company", "role"])
def test_the_interview_form_refuses_a_long_field(recruiter, field):
    job_id, _ = new_job("Interview")
    before = count(InterviewSession)
    data = {"job_id": job_id, "company": "Acme", "role": "Tester", field: "x" * 201}
    r = recruiter.post("/recruiter/interviews", data=data, follow_redirects=False)
    assert r.status_code == 400 and "The limit is 200." in r.text and "x" * 201 in r.text
    assert count(InterviewSession) == before


@pytest.mark.parametrize("field", ["name", "alt_names", "components"])
def test_the_skill_form_refuses_a_long_field(recruiter, field):
    key = f"skill-{uuid.uuid4().hex[:8]}"
    with SessionLocal() as db:
        db.add(CompositeSkill(key=key, name="Original name"))
        db.commit()
    data = {"key": key, "name": "Typed name", "alt_names": "", "components": "", field: "z" * 121}
    r = recruiter.post("/recruiter/skills/save", data=data, follow_redirects=False)
    assert r.status_code == 400 and "The limit is 120." in r.text and "z" * 121 in r.text
    with SessionLocal() as db:
        row = db.scalar(select(CompositeSkill).where(CompositeSkill.key == key))
        assert (row.name, row.alt_names, row.components) == ("Original name", [], [])


@pytest.mark.parametrize("path", ["/recruiter/jobs/save", "/recruiter/interviews", "/recruiter/skills/save"])
def test_recruiter_forms_need_a_login(path):
    data = {"title": "T" * 201, "company": "x" * 201, "key": "k", "name": "z" * 121}
    r = TestClient(app).post(path, data=data, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/recruiter/login"


# ---------------------------------------------------------------- typed null characters
def test_a_search_with_a_null_character_finds_the_same(recruiter):
    job_id, _ = new_job("Search")
    name = f"Findme{uuid.uuid4().hex[:8]}"
    assert apply(job_id, name=name).status_code == 303
    clean = recruiter.get(f"/recruiter?q={name}").text
    assert name in clean and "No matches" not in clean
    assert "No matches" not in recruiter.get(f"/recruiter?q={name[:4]}%00{name[4:]}").text


def test_signing_in_with_a_null_character_is_handled(recruiter):
    with SessionLocal() as db:
        email = db.scalar(select(Recruiter.email).where(Recruiter.email.like("limits-%")))
    client = TestClient(app)
    wrong = client.post("/recruiter/login", data={"email": "no\x00body@example.com", "password": "x"})
    assert wrong.status_code == 401
    right = client.post("/recruiter/login", data={"email": email[:3] + "\x00" + email[3:], "password": "limits-pass"},
                        follow_redirects=False)
    assert right.status_code == 303


def test_an_altered_interview_link_is_not_found():
    assert TestClient(app).get("/interview/abc%00def").status_code == 404


def test_the_pasted_advert_survives_a_refused_job_save(recruiter, monkeypatch):
    monkeypatch.setattr(job_autofill, "available", lambda: True)
    data = job_data(title="T" * 201, source_text="PASTEDMARKER advert")
    r = recruiter.post("/recruiter/jobs/save", data=data)
    assert r.status_code == 400 and "PASTEDMARKER advert" in r.text


def test_a_long_skill_panel_name_is_marked_beside_its_field(recruiter):
    data = job_data(sk_key="python", sk_name="n" * 121, sk_components="", sk_orig_name="Python",
                    sk_orig_components="", sk_proposed="0", sk_alts="")
    page = recruiter.post("/recruiter/jobs/save", data=data).text
    assert 'name="sk_name" value="' + "n" * 121 + '"><small class="ferr"' in page


def test_the_interview_form_accepts_fields_at_their_limit(recruiter, monkeypatch):
    monkeypatch.setattr(claude_client, "available", lambda: True)
    job_id, _ = new_job("Interview")
    data = {"job_id": job_id, "company": "c" * 200, "role": "r" * 200}
    assert recruiter.post("/recruiter/interviews", data=data, follow_redirects=False).status_code == 303


def test_the_careers_form_drops_typed_null_characters():
    job_id, _ = new_job("Careers")
    email = f"nul-{uuid.uuid4().hex[:8]}@example.com"
    assert apply(job_id, name="Ann\x00 Lee", email=email, phone="555\x00").status_code == 303
    with SessionLocal() as db:
        row = db.scalar(select(Candidate).where(Candidate.email == email))
        assert (row.name, row.phone) == ("Ann Lee", "555")
