import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/t.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/up"

import uuid  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app import shortlisting  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Application, AuditLog, Job  # noqa: E402
from app.pipeline import process_application  # noqa: E402
from app.screening.base import Finding  # noqa: E402

from screening_fixtures import filler  # noqa: E402
from test_screening_flow import EMAIL, PW, get, make_app, setup_module as _flow_setup  # noqa: E402

STRONG_ROLES = ["Software Engineer, Acme  Jan 2018 - Present"]
DROP = ["Director of Engineering, Acme  Jan 2015 - Dec 2018", "Software Engineer, Beta  Jan 2019 - Present"]
REJECT = DROP + ["Kubernetes (30 years)"]   # serious: longer than the tool has existed (specs/016)
JOB_A, JOB_B, JOB_OFF = "Shortlist Job A", "Shortlist Job B", "Shortlist Job Off"
pytestmark = pytest.mark.usefixtures("open_lock")


def setup_module():
    _flow_setup()
    with SessionLocal() as db:
        for title, auto in ((JOB_A, True), (JOB_B, True), (JOB_OFF, False)):
            if not db.scalar(select(Job).where(Job.title == title)):
                db.add(Job(title=title, description="Build services.", required_skills=["python"],
                           min_years=1, auto_shortlist=auto, auto_reject=True, shortlist_threshold=70, reject_threshold=35))
        db.commit()


def jid(title):
    with SessionLocal() as db:
        return db.scalar(select(Job.id).where(Job.title == title))


def strong(tag, roles=None, extra=None):
    lines = ["Summary", filler(tag), "", "Experience", *(roles or STRONG_ROLES), "", "Skills", "python", *(extra or [])]
    return "\n".join(lines)


def audits(aid):
    with SessionLocal() as db:
        return [r.action for r in db.scalars(select(AuditLog).where(AuditLog.application_id == aid)).all()]


@pytest.fixture
def recruiter():
    c = TestClient(app)
    assert c.post("/recruiter/login", data={"email": EMAIL, "password": PW}, follow_redirects=False).status_code == 303
    return c


@pytest.fixture
def outbox(tmp_path, monkeypatch):
    monkeypatch.delenv("INVITE_SEND", raising=False)
    monkeypatch.setenv("OUTBOX_DIR", str(tmp_path / "outbox"))
    return tmp_path / "outbox"


# ---------- the rule ----------
def _fake(**kw):
    base = dict(auto_status="shortlist", decided_by_human=False, shortlist_locked=False, status="new")
    base.update(kw)
    return Application(**base)


def _job(**kw):
    return Job(title="x", shortlist_threshold=70, auto_shortlist=kw.get("auto", True))


def test_rule_passes_only_when_every_condition_holds():
    assert shortlisting.qualifies(_fake(), _job(), 0, 100, 30) == (True, "")


@pytest.mark.parametrize("fake,job,findings,words,fragment", [
    (dict(auto_status="review"), {}, 0, 100, "below the shortlist threshold"),
    (dict(auto_status="reject"), {}, 0, 100, "below the shortlist threshold"),
    ({}, {}, 0, 10, "too little"),
    ({}, {}, 1, 100, "findings"),
    ({}, dict(auto=False), 0, 100, "off"),
    (dict(decided_by_human=True), {}, 0, 100, "a person"),
    (dict(shortlist_locked=True), {}, 0, 100, "overturned"),
    (dict(status="rejected"), {}, 0, 100, "status is rejected"),
    (dict(status="hold"), {}, 0, 100, "status is hold"),
])
def test_rule_each_failing_condition(fake, job, findings, words, fragment):
    ok, reason = shortlisting.qualifies(_fake(**fake), _job(**job), findings, words, 30)
    assert not ok and fragment in reason


# ---------- the pipeline ----------
def test_a_clean_strong_application_is_shortlisted_by_the_system(outbox):
    aid = make_app(strong("sl1"), job_id=jid(JOB_A))
    a = get(aid)
    assert a.score >= 70 and a.auto_status == "shortlist"
    assert (a.status, a.decision_source, a.shortlist_state) == ("shortlisted", "shortlist", "auto")
    assert a.decided_by_human is False and a.auto_shortlisted_at is not None
    with SessionLocal() as db:
        detail = db.scalar(select(AuditLog.detail).where(AuditLog.application_id == aid, AuditLog.action == "auto_shortlisted"))
    assert f"score={a.score}" in detail and "threshold=70" in detail
    assert not outbox.exists() or not list(outbox.iterdir())  # nothing emailed or saved for the candidate (SC-006)


def test_job_with_the_setting_off_never_shortlists():
    aid = make_app(strong("sl2"), job_id=jid(JOB_OFF))
    a = get(aid)
    assert a.auto_status == "shortlist" and a.status == "new" and a.shortlist_state == ""


def test_an_integrity_finding_stops_shortlisting_and_rejection_wins():
    aid = make_app(strong("sl3", REJECT), job_id=jid(JOB_A))
    a = get(aid)
    assert (a.status, a.decision_source, a.shortlist_state) == ("rejected", "screening", "")


def test_a_non_factual_note_also_stops_shortlisting(monkeypatch):
    from app.screening import plausibility

    def stub(masked, title):
        return [Finding(kind="plausibility", factual=False, summary="note", evidence={"quote": "q", "reason": "r"})]
    monkeypatch.setattr(plausibility, "plausibility_notes", stub)
    a = get(make_app(strong("sl4"), job_id=jid(JOB_A)))
    assert a.auto_status == "shortlist" and a.status == "new" and a.shortlist_state == ""


def test_a_missed_knockout_stops_shortlisting():
    with SessionLocal() as db:
        job = Job(title=f"Knockout {uuid.uuid4().hex[:6]}", required_skills=["python"], knockouts=["security clearance"],
                  min_years=1, auto_shortlist=True)
        db.add(job)
        db.commit()
        job_id = job.id
    a = get(make_app(strong("sl5"), job_id=job_id))
    assert a.auto_status == "review" and a.status == "new"


def test_a_recruiter_decision_survives_a_rescore():
    aid = make_app(strong("sl6"), job_id=jid(JOB_A), status="hold", decided_by_human=True, decision_source="recruiter")
    assert get(aid).status == "hold"
    process_application(aid)
    assert get(aid).status == "hold"


def test_raised_threshold_withdraws_an_unconfirmed_shortlist_and_a_lower_one_restores_it():
    with SessionLocal() as db:
        job = Job(title=f"Threshold {uuid.uuid4().hex[:6]}", required_skills=["python"], min_years=1, auto_shortlist=True,
                  shortlist_threshold=70)
        db.add(job)
        db.commit()
        job_id = job.id
    aid = make_app(strong("sl7"), job_id=job_id)
    assert get(aid).status == "shortlisted"
    with SessionLocal() as db:
        db.get(Job, job_id).shortlist_threshold = 101
        db.commit()
    process_application(aid)
    a = get(aid)
    assert (a.status, a.shortlist_state, a.decision_source) == ("new", "withdrawn", "")
    assert "shortlist_withdrawn" in audits(aid)
    with SessionLocal() as db:
        db.get(Job, job_id).shortlist_threshold = 70
        db.commit()
    process_application(aid)
    assert (get(aid).status, get(aid).shortlist_state) == ("shortlisted", "auto")  # a withdrawn one may qualify again


def test_a_confirmed_shortlist_is_never_withdrawn(recruiter):
    with SessionLocal() as db:
        job = Job(title=f"Confirmed {uuid.uuid4().hex[:6]}", required_skills=["python"], min_years=1, auto_shortlist=True)
        db.add(job)
        db.commit()
        job_id = job.id
    aid = make_app(strong("sl8"), job_id=job_id)
    assert recruiter.post(f"/recruiter/applications/{aid}/shortlist/confirm", follow_redirects=False).status_code == 303
    with SessionLocal() as db:
        db.get(Job, job_id).shortlist_threshold = 101
        db.commit()
    process_application(aid)
    assert get(aid).status == "shortlisted" and get(aid).shortlist_state == "confirmed"


def test_an_earlier_shortlist_that_gains_a_duplicate_finding_is_rejected_and_withdrawn():
    base = filler("sl-dup", 160)
    first = make_app(strong("sl9", extra=[base]), email="dupfirst@example.com", name="Dup First", job_id=jid(JOB_A))
    assert get(first).status == "shortlisted"
    make_app(strong("sl9", extra=[base]), email="dupsecond@example.com", name="Dup Second", job_id=jid(JOB_A))
    a = get(first)
    assert (a.status, a.decision_source, a.shortlist_state) == ("rejected", "screening", "withdrawn")
    assert "shortlist_withdrawn" in audits(first)


def test_a_shortlist_failure_never_blocks_scoring(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("broken")
    monkeypatch.setattr(shortlisting, "apply", boom)
    aid = make_app(strong("sl10"), job_id=jid(JOB_A))
    a = get(aid)
    assert a.score is not None and a.status == "new" and "shortlist_error" in audits(aid)


def test_earlier_applications_are_shortlisted_by_a_rescore_not_at_startup():
    aid = make_app(strong("sl11"), job_id=jid(JOB_OFF))
    assert get(aid).status == "new"
    with SessionLocal() as db:
        db.get(Job, jid(JOB_OFF)).auto_shortlist = True
        db.commit()
    assert get(aid).status == "new"  # nothing changes until it is re-scored
    process_application(aid)
    assert get(aid).status == "shortlisted"
    with SessionLocal() as db:
        db.get(Job, jid(JOB_OFF)).auto_shortlist = False
        db.commit()


# ---------- confirm, overturn, banner ----------
def test_confirm_makes_it_a_human_decision(recruiter):
    aid = make_app(strong("rv1"), job_id=jid(JOB_A))
    page = recruiter.get(f"/recruiter/applications/{aid}").text
    assert "Shortlisted automatically" in page and "Confirm shortlist" in page and "threshold of 70" in page
    assert recruiter.post(f"/recruiter/applications/{aid}/shortlist/confirm", follow_redirects=False).status_code == 303
    a = get(aid)
    assert (a.shortlist_state, a.decided_by_human, a.decision_source, a.shortlist_reviewed_by) == ("confirmed", True, "recruiter", EMAIL)
    assert "shortlist_confirmed" in audits(aid)
    process_application(aid)
    assert get(aid).status == "shortlisted"
    assert "confirmed it" in recruiter.get(f"/recruiter/applications/{aid}").text
    assert recruiter.post(f"/recruiter/applications/{aid}/shortlist/confirm", follow_redirects=False).status_code == 409


def test_overturn_sets_the_status_locks_and_the_system_never_reshortlists(recruiter, outbox):
    aid = make_app(strong("rv2"), job_id=jid(JOB_A))
    assert recruiter.post(f"/recruiter/applications/{aid}/shortlist/overturn", data={"status": "shortlisted"}, follow_redirects=False).status_code == 400
    r = recruiter.post(f"/recruiter/applications/{aid}/shortlist/overturn", data={"status": "hold", "note": "Needs a call"}, follow_redirects=False)
    assert r.status_code == 303
    a = get(aid)
    assert (a.status, a.shortlist_state, a.shortlist_locked, a.decided_by_human, a.notes) == ("hold", "overturned", True, True, "Needs a call")
    assert "shortlist_overturned" in audits(aid)
    process_application(aid)
    assert get(aid).status == "hold"
    assert "overturned an automatic shortlist" in recruiter.get(f"/recruiter/applications/{aid}").text
    assert not outbox.exists() or not list(outbox.iterdir())


def test_confirm_and_overturn_need_an_automatic_shortlist(recruiter):
    aid = make_app(strong("rv3"), job_id=jid(JOB_OFF))  # not shortlisted
    assert recruiter.post(f"/recruiter/applications/{aid}/shortlist/confirm", follow_redirects=False).status_code == 409
    assert recruiter.post(f"/recruiter/applications/{aid}/shortlist/overturn", data={"status": "new"}, follow_redirects=False).status_code == 409
    assert recruiter.post("/recruiter/applications/99999/shortlist/confirm", follow_redirects=False).status_code == 404
    assert "Shortlisted automatically" not in recruiter.get(f"/recruiter/applications/{aid}").text


def test_the_main_decide_form_confirms_or_overturns(recruiter):
    a1 = make_app(strong("rv4"), job_id=jid(JOB_A))
    recruiter.post(f"/recruiter/applications/{a1}/decide", data={"status": "shortlisted"}, follow_redirects=False)
    assert (get(a1).shortlist_state, get(a1).status) == ("confirmed", "shortlisted")
    a2 = make_app(strong("rv4b"), job_id=jid(JOB_A))
    recruiter.post(f"/recruiter/applications/{a2}/decide", data={"status": "rejected"}, follow_redirects=False)
    x = get(a2)
    assert (x.shortlist_state, x.status, x.shortlist_locked) == ("overturned", "rejected", True)


def test_candidates_never_see_shortlist_state():
    make_app(strong("rv5"), job_id=jid(JOB_A))
    anon = TestClient(app)
    for url in ("/", f"/jobs/{jid(JOB_A)}"):
        t = anon.get(url).text.lower()
        assert "shortlisted automatically" not in t and "confirm shortlist" not in t
    assert anon.get("/recruiter/shortlisted", follow_redirects=False).status_code == 303


# ---------- the tab ----------
def test_tab_lists_only_shortlisted_with_source_labels_and_filters(recruiter):
    sys_a = make_app(strong("tb1"), job_id=jid(JOB_A), name="Sys Person")
    sys_b = make_app(strong("tb2"), job_id=jid(JOB_B), name="Other Job Person")
    person = make_app(strong("tb3"), job_id=jid(JOB_OFF), name="Hand Person", status="shortlisted", decided_by_human=True,
                      decision_source="recruiter")
    held = make_app(strong("tb4"), job_id=jid(JOB_OFF), name="Held Person", status="hold", decided_by_human=True)
    recruiter.post(f"/recruiter/applications/{sys_b}/shortlist/confirm", follow_redirects=False)
    page = recruiter.get("/recruiter/shortlisted").text
    assert "Sys Person" in page and "Other Job Person" in page and "Hand Person" in page and "Held Person" not in page
    assert "System, not confirmed" in page and "Person, confirmed" in page
    only_b = recruiter.get(f"/recruiter/shortlisted?job={jid(JOB_B)}").text
    assert "Other Job Person" in only_b and "Sys Person" not in only_b
    system = recruiter.get("/recruiter/shortlisted?source=system").text
    assert "Sys Person" in system and "Other Job Person" not in system and "Hand Person" not in system
    recruiter.post(f"/recruiter/applications/{sys_a}/shortlist/overturn", data={"status": "hold"}, follow_redirects=False)
    assert "Sys Person" not in recruiter.get("/recruiter/shortlisted").text
    assert "shortlisted_viewed" in [r.action for r in _all_audit()]


def _all_audit():
    with SessionLocal() as db:
        return db.scalars(select(AuditLog)).all()


def test_tab_empty_message_and_dashboard_count(recruiter):
    empty = recruiter.get("/recruiter/shortlisted?job=999999").text
    assert "No shortlisted candidates" in empty
    dash = recruiter.get("/recruiter").text
    assert "/recruiter/shortlisted" in dash and "Shortlisted" in dash
    nav = recruiter.get("/recruiter/shortlisted").text
    assert 'href="/recruiter/shortlisted"' in nav


def test_job_form_saves_the_automatic_shortlisting_setting(recruiter):
    base = dict(title=f"Form Job {uuid.uuid4().hex[:5]}", description="d", required_skills="python", min_years="1",
                shortlist_threshold="70", reject_threshold="35", is_open="on", interview_difficulty="medium")
    r = recruiter.post("/recruiter/jobs/save", data={**base, "auto_shortlist": "on"}, follow_redirects=False)
    jid_on = int(r.headers["location"].rsplit("/", 1)[1])
    r2 = recruiter.post("/recruiter/jobs/save", data={**base, "title": base["title"] + "b"}, follow_redirects=False)
    jid_off = int(r2.headers["location"].rsplit("/", 1)[1])
    with SessionLocal() as db:
        assert db.get(Job, jid_on).auto_shortlist is True and db.get(Job, jid_off).auto_shortlist is False
    assert "Shortlist automatically" in recruiter.get("/recruiter/jobs/new").text
