import os
import tempfile
import uuid

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/t.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/up"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app import graph_client  # noqa: E402
from app.main import app, hash_pw  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models import Application, AuditLog, Candidate, Job, Recruiter, ScreeningFinding  # noqa: E402
from app.parser import mask_identity  # noqa: E402
from app.pipeline import process_application  # noqa: E402
from app.screening import plausibility, timeline  # noqa: E402

from screening_fixtures import resume_text  # noqa: E402

EMAIL, PW = "screen-recruiter@x.com", "pw"
JOB_TITLE = "Screening Test Engineer"
OVERLAP = ["Senior Engineer, Acme  Jan 2020 - Present", "Lead Developer, Beta  Jun 2020 - Dec 2021"]
CLEAN = ["Software Engineer, Acme  Jan 2020 - Mar 2022", "Senior Software Engineer, Beta  Apr 2022 - Present"]


def setup_module():
    with SessionLocal() as db:  # idempotent: the duplicates tests reuse this setup in the same database
        if not db.scalar(select(Recruiter).where(Recruiter.email == EMAIL)):
            db.add(Recruiter(email=EMAIL, password_hash=hash_pw(PW)))
        if not db.scalar(select(Job).where(Job.title == JOB_TITLE)):
            db.add(Job(title=JOB_TITLE, description="Build services.", required_skills=["python"], min_years=1))
        db.commit()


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


def _job_id():
    with SessionLocal() as db:
        return db.scalar(select(Job.id).where(Job.title == JOB_TITLE))


def make_app(text=None, *, email=None, name="Pat Example", phone="", ext=".txt", path=None, run=True, job_id=None, **fields):
    """Create a candidate and application directly, then score and screen it."""
    email = email or f"{uuid.uuid4().hex[:8]}@example.com"
    if path is None:
        up = os.environ["UPLOAD_DIR"]
        os.makedirs(up, exist_ok=True)
        path = os.path.join(up, f"{uuid.uuid4().hex}{ext}")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
    with SessionLocal() as db:
        cand = Candidate(name=name, email=email, phone=phone, consent=True)
        db.add(cand)
        db.flush()
        a = Application(job_id=job_id or _job_id(), candidate_id=cand.id, resume_path=str(path), **fields)
        db.add(a)
        db.commit()
        aid = a.id
    if run:
        process_application(aid)
    return aid


def get(aid):
    with SessionLocal() as db:
        a = db.get(Application, aid)
        db.refresh(a)
        _ = a.findings, a.candidate
        db.expunge(a)
        return a


def audits(aid):
    with SessionLocal() as db:
        return [r.action for r in db.scalars(select(AuditLog).where(AuditLog.application_id == aid)).all()]


def kinds(aid):
    return sorted(f.kind for f in get(aid).findings)


# ---------- foundation: the rejection rule and its guards ----------
def test_factual_finding_rejects_automatically_and_is_audited():
    aid = make_app(resume_text("flow1", OVERLAP))
    a = get(aid)
    assert (a.status, a.auto_status, a.decision_source, a.rejection_state) == ("rejected", "reject", "screening", "awaiting_confirmation")
    assert a.decided_by_human is False and a.auto_rejected_at is not None
    assert kinds(aid) == ["timeline"] and a.screening_status == "ok"
    assert {"screening_run", "screening_rejected"} <= set(audits(aid))


def test_clean_resume_is_not_rejected_but_the_run_is_audited():
    aid = make_app(resume_text("flow2", CLEAN))
    a = get(aid)
    assert a.status == "new" and a.decision_source == "" and kinds(aid) == []
    assert "screening_run" in audits(aid) and "screening_rejected" not in audits(aid)
    assert a.score is not None and a.person_key.endswith("@example.com")


def test_near_empty_resume_is_never_rejected():
    aid = make_app("Engineer, A  Jan 2020 - Present\nEngineer, B  Jun 2020 - Dec 2021")
    a = get(aid)
    assert a.status == "new" and a.screening_status == "skipped" and kinds(aid) == ["timeline"]


def test_a_recruiter_decision_is_never_overwritten():
    aid = make_app(resume_text("flow4", OVERLAP), decided_by_human=True, status="shortlisted", decision_source="recruiter")
    a = get(aid)
    assert a.status == "shortlisted" and a.decision_source == "recruiter" and kinds(aid) == ["timeline"]


def test_locked_application_is_not_rejected_again():
    aid = make_app(resume_text("flow5", OVERLAP), screening_locked=True)
    assert get(aid).status == "new" and kinds(aid) == ["timeline"]


def test_a_failing_check_never_blocks_scoring(monkeypatch):
    def boom(text, today=None):
        raise RuntimeError("check broke")
    monkeypatch.setattr(timeline, "find_issues", boom)
    aid = make_app(resume_text("flow6", OVERLAP))
    a = get(aid)
    # One crashed check no longer stops the others: the run is partial and the score stands.
    assert a.screening_status == "partial" and a.score is not None
    assert a.pipeline["timeline"]["state"] == "failed" and a.pipeline["done"]["state"] == "done"


def test_findings_are_deleted_with_the_application(recruiter):
    aid = make_app(resume_text("flow7", OVERLAP))
    cand_id = get(aid).candidate_id
    assert recruiter.post(f"/recruiter/candidates/{cand_id}/delete", follow_redirects=False).status_code == 303
    with SessionLocal() as db:
        assert db.scalars(select(ScreeningFinding).where(ScreeningFinding.application_id == aid)).first() is None


def test_rescoring_withdraws_an_unconfirmed_rejection_when_the_basis_is_gone():
    aid = make_app(resume_text("flow8", OVERLAP))
    a = get(aid)
    with open(a.resume_path, "w", encoding="utf-8") as fh:
        fh.write(resume_text("flow8b", CLEAN))
    process_application(aid)
    a = get(aid)
    assert (a.status, a.decision_source, a.rejection_state) == ("new", "", "") and kinds(aid) == []
    assert "screening_rejection_withdrawn" in audits(aid)


def test_careers_form_applications_are_screened_too(recruiter):
    c = TestClient(app)
    email = f"{uuid.uuid4().hex[:8]}@example.com"
    r = c.post(f"/jobs/{_job_id()}/apply", data={"name": "Form Person", "email": email, "consent": "on"},
               files={"resume": ("r.txt", resume_text("flow9", OVERLAP).encode())}, follow_redirects=False)
    assert r.status_code == 303
    with SessionLocal() as db:
        a = db.scalar(select(Application).join(Candidate).where(Candidate.email == email))
        assert a.status == "rejected" and a.decision_source == "screening"


# ---------- recruiter review: panel, check, confirm, overturn, notice ----------
def test_panel_lists_findings_and_marking_one_checked_persists(recruiter):
    aid = make_app(resume_text("rev1", OVERLAP))
    page = recruiter.get(f"/recruiter/applications/{aid}").text
    assert "Rejected automatically by resume screening" in page and "Rejected automatically" in page
    timeline_tab = recruiter.get(f"/recruiter/applications/{aid}?tab=timeline").text
    assert "overlap by 19 months" in timeline_tab
    fid = get(aid).findings[0].id
    r = recruiter.post(f"/recruiter/findings/{fid}/check", data={"note": "Checked with candidate: contract", "tab": "timeline"},
                       follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].endswith("?tab=timeline")
    again = recruiter.get(f"/recruiter/applications/{aid}?tab=timeline").text
    assert "Checked by " + EMAIL in again and "Checked with candidate: contract" in again
    assert {"finding_checked", "findings_viewed"} <= set(audits(aid))
    assert recruiter.post("/recruiter/findings/99999/check", follow_redirects=False).status_code == 404


def test_clean_candidate_panel_says_nothing_needs_verifying(recruiter):
    aid = make_app(resume_text("rev2", CLEAN))
    assert "Clear" in recruiter.get(f"/recruiter/applications/{aid}").text
    assert "This check ran and found nothing" in recruiter.get(f"/recruiter/applications/{aid}?tab=timeline").text


def test_plain_text_resume_says_document_checks_do_not_apply(recruiter):
    aid = make_app(resume_text("rev2b", CLEAN))
    assert "there is no hidden text to find" in recruiter.get(f"/recruiter/applications/{aid}?tab=document").text


def test_confirm_sends_notice_to_outbox_without_findings_or_scores(recruiter, outbox):
    aid = make_app(resume_text("rev3", OVERLAP), email="confirm-me@example.com", name="Casey Confirm")
    score = get(aid).score
    r = recruiter.post(f"/recruiter/applications/{aid}/screening/confirm", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].endswith("?notice=dry_run")
    a = get(aid)
    assert a.rejection_state == "confirmed" and a.notice_mode == "dry_run" and a.notice_sent_at is not None
    assert a.rejection_reviewed_by == EMAIL
    files = list(outbox.glob("*notice*"))
    assert len(files) == 1
    body = files[0].read_text(encoding="utf-8")
    assert "confirm-me@example.com" in body and "automated screening" in body and "reply to this email" in body
    for leak in (str(score), "overlap", "Senior Engineer", "Acme", "finding"):
        assert leak not in body
    assert {"screening_confirmed", "rejection_notice"} <= set(audits(aid))
    # a second confirm is refused and sends nothing more
    assert recruiter.post(f"/recruiter/applications/{aid}/screening/confirm", follow_redirects=False).status_code == 409
    assert len(list(outbox.glob("*notice*"))) == 1
    assert "saved to the outbox folder" in recruiter.get(f"/recruiter/applications/{aid}").text


def test_nothing_is_sent_before_a_recruiter_confirms(outbox):
    make_app(resume_text("rev4", OVERLAP))
    assert not outbox.exists() or not list(outbox.glob("*notice*"))


def test_failed_notice_can_be_resent(recruiter, outbox, monkeypatch):
    aid = make_app(resume_text("rev5", OVERLAP), email="resend@example.com")
    sent = []

    def boom(to, subject, body):
        raise RuntimeError("403")
    monkeypatch.setenv("INVITE_SEND", "1")
    monkeypatch.setattr(graph_client, "send_mail", boom)
    r = recruiter.post(f"/recruiter/applications/{aid}/screening/confirm", follow_redirects=False)
    assert r.headers["location"].endswith("?notice=failed")
    a = get(aid)
    assert a.rejection_state == "confirmed" and a.notice_mode == "failed" and a.notice_sent_at is None
    assert "could not be sent" in recruiter.get(r.headers["location"]).text
    monkeypatch.setattr(graph_client, "send_mail", lambda to, s, b: sent.append(to))
    assert recruiter.post(f"/recruiter/applications/{aid}/screening/resend-notice", follow_redirects=False).headers["location"].endswith("?notice=sent")
    assert sent == ["resend@example.com"] and get(aid).notice_mode == "sent"
    # nothing left to resend
    assert recruiter.post(f"/recruiter/applications/{aid}/screening/resend-notice", follow_redirects=False).status_code == 409


def test_overturn_sets_status_locks_screening_and_sends_no_notice(recruiter, outbox):
    aid = make_app(resume_text("rev6", OVERLAP))
    bad = recruiter.post(f"/recruiter/applications/{aid}/screening/overturn", data={"status": "rejected"}, follow_redirects=False)
    assert bad.status_code == 400
    r = recruiter.post(f"/recruiter/applications/{aid}/screening/overturn", data={"status": "hold", "note": "Contract roles"}, follow_redirects=False)
    assert r.status_code == 303
    a = get(aid)
    assert (a.status, a.rejection_state, a.decision_source) == ("hold", "overturned", "recruiter")
    assert a.screening_locked and a.decided_by_human and a.notes == "Contract roles"
    assert "screening_overturned" in audits(aid) and not outbox.exists()
    process_application(aid)  # re-score: must not reject again
    a = get(aid)
    assert a.status == "hold" and kinds(aid) == ["timeline"]
    assert "A recruiter overturned an automated rejection" in recruiter.get(f"/recruiter/applications/{aid}").text


def test_overturn_and_confirm_need_an_automated_rejection(recruiter):
    aid = make_app(resume_text("rev7", CLEAN))
    assert recruiter.post(f"/recruiter/applications/{aid}/screening/overturn", data={"status": "new"}, follow_redirects=False).status_code == 409
    assert recruiter.post(f"/recruiter/applications/{aid}/screening/confirm", follow_redirects=False).status_code == 409
    assert recruiter.post("/recruiter/applications/99999/screening/confirm", follow_redirects=False).status_code == 404


def test_deciding_anything_but_rejected_overturns(recruiter):
    aid = make_app(resume_text("rev8", OVERLAP))
    recruiter.post(f"/recruiter/applications/{aid}/decide", data={"status": "shortlisted"}, follow_redirects=False)
    a = get(aid)
    assert (a.status, a.rejection_state, a.decision_source) == ("shortlisted", "overturned", "recruiter") and a.screening_locked
    aid2 = make_app(resume_text("rev8b", OVERLAP))
    recruiter.post(f"/recruiter/applications/{aid2}/decide", data={"status": "rejected"}, follow_redirects=False)
    b = get(aid2)
    assert (b.status, b.rejection_state, b.decision_source) == ("rejected", "awaiting_confirmation", "screening")


def test_queue_lists_only_unconfirmed_rejections_and_dashboard_links_it(recruiter, outbox):
    waiting = make_app(resume_text("rev9", OVERLAP), name="Waiting Person")
    done = make_app(resume_text("rev9b", OVERLAP), name="Confirmed Person")
    recruiter.post(f"/recruiter/applications/{done}/screening/confirm", follow_redirects=False)
    page = recruiter.get("/recruiter/screening").text
    assert "Waiting Person" in page and "Confirmed Person" not in page
    assert "screening_queue_viewed" in _all_audit_actions()
    assert "automated rejection" in recruiter.get("/recruiter").text and "/recruiter/screening" in recruiter.get("/recruiter").text
    assert get(waiting).rejection_state == "awaiting_confirmation"


def _all_audit_actions():
    with SessionLocal() as db:
        return [r.action for r in db.scalars(select(AuditLog)).all()]


def test_candidates_never_see_findings_or_screening_state():
    aid = make_app(resume_text("rev10", OVERLAP))
    anon = TestClient(app)
    for url in ("/", f"/jobs/{_job_id()}"):
        t = anon.get(url).text
        assert "Items to verify" not in t and "overlap" not in t.lower().replace("overlap by", "")
    assert anon.get(f"/recruiter/applications/{aid}", follow_redirects=False).status_code == 303
    assert "automated screening" in anon.get("/").text and "make every decision" not in anon.get("/").text


# ---------- plausibility notes ----------
def test_plausibility_gets_masked_text_only_and_never_rejects(monkeypatch):
    seen = {}

    def stub(masked, job_title):
        seen["masked"], seen["title"] = masked, job_title
        from app.screening.base import Finding
        return [Finding(kind="plausibility", factual=False, summary="This claim may need a question: scale",
                        evidence={"quote": "owned all revenue", "reason": "scale"})]
    monkeypatch.setattr(plausibility, "plausibility_notes", stub)
    text = resume_text("pl1", CLEAN, ["Contact pat.example@example.com or +1 415 555 0134"])
    aid = make_app(text, email="pat.example@example.com", name="Pat Example", phone="+1 415 555 0134")
    a = get(aid)
    assert seen["masked"] == mask_identity(text, "Pat Example", "pat.example@example.com", "+1 415 555 0134")
    assert "pat.example@example.com" not in seen["masked"] and "Pat" not in seen["masked"] and seen["title"] == JOB_TITLE
    assert [(f.kind, f.factual) for f in a.findings] == [("plausibility", False)]
    assert (a.status, a.decision_source, a.rejection_state) == ("new", "", "")


def test_plausibility_failure_keeps_factual_findings_and_marks_partial(monkeypatch):
    def boom(masked, title):
        raise plausibility.PlausibilityUnavailable("down")
    monkeypatch.setattr(plausibility, "plausibility_notes", boom)
    aid = make_app(resume_text("pl2", OVERLAP))
    a = get(aid)
    assert a.screening_status == "partial" and kinds(aid) == ["timeline"] and a.status == "rejected"


def test_plausibility_without_a_key_returns_no_notes(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert plausibility.plausibility_notes("masked text", "Engineer") == []


def test_plausibility_parses_notes_and_signals_failure(monkeypatch):
    import httpx
    monkeypatch.setenv("GROQ_API_KEY", "k")

    class R:
        status_code = 200
        headers = {}
        def raise_for_status(self): pass
        def json(self): return {"choices": [{"message": {"content": 'x {"notes":[{"quote":"sole owner of revenue","reason":"Too large for the role."}]} y'}}]}
    monkeypatch.setattr(httpx, "post", lambda *a, **k: R())
    notes = plausibility.plausibility_notes("masked", "Engineer")
    assert len(notes) == 1 and notes[0].factual is False and notes[0].evidence["quote"] == "sole owner of revenue"

    def down(*a, **k):
        raise httpx.ConnectError("no network")
    monkeypatch.setattr(httpx, "post", down)
    with pytest.raises(plausibility.PlausibilityUnavailable):
        plausibility.plausibility_notes("masked", "Engineer")


# ---------- convergence: near-empty hidden text, timing, "must not" requirements ----------
def test_near_empty_resume_with_hidden_text_is_still_rejected(tmp_path):
    from screening_fixtures import make_pdf
    f = make_pdf(tmp_path / "r.pdf", ["Engineer, Acme  2020 - 2022"], hidden=[("python kubernetes docker terraform react aws", "white")])
    aid = make_app(path=f, run=True)
    a = get(aid)
    assert a.screening_status == "skipped" and kinds(aid) == ["hidden_text"]
    assert (a.status, a.decision_source, a.rejection_state) == ("rejected", "screening", "awaiting_confirmation")
    with SessionLocal() as db:
        detail = db.scalar(select(AuditLog.detail).where(AuditLog.application_id == aid, AuditLog.action == "screening_rejected"))
    assert "hidden_text" in detail and "hidden" in detail.lower()  # the findings behind it are audited


def test_near_empty_resume_with_only_other_findings_still_goes_to_a_person():
    aid = make_app("Engineer, A  Jan 2020 - Present\nEngineer, B  Jun 2020 - Dec 2021")
    assert get(aid).status == "new"


def test_screening_and_scoring_finish_well_inside_the_one_minute_target():
    import time
    text = resume_text("time1", OVERLAP, [filler_big()])
    t = time.perf_counter()
    make_app(text)
    assert time.perf_counter() - t < 20  # SC-005 allows 60 s; this leaves ample headroom on slow machines


def filler_big():
    from screening_fixtures import filler
    return filler("time-big", 1500)


def test_there_is_no_fraud_score_or_ai_writing_judgement():
    banned = ("fraud", "stylometr", "ai_written", "ai_generated", "ai_likelihood")
    cols = [c.name for c in Application.__table__.columns] + [c.name for c in ScreeningFinding.__table__.columns]
    assert not [c for c in cols if any(b in c.lower() for b in banned)]
    from app.screening import base
    assert not [k for k in base.KIND_LABELS if any(b in k for b in banned)]
    import pathlib
    src = " ".join(p.read_text(encoding="utf-8").lower() for p in pathlib.Path("app/screening").glob("*.py"))
    assert "stylometr" not in src.replace("no stylometric", "").replace("stylometric or", "")
