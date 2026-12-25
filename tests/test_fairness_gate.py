"""The lock on automatic shortlisting (openspec automatic-shortlisting). Offline."""
import json
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import claude_client, fairness_gate, shortlisting, skill_matching
from app.db import SessionLocal
from app.main import app
from app.models import Application, AuditLog, CompositeSkill, Job
from app.pipeline import process_application

from test_screening_flow import EMAIL, PW, get, make_app, setup_module as _flow_setup
from test_shortlisting import strong


def setup_module():
    _flow_setup()


def write_result(path, **change):
    data = {"result": "pass", "date": "2026-12-23", "fingerprint": fairness_gate.fingerprint(), **change}
    path.write_text(json.dumps({k: v for k, v in data.items() if v is not None}))


@pytest.fixture
def result_file(tmp_path, monkeypatch):
    path = tmp_path / "result.json"
    monkeypatch.setattr(fairness_gate, "RESULT_PATH", path)
    return path


@pytest.fixture
def recruiter():
    c = TestClient(app)
    assert c.post("/recruiter/login", data={"email": EMAIL, "password": PW}, follow_redirects=False).status_code == 303
    return c


def new_job(**kw):
    values = dict(title=f"Lock {uuid.uuid4().hex[:8]}", required_skills=["python"], min_years=1, auto_shortlist=True)
    values.update(kw)
    with SessionLocal() as db:
        job = Job(**values)
        db.add(job)
        db.commit()
        return job.id


def detail(action, aid=None):
    with SessionLocal() as db:
        q = select(AuditLog.detail).where(AuditLog.action == action)
        if aid is not None:
            q = q.where(AuditLog.application_id == aid)
        return list(db.scalars(q.order_by(AuditLog.id)))


def count(model):
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(model))


# ---------- reading the result ----------
def test_no_result_is_locked(result_file):
    lock = fairness_gate.check()
    assert (lock.state, lock.locked, lock.reason) == ("missing", True, "Locked until the fairness test passes.")


def test_matching_pass_opens(result_file):
    write_result(result_file)
    assert fairness_gate.check().state == "open" and fairness_gate.check().reason == ""


def test_failed_result_says_when(result_file):
    write_result(result_file, result="fail")
    assert fairness_gate.check().reason == "Locked until the fairness test passes. Last run 23 Dec 2026: not passed."


def test_outdated_pass_says_scoring_changed(result_file):
    write_result(result_file, fingerprint="older")
    lock = fairness_gate.check()
    assert lock.state == "outdated" and "Scoring has changed since the last run on 23 Dec 2026." in lock.reason


@pytest.mark.parametrize("change", [{"result": None}, {"result": "maybe"}, {"date": None}, {"date": "soon"},
                                    {"fingerprint": None}, {"fingerprint": ""}, {"fingerprint": 5}])
def test_a_missing_or_invalid_field_is_locked(result_file, change):
    write_result(result_file, **change)
    assert fairness_gate.check().state == "unreadable"


@pytest.mark.parametrize("text", ["", "{", "[]", '"pass"', "null"])
def test_a_damaged_file_is_locked(result_file, text):
    result_file.write_text(text)
    assert fairness_gate.check().state == "unreadable"


# ---------- the fingerprint ----------
def _copy(root, newline):
    for name in fairness_gate.SCORING_FILES:
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        text = (fairness_gate.APP_DIR / name).read_bytes().replace(b"\r\n", b"\n")
        target.write_bytes(text.replace(b"\n", newline))
    return root


def test_line_endings_do_not_change_the_fingerprint(tmp_path):
    unix, windows = _copy(tmp_path / "a", b"\n"), _copy(tmp_path / "b", b"\r\n")
    assert fairness_gate.files_hash(unix) == fairness_gate.files_hash(windows)


@pytest.mark.parametrize("name", fairness_gate.SCORING_FILES)
def test_a_changed_file_changes_the_fingerprint(tmp_path, name):
    root = _copy(tmp_path, b"\n")
    before = fairness_gate.files_hash(root)
    (root / name).write_bytes((root / name).read_bytes() + b"# changed\n")
    assert fairness_gate.files_hash(root) != before


def test_a_changed_model_or_vote_count_locks(result_file, monkeypatch):
    write_result(result_file)
    monkeypatch.setenv("ATS_MODEL_SKILL_MATCH", "claude-other")
    assert claude_client.model_for(skill_matching.STEP) == "claude-other" and fairness_gate.check().state == "outdated"
    monkeypatch.delenv("ATS_MODEL_SKILL_MATCH")
    assert fairness_gate.check().state == "open"
    monkeypatch.setenv("ATS_MATCH_VOTES", "1" if skill_matching.votes_setting() != 1 else "3")
    assert fairness_gate.check().state == "outdated"


def test_job_limits_and_the_skill_library_do_not_lock(result_file):
    write_result(result_file)
    job_id = new_job()
    with SessionLocal() as db:
        db.get(Job, job_id).shortlist_threshold = 55
        db.add(CompositeSkill(key=f"k{uuid.uuid4().hex[:6]}", name="x", alt_names=[], components=[], source="recruiter"))
        db.commit()
    assert fairness_gate.check().state == "open"


# ---------- the rule ----------
def _ok(match=None):
    return Application(auto_status="shortlist", match_data=match)


@pytest.mark.parametrize("job,match,fragment", [
    (dict(use_llm=True), {"method": "ai"}, "AI second score"),
    ({}, {"method": "keyword"}, "keywords"),
    ({}, None, "keywords"),
    (dict(auto_shortlist=None), {"method": "ai"}, "off"),
])
def test_each_new_condition_blocks(result_file, job, match, fragment):
    write_result(result_file)
    ok, reason = shortlisting.basis(_ok(match), Job(**{"auto_shortlist": True, **job}), 0, 100, 30)
    assert not ok and fragment in reason


def test_all_conditions_together_allow_it(result_file):
    write_result(result_file)
    assert shortlisting.basis(_ok({"method": "ai"}), Job(auto_shortlist=True), 0, 100, 30) == (True, "")


def test_locked_blocks_it(result_file):
    ok, reason = shortlisting.basis(_ok({"method": "ai"}), Job(auto_shortlist=True), 0, 100, 30)
    assert not ok and "locked" in reason


# ---------- through the pipeline ----------
@pytest.fixture
def as_ai(monkeypatch):
    monkeypatch.setattr(shortlisting, "matched_by_ai", lambda app: True)


def test_locked_leaves_a_strong_candidate_undecided(result_file, as_ai):
    a = get(make_app(strong("lk1"), job_id=new_job()))
    assert (a.auto_status, a.status, a.shortlist_state) == ("shortlist", "new", "")


def test_a_damaged_result_never_stops_scoring(result_file, as_ai):
    result_file.write_text("{")
    a = get(make_app(strong("lk2"), job_id=new_job()))
    assert a.score is not None and a.status == "new" and a.processing_state == "done"


def test_removing_a_pass_takes_effect_without_a_restart(result_file, as_ai):
    write_result(result_file)
    job_id = new_job()
    first = make_app(strong("lk3"), job_id=job_id)
    assert get(first).status == "shortlisted"
    result_file.unlink()
    assert get(make_app(strong("lk4"), job_id=job_id)).status == "new"
    assert get(first).status == "shortlisted"                      # waits for a person
    process_application(first)
    a = get(first)
    assert (a.status, a.shortlist_state) == ("new", "withdrawn")
    assert "locked until the fairness test passes" in detail("shortlist_withdrawn", first)[-1]


def test_a_confirmed_shortlist_survives_a_rescore_while_locked(result_file, as_ai, recruiter):
    write_result(result_file)
    aid = make_app(strong("lk5"), job_id=new_job())
    recruiter.post(f"/recruiter/applications/{aid}/shortlist/confirm", follow_redirects=False)
    result_file.unlink()
    process_application(aid)
    assert (get(aid).status, get(aid).shortlist_state) == ("shortlisted", "confirmed")


def test_the_ai_second_score_is_never_shortlisted(result_file, as_ai):
    write_result(result_file)
    a = get(make_app(strong("lk6"), job_id=new_job(use_llm=True)))
    assert a.auto_status == "shortlist" and a.status == "new"


def test_keyword_matching_is_never_shortlisted(result_file):
    write_result(result_file)
    a = get(make_app(strong("lk7"), job_id=new_job()))            # no key in tests: matched by keywords
    assert a.match_data["method"] == "keyword" and a.score is not None
    assert (a.auto_status, a.status) == ("shortlist", "new")


def test_a_job_with_no_stored_setting_is_off(result_file, as_ai):
    write_result(result_file)
    a = get(make_app(strong("lk8"), job_id=new_job(auto_shortlist=None)))
    assert a.status == "new"


# ---------- the job form ----------
def form(**kw):
    base = dict(title=f"Form {uuid.uuid4().hex[:8]}", description="d", required_skills="python", min_years="1",
                shortlist_threshold="70", reject_threshold="35", is_open="on", interview_difficulty="medium")
    base.update(kw)
    return base


def switch(page):
    start = page.index('name="auto_shortlist"')
    return page[start:page.index(">", start)]


def test_a_new_job_starts_off(result_file, recruiter):
    assert "checked" not in switch(recruiter.get("/recruiter/jobs/new").text)
    write_result(result_file)
    tag = switch(recruiter.get("/recruiter/jobs/new").text)
    assert "checked" not in tag and "disabled" not in tag
    assert Job.__table__.c.auto_shortlist.default.arg is False


def test_the_form_shows_the_lock(result_file, recruiter):
    stored_on = new_job()
    for url in ("/recruiter/jobs/new", f"/recruiter/jobs/{stored_on}/edit"):
        page = recruiter.get(url).text
        assert "disabled" in switch(page) and "checked" not in switch(page)
        assert "Locked until the fairness test passes." in page
    write_result(result_file, result="fail")
    assert "Last run 23 Dec 2026: not passed." in recruiter.get("/recruiter/jobs/new").text
    write_result(result_file, fingerprint="older")
    assert "Scoring has changed since the last run on 23 Dec 2026." in recruiter.get("/recruiter/jobs/new").text
    write_result(result_file)
    page = recruiter.get(f"/recruiter/jobs/{stored_on}/edit").text
    assert "checked" in switch(page) and "disabled" not in switch(page) and "Locked until" not in page


def test_fill_the_form_keeps_the_lock(result_file, recruiter):
    page = recruiter.post("/recruiter/jobs/autofill", data=form(auto_shortlist="on", source_text="x")).text
    assert "disabled" in switch(page) and "checked" not in switch(page)


def test_turning_it_on_while_locked_saves_nothing(result_file, recruiter, fake_claude):
    jobs, skills = count(Job), count(CompositeSkill)
    data = form(title="Refused job", required_skills="quantum basket weaving", auto_shortlist="on")
    r = recruiter.post("/recruiter/jobs/save", data=data, follow_redirects=False)
    assert r.status_code == 409 and "Not saved." in r.text and "Locked until the fairness test passes." in r.text
    assert 'value="Refused job"' in r.text and "quantum basket weaving" in r.text
    assert (count(Job), count(CompositeSkill), fake_claude.calls) == (jobs, skills, [])
    assert detail("job_auto_shortlist_refused")[-1] == "Refused job: missing"


def test_refused_edit_changes_nothing(result_file, recruiter):
    job_id = new_job(title="Keep this title", auto_shortlist=False)
    r = recruiter.post("/recruiter/jobs/save", data=form(job_id=str(job_id), title="Changed", auto_shortlist="on"),
                       follow_redirects=False)
    assert r.status_code == 409
    with SessionLocal() as db:
        assert (db.get(Job, job_id).title, db.get(Job, job_id).auto_shortlist) == ("Keep this title", False)


def test_without_a_login_nothing_is_saved(result_file):
    jobs = count(Job)
    r = TestClient(app).post("/recruiter/jobs/save", data=form(auto_shortlist="on"), follow_redirects=False)
    assert r.status_code == 303 and "/recruiter/login" in r.headers["location"] and count(Job) == jobs


def test_saving_while_locked_stores_off_and_records_the_change(result_file, recruiter):
    job_id = new_job()
    r = recruiter.post("/recruiter/jobs/save", data=form(job_id=str(job_id), title="Edited"), follow_redirects=False)
    assert r.status_code == 303
    with SessionLocal() as db:
        assert (db.get(Job, job_id).title, db.get(Job, job_id).auto_shortlist) == ("Edited", False)
    assert detail("job_auto_shortlist_changed")[-1] == "Edited: off"


def test_turning_it_on_when_unlocked_is_recorded_once(result_file, recruiter):
    write_result(result_file)
    r = recruiter.post("/recruiter/jobs/save", data=form(title="Switched on", auto_shortlist="on"),
                       follow_redirects=False)
    job_id = int(r.headers["location"].rsplit("/", 1)[1])
    with SessionLocal() as db:
        assert db.get(Job, job_id).auto_shortlist is True
    recorded = detail("job_auto_shortlist_changed")
    assert recorded[-1] == "Switched on: on"
    recruiter.post("/recruiter/jobs/save", data=form(job_id=str(job_id), title="Switched on", auto_shortlist="on"),
                   follow_redirects=False)
    assert detail("job_auto_shortlist_changed") == recorded


def test_a_waiting_shortlist_can_be_confirmed_or_overturned_while_locked(result_file, as_ai, recruiter):
    write_result(result_file)
    job_id = new_job()
    kept = make_app(strong("lk9"), job_id=job_id)
    dropped = make_app(strong("lk10"), job_id=job_id, email="waiting@example.com", name="Waiting Person")
    assert get(kept).shortlist_state == get(dropped).shortlist_state == "auto"
    result_file.unlink()
    assert recruiter.post(f"/recruiter/applications/{kept}/shortlist/confirm", follow_redirects=False).status_code == 303
    r = recruiter.post(f"/recruiter/applications/{dropped}/shortlist/overturn", data={"status": "hold"},
                       follow_redirects=False)
    assert r.status_code == 303
    assert (get(kept).status, get(kept).shortlist_state) == ("shortlisted", "confirmed")
    assert (get(dropped).status, get(dropped).shortlist_state) == ("hold", "overturned")
    assert detail("shortlist_confirmed", kept) and detail("shortlist_overturned", dropped)
