"""specs/016: only serious findings reject, only when the job allows it, and past unfair rejections are withdrawn."""
import uuid

import pytest
from sqlalchemy import create_engine, delete, select, text as sql

from test_screening_flow import (CLEAN, DROP, EMAIL, REJECT, audits, get, kinds, make_app, outbox,  # noqa: F401
                                 recruiter, setup_module)
from test_shortlisting import strong
from screening_fixtures import filler, make_pdf, resume_text

from app import main, pipeline, shortlisting
from app.db import SessionLocal
from app.models import AuditLog, Job, ScreeningFinding
from app.pipeline import process_application
from app.screening.base import Finding, is_serious

JUMP = ["Junior Engineer, Acme  Jan 2020 - Jun 2020", "Director of Engineering, Beta  Jul 2020 - Present"]
TOTAL = ["20 years of experience"]


def new_job(**kw):
    with SessionLocal() as db:
        j = Job(**{"title": f"Reject Job {uuid.uuid4().hex[:6]}", "required_skills": ["python"], "min_years": 1, **kw})
        db.add(j)
        db.commit()
        return j.id


def set_job(job_id, **kw):
    with SessionLocal() as db:
        for k, v in kw.items():
            setattr(db.get(Job, job_id), k, v)
        db.commit()


def detail(aid, action):
    with SessionLocal() as db:
        return db.scalar(select(AuditLog.detail).where(AuditLog.application_id == aid, AuditLog.action == action)
                         .order_by(AuditLog.id.desc()))


@pytest.fixture
def allows():
    return new_job(auto_reject=True)


# ---------------------------------------------------------------- the rule
@pytest.mark.parametrize("kind,evidence,serious", [
    ("hidden_text", {}, True), ("duplicate", {"similarity": 0.9}, True),
    ("shared_contact", {"field": "email"}, True), ("shared_contact", {"field": "phone"}, False),
    ("skill_history", {"type": "tool_age"}, True), ("skill_history", {"type": "total_years"}, False),
    ("timeline", {"type": "regression"}, False), ("timeline", {"type": "jump"}, False),
    ("timeline", {"type": "overlap"}, False), ("plausibility", {}, False),
    ("shared_contact", None, False), ("skill_history", {}, False), ("something_new", {"type": "tool_age"}, False),
])
def test_what_is_serious(kind, evidence, serious):
    assert is_serious(kind, evidence) is serious
    assert Finding(kind=kind, summary="", evidence=evidence or {}).serious is serious
    assert ScreeningFinding(kind=kind, evidence=evidence).serious is serious


# ---------------------------------------------------------------- US1
@pytest.mark.parametrize("roles,extra,found", [
    (DROP, [], ["timeline"]), (JUMP, [], ["timeline"]), (CLEAN, TOTAL, ["skill_history"]),
    (DROP, TOTAL, ["skill_history", "timeline"]),
])
def test_ordinary_careers_are_notes_and_never_reject(allows, roles, extra, found):
    aid = make_app(strong(uuid.uuid4().hex, roles=roles, extra=extra), job_id=allows)
    a = get(aid)
    assert kinds(aid) == found and not any(f.serious for f in a.findings)
    assert (a.status, a.decision_source, a.rejection_state) == ("new", "", "")
    assert a.shortlist_state == "" and "screening_rejected" not in audits(aid)     # a note still stops a shortlist


def test_a_shared_phone_rejects_neither_person(allows):
    a = make_app(resume_text("fam1", CLEAN), job_id=allows, name="Ina Family", phone="+1 415 555 0777")
    b = make_app(resume_text("fam2", CLEAN), job_id=allows, name="Otto Relative", phone="+1 415 555 0777")
    assert kinds(a) == kinds(b) == ["shared_contact"]
    assert get(a).status == get(b).status == "new"


def test_a_serious_finding_decides_and_only_it_is_named(allows, recruiter):
    aid = make_app(resume_text("mix1", REJECT), job_id=allows)
    assert kinds(aid) == ["skill_history", "timeline"] and get(aid).status == "rejected"
    why = detail(aid, "screening_rejected")
    assert "skill_history" in why and "timeline" not in why and "Title level" not in why
    page = recruiter.get(f"/recruiter/applications/{aid}").text
    reason = page.split("A serious finding triggered this")[1].split("</div>")[0]
    assert "Skill history" in reason and "Timeline" not in reason
    note = recruiter.get(f"/recruiter/applications/{aid}?tab=timeline").text
    assert "Note to check" in note and "This never rejects a candidate." in note
    assert ">Serious<" in recruiter.get(f"/recruiter/applications/{aid}?tab=skill_history").text


# ---------------------------------------------------------------- US2
def test_the_setting_is_off_unless_turned_on():
    with SessionLocal() as db:
        assert db.get(Job, new_job()).auto_reject is False


def test_a_job_from_before_the_setting_counts_as_off(tmp_path, monkeypatch):
    old = create_engine(f"sqlite:///{(tmp_path / 'old.db').as_posix()}")
    with old.begin() as c:
        c.execute(sql("CREATE TABLE jobs (id INTEGER PRIMARY KEY, title VARCHAR)"))
        c.execute(sql("INSERT INTO jobs (title) VALUES ('Old job')"))
    monkeypatch.setattr(main, "engine", old)
    main._ensure_schema()
    with old.connect() as c:
        assert not c.execute(sql("SELECT auto_reject FROM jobs")).scalar_one()
    old.dispose()


def test_off_means_found_and_shown_but_not_rejected(recruiter):
    aid = make_app(resume_text("off1", REJECT), job_id=new_job())
    a = get(aid)
    assert a.status == "new" and a.auto_status != "" and any(f.serious for f in a.findings)
    assert "A person needs to decide." in recruiter.get(f"/recruiter/applications/{aid}").text
    recruiter.post(f"/recruiter/applications/{aid}/decide", data={"status": "hold"})
    assert "A person needs to decide." not in recruiter.get(f"/recruiter/applications/{aid}").text


def test_each_job_decides_for_its_own_application(allows):
    base = filler("two-jobs", 160)
    on = make_app(resume_text("two", CLEAN, [base]), job_id=allows, name="First Author")
    off = make_app(resume_text("two", CLEAN, [base]), job_id=new_job(), name="Second Author")
    assert kinds(on) == kinds(off) == ["duplicate"]
    assert get(on).status == "rejected" and get(off).status == "new"


def test_hidden_text_in_a_near_empty_resume_follows_the_setting(tmp_path, allows):
    def app_for(job_id, name):
        f = make_pdf(tmp_path / name, ["Engineer, Acme  2020 - 2022"], hidden=[("python kubernetes docker react", "white")])
        return get(make_app(path=f, job_id=job_id))
    assert app_for(allows, "a.pdf").status == "rejected" and app_for(new_job(), "b.pdf").status == "new"


def test_turning_it_off_waits_for_a_rescore_then_withdraws(allows):
    aid = make_app(resume_text("turn", REJECT), job_id=allows)
    set_job(allows, auto_reject=False)
    assert get(aid).rejection_state == "awaiting_confirmation"
    process_application(aid)
    a = get(aid)
    assert (a.status, a.decision_source, a.rejection_state) == ("new", "", "")
    assert detail(aid, "screening_rejection_withdrawn") == "automatic rejection is off for this job"
    set_job(allows, auto_reject=True)
    assert get(aid).status == "new"                     # turning it on rejects nobody by itself
    process_application(aid)
    assert get(aid).status == "rejected"


def test_an_overturned_rejection_never_comes_back(allows, recruiter):
    aid = make_app(resume_text("over", REJECT), job_id=allows)
    recruiter.post(f"/recruiter/applications/{aid}/screening/overturn", data={"status": "new"})
    process_application(aid)
    assert get(aid).status == "new"


def _changes():
    with SessionLocal() as db:
        return [(r.actor, r.detail) for r in db.scalars(select(AuditLog).where(
            AuditLog.action == "job_auto_reject_changed").order_by(AuditLog.id))]


def test_the_job_form_saves_and_audits_the_setting(recruiter):
    before = len(_changes())
    form = {"title": f"Form {uuid.uuid4().hex[:6]}", "required_skills": "python"}
    new = recruiter.get("/recruiter/jobs/new").text.split('name="auto_reject"')[1].split(">")[0]
    assert "checked" not in new
    jid = int(recruiter.post("/recruiter/jobs/save", data=form, follow_redirects=False).headers["location"].rsplit("/", 1)[1])
    assert len(_changes()) == before                    # off to begin with: nothing changed
    for value, word in (("on", "on"), ("on", None), (None, "off")):
        n = len(_changes())
        recruiter.post("/recruiter/jobs/save", data={**form, "job_id": jid, **({"auto_reject": value} if value else {})})
        with SessionLocal() as db:
            assert db.get(Job, jid).auto_reject is bool(value)
        assert _changes()[n:] == ([(EMAIL, f"{form['title']}: {word}")] if word else [])


@pytest.mark.parametrize("ticked", [True, False])
def test_fill_the_form_keeps_the_setting(recruiter, ticked):
    page = recruiter.post("/recruiter/jobs/autofill", data={"source_text": "short", **({"auto_reject": "on"} if ticked else {})}).text
    assert ("checked" in page.split('name="auto_reject"')[1].split(">")[0]) is ticked


# ---------------------------------------------------------------- US3
def _old_rejection(findings, state="awaiting_confirmation", score=80.0, words=60, **fields):
    """An application as the old rule left it, with stored findings and nothing re-processed."""
    fields = {"status": "rejected", "decision_source": "screening", **fields}
    aid = make_app(resume_text(uuid.uuid4().hex, CLEAN), run=False, job_id=new_job(), auto_status="reject",
                   rejection_state=state, score=score, resume_text="word " * words, **fields)
    with SessionLocal() as db:
        for kind, evidence in findings:
            db.add(ScreeningFinding(application_id=aid, kind=kind, summary=f"{kind} item", evidence=evidence))
        db.commit()
    return aid


def _forget():
    with SessionLocal() as db:
        db.execute(delete(AuditLog).where(AuditLog.action == pipeline.REJECT_RULE_DONE))
        db.commit()


NOTE, OVERLAP = ("timeline", {"type": "regression"}), ("timeline", {"type": "overlap"})
PHONE, HIDDEN = ("shared_contact", {"field": "phone"}), ("hidden_text", {})


def test_past_rejections_resting_on_notes_are_withdrawn_once(monkeypatch, recruiter, outbox, fake_claude):
    good, low, short = _old_rejection([NOTE, PHONE]), _old_rejection([OVERLAP], score=10.0), _old_rejection([NOTE], words=5)
    serious = _old_rejection([HIDDEN, NOTE])
    confirmed = _old_rejection([NOTE], state="confirmed", decided_by_human=True)
    overturned = _old_rejection([NOTE], state="overturned", status="hold", decision_source="recruiter", decided_by_human=True)
    before = {i: (get(i).status, get(i).rejection_state, get(i).auto_status) for i in (serious, confirmed, overturned)}
    monkeypatch.setattr(shortlisting, "apply", lambda *a, **k: pytest.fail("the correction must not shortlist"))
    _forget()

    assert pipeline.correct_unfair_rejections() >= 3

    for aid, suggestion in ((good, "shortlist"), (low, "reject"), (short, "review")):
        a = get(aid)
        assert (a.status, a.decision_source, a.rejection_state, a.auto_status) == ("new", "", "", suggestion)
        assert audits(aid) == ["screening_rejection_withdrawn"] and a.shortlist_state == ""
    assert {i: (get(i).status, get(i).rejection_state, get(i).auto_status) for i in before} == before
    assert fake_claude.calls == [] and not outbox.exists()
    # stored findings carry the right label without being processed again (FR-015)
    assert "Note to check" in recruiter.get(f"/recruiter/applications/{good}?tab=timeline").text
    queue = recruiter.get("/recruiter/screening").text
    assert f"/recruiter/applications/{serious}" in queue and f"/recruiter/applications/{good}\"" not in queue

    late = _old_rejection([NOTE])
    assert pipeline.correct_unfair_rejections() == 0 and get(late).status == "rejected"


def test_a_stopped_correction_changes_nothing_and_runs_again(monkeypatch):
    from app import scoring
    a, b = _old_rejection([NOTE]), _old_rejection([NOTE])
    _forget()
    real, calls = scoring.decide, []

    def flaky(*args):
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("stopped")
        return real(*args)
    monkeypatch.setattr(scoring, "decide", flaky)
    assert pipeline.correct_unfair_rejections() == 0
    assert get(a).status == get(b).status == "rejected" and audits(a) == audits(b) == []
    assert pipeline.correct_unfair_rejections() >= 2
    assert get(a).status == get(b).status == "new" and len(audits(a)) == 1
