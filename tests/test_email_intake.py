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
    jid = _seed_job("Kestrel Falconer")      # no other test file uses this title
    db = SessionLocal()
    res = email_intake.ingest_message(
        db, _msg("m1", "Application for Kestrel Falconer", from_email="scores@example.com"),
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


# ---------- specs/009: fetch by job, count limit, reading deeper ----------
from sqlalchemy import select  # noqa: E402
from app import graph_client  # noqa: E402


def _mailbox(monkeypatch, messages, with_resume=True):
    """Stub the mailbox; return the ids downloaded and marked read."""
    seen = {"downloaded": [], "read": [], "pages": 0}

    def pages(n):
        for i in range(0, min(len(messages), n), 50):
            seen["pages"] += 1
            yield messages[i:min(i + 50, n)]

    def download(mid):
        seen["downloaded"].append(mid)
        return [{"name": "r.txt", "bytes": RESUME}] if with_resume else []
    monkeypatch.setattr(graph_client, "iter_unread_pages", pages)
    monkeypatch.setattr(graph_client, "download_attachments", download)
    monkeypatch.setattr(graph_client, "mark_read", lambda mid: seen["read"].append(mid))
    return seen


def _batch(prefix, subject, n):
    return [_msg(f"{prefix}-{i}", subject, from_email=f"{prefix}{i}@example.com") for i in range(n)]


def test_filtered_fetch_only_takes_the_chosen_job(monkeypatch):
    zj = _seed_job("Zephyr Botanist")
    qj = _seed_job("Quasar Cartographer")
    msgs = _batch("zb", "Zephyr Botanist application", 2) + _batch("qc", "Quasar Cartographer", 2)
    seen = _mailbox(monkeypatch, msgs)
    res = email_intake.poll_mailbox(job_id=zj, limit=10, scan=500)
    by = {r["message_id"]: r for r in res}
    assert [by[f"zb-{i}"]["status"] for i in range(2)] == ["ingested", "ingested"]
    assert [by[f"qc-{i}"]["status"] for i in range(2)] == ["other_job", "other_job"]
    # Other-job emails: never downloaded, never marked read, no application.
    assert not any(m.startswith("qc-") for m in seen["downloaded"] + seen["read"])
    db = SessionLocal()
    assert not db.scalars(select(Application).where(Application.job_id == qj)).all()
    a = db.get(Application, by["zb-0"]["application_id"])
    assert a.score is not None  # scoring ran as before (FR-014)
    assert (a.job_match, a.match_subject) == ("exact", "Zephyr Botanist application")
    db.close()


def test_limit_counts_new_applications_and_leaves_the_rest_unread(monkeypatch):
    jid = _seed_job("Nebula Glassblower")
    msgs = _batch("ng", "Nebula Glassblower", 8)
    seen = _mailbox(monkeypatch, msgs)
    res = email_intake.poll_mailbox(job_id=jid, limit=3, scan=500)
    statuses = [r["status"] for r in res]
    assert statuses.count("ingested") == 3 and statuses.count("left_at_limit") == 5
    assert seen["downloaded"] == ["ng-0", "ng-1", "ng-2"] and seen["read"] == ["ng-0", "ng-1", "ng-2"]


def test_duplicates_and_missing_resumes_do_not_use_up_the_limit(monkeypatch):
    jid = _seed_job("Comet Luthier")
    dup = _msg("cl-dup", "Comet Luthier", from_email="cl0@example.com")
    msgs = _batch("cl", "Comet Luthier", 1) + [dup] + _batch("cl2", "Comet Luthier", 2)
    _mailbox(monkeypatch, msgs)
    res = email_intake.poll_mailbox(job_id=jid, limit=3, scan=500)
    statuses = [r["status"] for r in res]
    assert statuses == ["ingested", "duplicate", "ingested", "ingested"]


def test_reads_further_pages_until_the_limit_is_met(monkeypatch):
    jid = _seed_job("Aurora Falconer")
    msgs = _batch("other", "Unrelated xyzzy note", 60) + _batch("af", "Aurora Falconer", 5)
    seen = _mailbox(monkeypatch, msgs)
    summary = {}
    res = email_intake.poll_mailbox(job_id=jid, limit=5, scan=500, summary=summary)
    assert [r["status"] for r in res].count("ingested") == 5
    assert seen["pages"] == 2 and summary == {"scanned": 65, "ceiling_hit": False}


def test_stops_at_the_scan_ceiling(monkeypatch):
    jid = _seed_job("Halcyon Wheelwright")
    msgs = _batch("hw-x", "Unrelated xyzzy note", 120) + _batch("hw", "Halcyon Wheelwright", 3)
    _mailbox(monkeypatch, msgs)
    summary = {}
    res = email_intake.poll_mailbox(job_id=jid, limit=5, scan=100, summary=summary)
    assert not [r for r in res if r["status"] == "ingested"]
    assert summary == {"scanned": 100, "ceiling_hit": True}


def test_no_match_without_resume_stays_unread(monkeypatch):
    _seed_job("Sirocco Cooper")
    seen = _mailbox(monkeypatch, [_msg("nm-1", "Hello there xyzzy", from_email="nm@example.com", has=False)])
    res = email_intake.poll_mailbox()
    assert [r["status"] for r in res] == ["no_job_match"] and seen["read"] == []


def test_close_subject_is_matched_and_recorded(monkeypatch):
    jid = _seed_job("Ionosphere Cartographer")
    _mailbox(monkeypatch, [_msg("io-1", "Ionosphere Cartographr", from_email="io@example.com")])
    res = email_intake.poll_mailbox(job_id=jid, limit=1, scan=500)
    assert res[0]["status"] == "ingested" and res[0]["match"] == "close"
    db = SessionLocal()
    assert db.get(Application, res[0]["application_id"]).job_match == "close"
    db.close()


def test_all_jobs_without_options_behaves_as_before(monkeypatch):
    a = _seed_job("Tundra Beekeeper")
    b = _seed_job("Monsoon Tanner")
    _mailbox(monkeypatch, _batch("tb", "Tundra Beekeeper", 1) + _batch("mt", "Monsoon Tanner", 1))
    res = email_intake.poll_mailbox()
    assert {(r["status"], r["job_id"]) for r in res} == {("ingested", a), ("ingested", b)}
