"""Recruiter upload of resume folders and files (specs/010). Offline: OCR is stubbed, AI keys are cleared."""
import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_tmp}/t.db")
os.environ.setdefault("UPLOAD_DIR", f"{_tmp}/up")

from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app import bulk_upload, email_intake, ocr, parser, runs  # noqa: E402
from app.db import SessionLocal, engine  # noqa: E402
from app.main import app, hash_pw  # noqa: E402
from app.models import Application, AuditLog, Base, Candidate, Job, ProcessingRun, Recruiter  # noqa: E402
from app.screening import document  # noqa: E402

Base.metadata.create_all(engine)
client = TestClient(app)

_before: dict = {}


def setup_module():
    with SessionLocal() as db:
        _before["cand"] = db.scalar(select(Candidate.id).order_by(Candidate.id.desc())) or 0
        _before["job"] = db.scalar(select(Job.id).order_by(Job.id.desc())) or 0


def teardown_module():
    """Leave the shared test database as found: later modules look rows up by fixed ids."""
    with SessionLocal() as db:
        for c in db.scalars(select(Candidate).where(Candidate.id > _before["cand"])).all():
            db.delete(c)
        for j in db.scalars(select(Job).where(Job.id > _before["job"])).all():
            db.delete(j)
        db.commit()

RESUME = ("Ana Silva\n{email}\nSenior Python developer with SQL and Docker.\n"
          "Experience 2016 - Present building backend services, APIs and data pipelines.\n"
          "Skills: Python, SQL, Docker, FastAPI, PostgreSQL, testing, cloud deployment and monitoring.\n"
          "Education: Bachelor of Science in Computer Science.")


def _resume(email="ana@example.com") -> bytes:
    return RESUME.format(email=email).encode()


@pytest.fixture(autouse=True)
def _stub_ocr(monkeypatch):
    """JPEG text comes from this stub: the 'image' bytes are the text itself."""
    def fake(path):
        data = Path(path).read_bytes()
        if data.startswith(b"BROKEN"):
            raise ocr.OcrError("unreadable")
        return data.decode(errors="ignore")
    monkeypatch.setattr(ocr, "image_text", fake)


@pytest.fixture
def job():
    db = SessionLocal()
    j = Job(title=f"Backend {os.urandom(3).hex()}", required_skills=["python", "sql"], min_years=1, is_open=True)
    db.add(j)
    db.commit()
    jid = j.id
    db.close()
    return jid


@pytest.fixture
def login():
    db = SessionLocal()
    if not db.scalar(select(Recruiter).where(Recruiter.email == "up@x.com")):
        db.add(Recruiter(email="up@x.com", password_hash=hash_pw("pw")))
        db.commit()
    db.close()
    assert client.post("/recruiter/login", data={"email": "up@x.com", "password": "pw"},
                       follow_redirects=False).status_code == 303
    yield
    client.get("/recruiter/logout")


def _staged(name, data):
    items = bulk_upload.sort_files([(name, data)])
    bulk_upload.stage(items)
    return items[0]


def _ingest(jid, name, data, user="up@x.com"):
    it = _staged(name, data)
    db = SessionLocal()
    try:
        return bulk_upload.ingest_file(db, db.get(Job, jid), it["staged"], it["subject"], user), it
    finally:
        db.close()


# ---------- OCR path (T008) ----------

def test_jpeg_text_goes_through_ocr(tmp_path):
    p = tmp_path / "r.jpg"
    p.write_bytes(b"hello from an image")
    assert parser.extract_text(str(p)) == "hello from an image"
    rep = document.inspect(str(p))
    assert rep.visible_text == "hello from an image" and rep.hidden == []


def test_ocr_error_propagates(tmp_path):
    p = tmp_path / "r.jpeg"
    p.write_bytes(b"BROKEN")
    with pytest.raises(ocr.OcrError):
        parser.extract_text(str(p))


# ---------- sorting (T009) ----------

def test_hidden_files():
    for n in [".DS_Store", "fair/.git/x.pdf", "fair/Thumbs.db", "desktop.ini", ""]:
        assert bulk_upload.is_hidden(n), n
    assert not bulk_upload.is_hidden("fair/sub/ana.pdf")


def test_sort_files_outcomes():
    big = b"x" * (bulk_upload.MAX_BYTES + 1)
    items = bulk_upload.sort_files([
        ("fair/a.pdf", b"x"), ("fair/sub/b.DOCX", b"x"), ("c.txt", b"x"), ("d.jpg", b"x"), ("e.jpeg", b"x"),
        ("f.png", b"x"), ("g.xlsx", b"x"), ("h.pdf", big), ("i.txt", b""), ("fair/.DS_Store", b"x")])
    out = {i["subject"]: i["outcome"] for i in items}
    assert out == {"fair/a.pdf": "waiting", "fair/sub/b.DOCX": "waiting", "c.txt": "waiting", "d.jpg": "waiting",
                   "e.jpeg": "waiting", "f.png": "unsupported", "g.xlsx": "unsupported", "h.pdf": "too_large",
                   "i.txt": "error"}
    assert [i for i in items if i["subject"] == "i.txt"][0]["reason"] == "Empty file"


def test_stage_writes_only_waiting_files():
    items = bulk_upload.sort_files([("a.txt", b"hi"), ("b.png", b"x")])
    bulk_upload.stage(items)
    assert Path(items[0]["staged"]).read_bytes() == b"hi"
    assert "staged" not in items[1] and "_bytes" not in items[1]


# ---------- ingest (T010) ----------

def test_new_candidate_from_upload(job):
    res, _ = _ingest(job, "fair/ana.txt", _resume("new1@example.com"))
    assert res["status"] == "new"
    db = SessionLocal()
    a = db.get(Application, res["application_id"])
    assert a.uploaded_by == "up@x.com" and a.job_id == job
    assert a.candidate.consent is True and a.candidate.consent_basis == "recruiter_upload"
    assert a.candidate.name == "Ana Silva"
    assert a.score is not None  # the pipeline ran
    assert Path(a.resume_path).is_file()
    db.close()


def test_reused_candidate_keeps_basis_and_duplicate_is_removed(job):
    db = SessionLocal()
    db.add(Candidate(name="Old", email="old@example.com", consent=True, consent_basis="careers_form"))
    db.commit()
    db.close()
    res, _ = _ingest(job, "old.txt", _resume("Old@Example.com"))
    assert res["status"] == "new"
    res2, it2 = _ingest(job, "copy/old.txt", _resume("old@example.com"))
    assert res2["status"] == "duplicate"
    assert not Path(it2["staged"]).exists()
    db = SessionLocal()
    c = db.scalar(select(Candidate).where(Candidate.email == "old@example.com"))
    assert c.consent_basis == "careers_form"
    assert len([a for a in c.applications if a.job_id == job]) == 1
    db.close()


def test_no_email_stores_nothing(job):
    db = SessionLocal()
    before = db.scalar(select(Candidate.id).order_by(Candidate.id.desc()))
    db.close()
    res, it = _ingest(job, "noemail.txt", b"Just a name\nPython SQL developer")
    assert res["status"] == "no_email"
    assert not Path(it["staged"]).exists()
    db = SessionLocal()
    assert db.scalar(select(Candidate.id).order_by(Candidate.id.desc())) == before
    db.close()


def test_jpeg_resume_via_ocr(job):
    res, _ = _ingest(job, "scan.jpg", _resume("jpeg@example.com"))
    assert res["status"] == "new"


def test_unreadable_jpeg_is_error(job):
    res, it = _ingest(job, "bad.jpg", b"BROKEN image")
    assert res == {"status": "error", "error": bulk_upload.OCR_REASON}
    assert not Path(it["staged"]).exists()


def test_same_outcome_as_mailbox(job):
    """SC-002: the same TXT resume scores the same by upload and by email intake."""
    up, _ = _ingest(job, "same.txt", _resume("same-up@example.com"))
    db = SessionLocal()
    title = db.get(Job, job).title
    mail = email_intake.ingest_message(
        db, {"id": f"m-{job}", "subject": title, "from_email": "same-mail@example.com", "from_name": "Ana Silva"},
        [{"name": "same.txt", "bytes": _resume("same-mail@example.com")}])
    a1, a2 = db.get(Application, up["application_id"]), db.get(Application, mail["application_id"])
    assert (a1.score, a1.auto_status) == (a2.score, a2.auto_status)
    assert a2.candidate.consent_basis == "email_implied"
    db.close()


# ---------- route (T011, T018) ----------

def _post(jid, files, confirm=True, **extra):
    data = {"job": str(jid), **extra}
    if confirm:
        data["confirm"] = "1"
    return client.post("/recruiter/upload-resumes", data=data,
                       files=[("files", (n, b, "application/octet-stream")) for n, b in files],
                       follow_redirects=False)


def _run_from(r) -> ProcessingRun:
    assert r.status_code == 303 and r.headers["location"].startswith("/recruiter/runs/"), r.headers.get("location")
    db = SessionLocal()
    run = db.get(ProcessingRun, int(r.headers["location"].rsplit("/", 1)[1]))
    db.close()
    return run


def test_upload_requires_login(job):
    r = client.post("/recruiter/upload-resumes", data={"job": str(job), "confirm": "1"},
                    files=[("files", ("a.txt", b"x", "text/plain"))], follow_redirects=False)
    assert r.headers["location"] == "/recruiter/login"


def test_folder_upload_end_to_end(job, login):
    files = [("Fair/ana.txt", _resume("fair-ana@example.com")), ("Fair/sub/ben.txt", _resume("fair-ben@example.com")),
             ("Fair/sub/ana-copy.txt", _resume("fair-ana@example.com")), ("Fair/noemail.txt", b"No email here"),
             ("Fair/photo.png", b"png"), ("Fair/cara.jpg", _resume("fair-cara@example.com")),
             ("Fair/.DS_Store", b"x")]
    run = _run_from(_post(job, files))
    assert run.kind == "upload"
    db = SessionLocal()
    run = db.get(ProcessingRun, run.id)  # TestClient runs the background task before returning
    assert run.status == "done"
    assert run.tally == {"new": 3, "duplicate": 1, "no_email": 1, "unsupported": 1}
    assert len(run.items) == 6 and all("staged" not in i for i in run.items)
    assert runs.summary_line(run) == (f"{db.get(Job, job).title}, 6 files: 3 new, 1 duplicate, "
                                      "1 no email address, 1 unsupported file type.")
    apps = db.scalars(select(Application).where(Application.job_id == job)).all()
    assert len(apps) == 3 and all(a.uploaded_by == "up@x.com" and a.score is not None for a in apps)
    db.close()
    page = client.get(f"/recruiter/runs/{run.id}")
    assert "Fair/noemail.txt" in page.text and "No email address" in page.text
    status = client.get(f"/recruiter/runs/{run.id}/status").json()
    assert all("staged" not in i for i in status["items"])
    # SC-005: the same folder again creates nothing new
    again = _run_from(_post(job, files))
    db = SessionLocal()
    assert db.get(ProcessingRun, again.id).tally.get("new", 0) == 0
    assert len(db.scalars(select(Application).where(Application.job_id == job)).all()) == 3
    db.close()


def test_single_file_and_unsupported(job, login):
    run = _run_from(_post(job, [("one.pdf.txt", _resume("single@example.com"))]))
    db = SessionLocal()
    assert db.get(ProcessingRun, run.id).tally == {"new": 1}
    db.close()
    up = email_intake.UPLOAD_DIR
    before = set(up.iterdir()) if up.exists() else set()
    run = _run_from(_post(job, [("only.png", b"png")]))
    db = SessionLocal()
    assert db.get(ProcessingRun, run.id).tally == {"unsupported": 1}
    db.close()
    assert set(up.iterdir()) == before


def _refused(r, code, where="/recruiter"):
    assert r.status_code == 303 and r.headers["location"] == f"{where}?upload_error={code}", r.headers["location"]


def test_refusals_store_and_audit_nothing(job, login):
    db = SessionLocal()
    audits = db.scalar(select(AuditLog.id).order_by(AuditLog.id.desc()))
    runs_before = len(db.scalars(select(ProcessingRun)).all())
    closed = Job(title="Closed one", is_open=False)
    db.add(closed)
    db.commit()
    closed_id = closed.id
    db.close()
    _refused(_post(closed_id, [("a.txt", b"x")]), "job_closed")
    _refused(_post(999999, [("a.txt", b"x")]), "job_closed")
    _refused(_post(job, []), "no_files")
    _refused(_post(job, [(".DS_Store", b"x")]), "no_files")
    _refused(_post(job, [(f"f/{i}.txt", b"x") for i in range(201)]), "too_many")
    _refused(_post(job, [("a.txt", b"x")], confirm=False), "no_confirm")
    _refused(_post(job, [("a.txt", b"x")], confirm=False, back="job"), "no_confirm", f"/recruiter/jobs/{job}")
    page = client.get("/recruiter?upload_error=no_confirm")
    assert "Confirm you have the right to process these resumes." in page.text
    db = SessionLocal()
    assert db.scalar(select(AuditLog.id).order_by(AuditLog.id.desc())) == audits
    assert len(db.scalars(select(ProcessingRun)).all()) == runs_before
    db.close()


def test_200_files_allowed(job, login):
    run = _run_from(_post(job, [(f"f/{i}.png", b"x") for i in range(200)] + [("f/.hidden", b"x")]))
    db = SessionLocal()
    assert db.get(ProcessingRun, run.id).tally == {"unsupported": 200}
    db.close()


def test_panel_on_dashboard_and_job_page(job, login):
    assert "Upload resumes" in client.get("/recruiter").text
    page = client.get(f"/recruiter/jobs/{job}").text
    assert 'name="back" value="job"' in page and f'name="job" value="{job}"' in page


# ---------- audit, candidate page, deletion, no email (T024–T028) ----------

def test_audit_has_no_file_names_or_emails(job, login):
    run = _run_from(_post(job, [("Secret Folder/zed-private.txt", _resume("zed-private@example.com"))]))
    db = SessionLocal()
    rows = db.scalars(select(AuditLog).where(AuditLog.id > 0).order_by(AuditLog.id.desc()).limit(10)).all()
    actions = [r.action for r in rows]
    assert {"run_started", "ingested", "upload_finished"} <= set(actions)
    started = [r for r in rows if r.action == "run_started"][0]
    assert started.detail == f"upload job={job} files=1"
    assert [r for r in rows if r.action == "ingested"][0].detail == f"job={job} source=upload"
    for r in rows:
        assert "zed-private" not in (r.detail or "") and "Secret Folder" not in (r.detail or "")
    a = db.scalar(select(Application).where(Application.job_id == job))
    db.close()
    assert "Uploaded by recruiter: up@x.com" in client.get(f"/recruiter/applications/{a.id}").text
    assert run.kind == "upload"


def test_jpeg_viewable_and_deleted_with_candidate(job, login):
    run = _run_from(_post(job, [("cv.jpg", _resume("viewjpg@example.com"))]))
    db = SessionLocal()
    a = db.scalar(select(Application).where(Application.job_id == job))
    path, cid, aid = Path(a.resume_path), a.candidate_id, a.id
    db.close()
    r = client.get(f"/recruiter/applications/{aid}/resume")
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert "<img" in client.get(f"/recruiter/applications/{aid}?tab=resume&view=original").text
    assert client.post(f"/recruiter/candidates/{cid}/delete", follow_redirects=False).status_code == 303
    assert not path.exists()
    assert run.id


def test_upload_sends_no_email(job, login, monkeypatch):
    from app import mailer
    sent = []
    for name in dir(mailer):
        if name.startswith("send"):
            monkeypatch.setattr(mailer, name, lambda *a, **k: sent.append(a))
    db = SessionLocal()
    j = db.get(Job, job)
    j.shortlist_threshold, j.auto_shortlist = 1, True
    db.commit()
    db.close()
    _run_from(_post(job, [("s.txt", _resume("noemail-sent@example.com"))]))
    assert sent == []


def test_upload_run_does_not_block_mailbox(job, login):
    db = SessionLocal()
    run = runs.start_upload(db, "up@x.com", db.get(Job, job), [])
    assert runs.current_run(db) is None or runs.current_run(db).kind == "mailbox"
    run.status = "done"
    db.commit()
    db.close()


def test_refusal_message_shown_on_closed_job_page(login):
    db = SessionLocal()
    j = Job(title="Closed for upload", is_open=False)
    db.add(j)
    db.commit()
    jid = j.id
    db.close()
    r = _post(jid, [("a.txt", b"x")], back="job")
    _refused(r, "job_closed", f"/recruiter/jobs/{jid}")
    assert "That job is no longer open. Pick another job." in client.get(r.headers["location"]).text
