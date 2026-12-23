"""Overview explanation, consent and past applicants (specs/012 US4, US6; FR-022 to FR-024a). Offline."""
import os
import tempfile
from types import SimpleNamespace

_tmp = tempfile.mkdtemp()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_tmp}/t.db")
os.environ.setdefault("UPLOAD_DIR", f"{_tmp}/up")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app, hash_pw, past_applicants_who_fit  # noqa: E402
from app.models import Application, AuditLog, Candidate, Job, Recruiter  # noqa: E402
from app.scoring import score_from_matches  # noqa: E402

Base.metadata.create_all(engine)
EMAIL = "pages012@x.com"


def md(method="ai", typ="components", consent_skill="salesforce"):
    return {"version": 1, "method": method,
            "skills": [{"skill": consent_skill, "kind": "required", "type": typ, "component": "salesforce flow",
                        "quotes": ["Built Salesforce Flow automations for lead routing."], "inferred_from": [],
                        "verified": True, "discarded": ["Invented line that is not in the resume."]},
                       {"skill": "sql", "kind": "required", "type": "none", "component": "", "quotes": [],
                        "inferred_from": [], "verified": True, "discarded": []}],
            "roles": [{"title": "CRM Developer", "date_text": "Jan 2021 - Present", "relevant": True,
                       "skills": ["salesforce"], "quote": "Built Salesforce Flow automations for lead routing.",
                       "months": 72},
                      {"title": "Support Agent", "date_text": "Jan 2015 - Dec 2020", "relevant": False, "skills": [],
                       "quote": "", "months": 72}],
            "experience": {"overall_months": 72, "source": "roles",
                           "per_skill": {"salesforce": {"months": 72, "last_used": [2026, 12], "recency": 1.0}}},
            "outcomes": [{"quote": "Reduced manual data entry by 40%.", "need": "automation", "verified": True}],
            "signals": [{"kind": "stuffing", "reason": "Bulk list", "quote": "q", "severity": 2, "verified": True}],
            **({"not_assessed": ["outcomes", "signals"]} if method == "keyword" else {})}


def make(job_title, cand_email, data, consent=False, skills=("salesforce", "sql")):
    with SessionLocal() as db:
        job = db.scalar(select(Job).where(Job.title == job_title))
        if job is None:
            job = Job(title=job_title, required_skills=list(skills), nice_skills=[], knockouts=[], min_years=3)
            db.add(job)
            db.flush()
        cand = Candidate(name=f"Cand {cand_email}", email=cand_email, consent=True, consent_basis="careers_form",
                         consider_other_roles=consent)
        db.add(cand)
        db.flush()
        a = Application(job_id=job.id, candidate_id=cand.id, resume_path="x.txt", match_data=data, resume_text="x")
        if data is not None:
            r = score_from_matches(data, job, {"education": ""})
            a.score, a.breakdown, a.explanation, a.auto_status = r["score"], r["breakdown"], r["explanation"], "review"
        else:
            a.score, a.auto_status, a.explanation = 60, "review", "old"
            a.breakdown = {"required": 30, "nice": 10, "experience": 10, "education": 10}
        db.add(a)
        db.commit()
        return a.id, job.id, cand.id


@pytest.fixture
def rec():
    with SessionLocal() as db:
        if not db.scalar(select(Recruiter).where(Recruiter.email == EMAIL)):
            db.add(Recruiter(email=EMAIL, password_hash=hash_pw("pw")))
            db.commit()
    c = TestClient(app)
    c.post("/recruiter/login", data={"email": EMAIL, "password": "pw"}, follow_redirects=False)
    return c


def test_overview_explains_every_point(rec):
    aid, _, _ = make("Overview Job", "ov1@x.com", md())
    page = rec.get(f"/recruiter/applications/{aid}").text
    for text in ("How the score was built", "Through components: salesforce flow", "Not found",
                 "Built Salesforce Flow automations for lead routing.", "Relevant experience",
                 "not counted, not relevant", "Outcomes credited", "Keyword stuffing", "never reject",
                 "Not counted: 1 AI quote", "/ 50", "/ 10", "Profile signals"):
        assert text in page, text
    with SessionLocal() as db:
        b = db.get(Application, aid).breakdown
        total = b["required"] + b["nice"] + b["experience"] + b["education"] + b["outcomes"] - b["deduction"]
        assert round(total, 1) == db.get(Application, aid).score


def test_keyword_fallback_and_old_application_notes(rec):
    aid, _, _ = make("Overview Job", "ov2@x.com", md(method="keyword", typ="direct"))
    assert "Matched by keywords: AI matching was unavailable" in rec.get(f"/recruiter/applications/{aid}").text
    old, _, _ = make("Overview Job", "ov3@x.com", None)
    page = rec.get(f"/recruiter/applications/{old}").text
    assert "Scored with keyword matching, before skill matching by meaning" in page and "/ 55" in page


def test_careers_checkbox_stores_and_later_application_withdraws(tmp_path):
    with SessionLocal() as db:
        j1 = Job(title="Careers A", required_skills=["python"], is_open=True)
        j2 = Job(title="Careers B", required_skills=["python"], is_open=True)
        db.add_all([j1, j2])
        db.commit()
        ids = (j1.id, j2.id)
    c = TestClient(app)
    files = {"resume": ("cv.txt", b"Python developer " * 40, "text/plain")}
    form = {"name": "Opt In", "email": "optin@x.com", "consent": "on", "consider_other_roles": "on"}
    c.post(f"/jobs/{ids[0]}/apply", data=form, files=files, follow_redirects=False)
    with SessionLocal() as db:
        cand = db.scalar(select(Candidate).where(Candidate.email == "optin@x.com"))
        assert cand.consider_other_roles and cand.consider_other_roles_at
    form.pop("consider_other_roles")
    c.post(f"/jobs/{ids[1]}/apply", data=form, files=files, follow_redirects=False)
    with SessionLocal() as db:
        assert not db.scalar(select(Candidate).where(Candidate.email == "optin@x.com")).consider_other_roles


def test_past_applicants_only_with_consent_best_first(rec):
    make("Old Role", "fit1@x.com", md(), consent=True)
    make("Old Role", "nofit@x.com", md(), consent=False)
    make("Old Role", "kw@x.com", md(method="keyword", typ="direct"), consent=True)
    _, job_id, _ = make("New Role", "self@x.com", md(), consent=True)
    with SessionLocal() as db:
        rows = past_applicants_who_fit(db, db.get(Job, job_id))
        emails = [r["a"].candidate.email for r in rows]
    assert "fit1@x.com" in emails and "nofit@x.com" not in emails and "kw@x.com" not in emails
    assert "self@x.com" not in emails                    # own job's applicants are not "past applicants"
    assert "Past applicants who fit" in rec.get(f"/recruiter/jobs/{job_id}").text


def test_recruiter_withdraws_consent_and_candidate_disappears(rec):
    aid, _, cid = make("Old Role 2", "wd@x.com", md(), consent=True)
    _, job_id, _ = make("New Role 2", "self2@x.com", md(), consent=False)
    assert "Withdraw that consent" in rec.get(f"/recruiter/applications/{aid}").text
    r = rec.post(f"/recruiter/candidates/{cid}/withdraw-other-roles", data={"back": aid}, follow_redirects=False)
    assert r.status_code == 303
    with SessionLocal() as db:
        assert not db.get(Candidate, cid).consider_other_roles
        assert db.scalar(select(AuditLog).where(AuditLog.action == "other_roles_consent_withdrawn"))
        assert all(x["a"].candidate_id != cid for x in past_applicants_who_fit(db, db.get(Job, job_id)))


def test_rollout_rescore_runs_once_and_flags_thresholds(rec):
    from app.pipeline import rollout_rescore
    _, job_id, _ = make("Rollout Job", "roll@x.com", None, skills=("Python", "PostgreSQL"))
    with SessionLocal() as db:
        db.query(AuditLog).filter_by(action="matching_rollout_rescore").delete()
        db.commit()
    assert rollout_rescore() >= 1
    assert rollout_rescore() == 0                                  # only once
    with SessionLocal() as db:
        job = db.get(Job, job_id)
        assert job.threshold_review_due and job.required_skills == ["python", "postgresql"]
        assert db.scalar(select(AuditLog).where(AuditLog.action == "matching_rollout_rescore"))
        assert db.get(Application, db.scalar(select(Application.id).where(Application.job_id == job_id))).processing_state == "done"
    assert "Check this job's thresholds" in rec.get(f"/recruiter/jobs/{job_id}").text
    form = {"job_id": str(job_id), "title": "Rollout Job", "required_skills": "python", "nice_skills": "",
            "knockouts": "", "min_years": "3", "education_level": "", "shortlist_threshold": "75",
            "reject_threshold": "35", "is_open": "on", "interview_difficulty": "medium"}
    rec.post("/recruiter/jobs/save", data=form, follow_redirects=False)
    assert "Check this job's thresholds" not in rec.get(f"/recruiter/jobs/{job_id}").text


# ---------------------------------------------------------------- review fixes (spec 012 convergence)

def test_skill_with_slash_in_key_can_be_saved_and_removed(rec):
    from app.models import CompositeSkill
    with SessionLocal() as db:
        if not db.query(CompositeSkill).filter_by(key="tcp/ip").first():
            db.add(CompositeSkill(key="tcp/ip", name="TCP/IP", alt_names=[], components=[], source="job",
                                  reviewed=False))
            db.commit()
    page = rec.get("/recruiter/skills?q=tcp").text
    assert 'name="key" value="tcp/ip"' in page and 'action="/recruiter/skills/save"' in page
    r = rec.post("/recruiter/skills/save", data={"key": "tcp/ip", "name": "TCP/IP", "alt_names": "",
                                                 "components": "routing, sockets"}, follow_redirects=False)
    assert r.status_code == 303 and "saved" in r.headers["location"]
    with SessionLocal() as db:
        c = db.query(CompositeSkill).filter_by(key="tcp/ip").one()
        assert c.components == ["routing", "sockets"] and c.reviewed
    r = rec.post("/recruiter/skills/tcp/ip", data={"name": "TCP/IP", "components": "routing"}, follow_redirects=False)
    assert "saved" in r.headers["location"]                     # the older path form works for "/" keys too
    r = rec.post("/recruiter/skills/remove", data={"key": "tcp/ip"}, follow_redirects=False)
    assert "removed" in r.headers["location"]
    with SessionLocal() as db:
        assert db.query(CompositeSkill).filter_by(key="tcp/ip").first() is None


def _apply(client, job_id, email, tick):
    form = {"name": "Repeat", "email": email, "consent": "on"}
    if tick:
        form["consider_other_roles"] = "on"
    files = {"resume": ("cv.txt", b"Python developer " * 40, "text/plain")}
    return client.post(f"/jobs/{job_id}/apply", data=form, files=files, follow_redirects=False)


def test_consent_changes_are_audited_kept_with_time_and_withdrawn_on_duplicate():
    with SessionLocal() as db:
        j = Job(title="Consent Dup", required_skills=["python"], is_open=True)
        db.add(j)
        db.commit()
        jid = j.id
    c = TestClient(app)
    _apply(c, jid, "dup@x.com", True)
    with SessionLocal() as db:
        cand = db.scalar(select(Candidate).where(Candidate.email == "dup@x.com"))
        assert cand.consider_other_roles
        assert db.scalar(select(AuditLog).where(AuditLog.action == "other_roles_consent_given",
                                                AuditLog.detail.contains(f"candidate={cand.id} ")))
    r = _apply(c, jid, "dup@x.com", False)                      # same job again, box unticked
    assert "done=dup" in r.headers["location"]
    with SessionLocal() as db:
        cand = db.scalar(select(Candidate).where(Candidate.email == "dup@x.com"))
        assert not cand.consider_other_roles and cand.consider_other_roles_at is not None
        row = db.scalar(select(AuditLog).where(AuditLog.action == "other_roles_consent_withdrawn",
                                               AuditLog.detail.contains(f"candidate={cand.id} ")))
        assert row and row.actor == "candidate" and "dup@x.com" not in row.detail


def test_careers_form_cannot_opt_in_a_candidate_who_came_by_email():
    with SessionLocal() as db:
        j = Job(title="Consent Email", required_skills=["python"], is_open=True)
        db.add(j)
        db.add(Candidate(name="Mailed", email="mailed@x.com", consent=True, consent_basis="email_implied"))
        db.commit()
        jid = j.id
    _apply(TestClient(app), jid, "mailed@x.com", True)
    with SessionLocal() as db:
        assert not db.scalar(select(Candidate).where(Candidate.email == "mailed@x.com")).consider_other_roles


def test_consent_text_names_company_and_automatic_matching():
    with SessionLocal() as db:
        j = Job(title="Consent Text", required_skills=["python"], is_open=True)
        db.add(j)
        db.commit()
        jid = j.id
    page = TestClient(app).get(f"/jobs/{jid}").text
    assert "Some applications can be declined" in page and "some applications can be declined" not in page
    assert "compared automatically" in page and "applying again without this box ticked" in page


def test_past_applicants_exclude_this_jobs_applicants_and_keyword_matches(rec):
    _, _, cid = make("Old Role 3", "both@x.com", md(), consent=True)
    _, job_id, _ = make("New Role 3", "self3@x.com", md(), consent=False)
    kw = md()
    kw["skills"][0]["via"] = "keyword"                          # an AI run that left salesforce to keywords
    make("Old Role 3", "kwvia@x.com", kw, consent=True)
    make("Old Role 3", "fit3@x.com", md(), consent=True)
    with SessionLocal() as db:
        db.add(Application(job_id=job_id, candidate_id=cid, resume_path="x.txt", resume_text="x"))
        db.commit()
        emails = [r["a"].candidate.email for r in past_applicants_who_fit(db, db.get(Job, job_id))]
    assert "fit3@x.com" in emails
    assert "both@x.com" not in emails and "kwvia@x.com" not in emails


def test_overview_keyword_hides_outcomes_and_shows_scaled_maxima(rec):
    aid, _, _ = make("Overview Job", "ov4@x.com", md(method="keyword", typ="direct"))
    with SessionLocal() as db:
        a = db.get(Application, aid)
        a.breakdown = {**a.breakdown, "max": {"required": 55.6, "nice": 11.1, "experience": 22.2, "education": 11.1,
                                               "outcomes": 0}, "not_assessed": ["outcomes", "signals"]}
        db.commit()
    page = rec.get(f"/recruiter/applications/{aid}").text
    assert "/ 55.6" in page and "<span>Outcomes</span>" not in page


def test_overview_role_reasons_every_required_skill_and_discard_reasons(rec):
    data = md()
    data["roles"].append({"title": "Ghost Role", "date_text": "2010 - 2012", "relevant": False, "skills": [],
                          "quote": "", "quote_verified": False, "months": 24})
    data["roles"].append({"title": "Undated Dev", "date_text": "", "relevant": True, "skills": ["salesforce"],
                          "quote": "q", "quote_verified": True, "dates_verified": True, "months": 0})
    data["roles"].append({"title": "Moved Dates", "date_text": "2001 - 2009", "relevant": True, "skills": [],
                          "quote": "q", "quote_verified": True, "dates_verified": False, "months": 96})
    data["skills"][0]["discard_reasons"] = ["too short to verify"]
    aid, _, _ = make("Overview Job", "ov5@x.com", data)
    page = rec.get(f"/recruiter/applications/{aid}").text
    assert "not counted: its quote was not found in the resume" in page
    assert "not counted: its dates could not be read" in page
    assert "not counted: its dates were not found in the resume" in page
    assert "<b>sql</b>" in page and "no relevant dated role shows it" in page
    assert "too short to verify" in page


def test_pipeline_view_before_skill_matching_is_not_waiting():
    from app import progress
    old = SimpleNamespace(pipeline={s: {"state": "done"} for s in progress.STAGES if s != "matching"})
    m = next(s for s in progress.stages_view(old) if s["key"] == "matching")
    assert m["state"] == "done" and "before skill matching" in m["reason"]
    running = SimpleNamespace(pipeline={"read": {"state": "running"}})
    assert next(s for s in progress.stages_view(running) if s["key"] == "matching")["state"] == "pending"


def test_rollout_is_resumable_and_marks_done_only_at_the_end(rec, monkeypatch):
    from app import pipeline
    _, job_id, _ = make("Rollout Resume", "rr@x.com", None, skills=("Python",))
    with SessionLocal() as db:
        db.query(AuditLog).filter(AuditLog.action == pipeline.ROLLOUT_DONE).delete()
        db.get(Job, job_id).is_open = True
        db.commit()
    real = pipeline.process_application

    def stop(app_id):
        raise SystemExit("the process stops part-way")
    monkeypatch.setattr(pipeline, "process_application", stop)
    with pytest.raises(SystemExit):
        pipeline.rollout_rescore()
    with SessionLocal() as db:
        assert not db.scalar(select(AuditLog).where(AuditLog.action == pipeline.ROLLOUT_DONE))
        assert not db.scalar(select(AuditLog).where(AuditLog.action == pipeline.ROLLOUT_JOB,
                                                    AuditLog.detail == f"job={job_id}"))
    monkeypatch.setattr(pipeline, "process_application", real)
    assert pipeline.rollout_rescore() >= 1                      # the next start finishes it
    with SessionLocal() as db:
        assert db.scalar(select(AuditLog).where(AuditLog.action == pipeline.ROLLOUT_DONE))
        assert db.scalar(select(AuditLog).where(AuditLog.action == pipeline.ROLLOUT_JOB,
                                                AuditLog.detail == f"job={job_id}"))
    assert pipeline.rollout_rescore() == 0


def test_rollout_has_its_own_switch(monkeypatch):
    import threading
    from app import main as m
    started = []
    monkeypatch.setattr(threading.Thread, "start", lambda self: started.append(self.name))
    monkeypatch.setenv("ATS_RESUME_ON_STARTUP", "0")
    monkeypatch.setenv("ATS_MATCHING_ROLLOUT", "1")
    m._startup_processing()
    assert started == ["resume-processing"]
    started.clear()
    monkeypatch.setenv("ATS_MATCHING_ROLLOUT", "0")
    m._startup_processing()
    assert started == []


def test_rescore_of_an_old_job_flags_thresholds(rec):
    _, job_id, _ = make("Closed Old Job", "closed@x.com", None, skills=("python",))
    with SessionLocal() as db:
        db.get(Job, job_id).is_open = False
        db.commit()
    rec.post(f"/recruiter/jobs/{job_id}/rescore", follow_redirects=False)
    with SessionLocal() as db:
        assert db.get(Job, job_id).threshold_review_due


def test_autofill_previews_new_composites_and_save_adds_them_with_edits(rec, fake_claude, monkeypatch):
    from app import job_autofill
    from app.models import CompositeSkill
    fake_claude.answers["skill_normalize"] = {"skills": [
        {"raw": "Quantum Widgetry", "existing_key": "", "new_name": "Quantum Widgetry",
         "new_alt_names": ["qw"], "new_components": ["widget tuning", "qubit care"]}]}
    monkeypatch.setattr(job_autofill, "available", lambda: True)
    monkeypatch.setattr(job_autofill, "extract_job_fields", lambda text: job_autofill.AutofillResult(
        "ok", {"title": "Widget Lead", "required_skills": ["Quantum Widgetry", "Python"]}))
    form = {"job_id": "0", "source_text": "word " * 40, "title": "", "required_skills": "", "nice_skills": "",
            "knockouts": "", "min_years": "0", "shortlist_threshold": "70", "reject_threshold": "35",
            "interview_difficulty": "medium"}
    page = rec.post("/recruiter/jobs/autofill", data=form).text
    assert "added to the library when you save" in page and 'value="widget tuning, qubit care"' in page
    with SessionLocal() as db:
        assert db.query(CompositeSkill).filter_by(key="quantum widgetry").first() is None   # nothing kept yet
    save = {**{k: v for k, v in form.items() if k != "source_text"}, "title": "Widget Lead",
            "required_skills": "quantum widgetry, python", "is_open": "on",
            "sk_key": ["quantum widgetry"], "sk_name": ["Quantum Widgetry"],
            "sk_components": ["widget tuning, qubit care, flux"], "sk_orig_name": ["Quantum Widgetry"],
            "sk_orig_components": ["widget tuning, qubit care"], "sk_proposed": ["1"], "sk_alts": ["qw"]}
    calls = len(fake_claude.calls)
    assert rec.post("/recruiter/jobs/save", data=save, follow_redirects=False).status_code == 303
    assert not any("Quantum Widgetry" in c["prompt"] for c in fake_claude.calls[calls:])   # not resolved again
    with SessionLocal() as db:
        c = db.query(CompositeSkill).filter_by(key="quantum widgetry").one()
        assert c.components == ["widget tuning", "qubit care", "flux"] and "qw" in c.alt_names
        assert db.scalar(select(AuditLog).where(AuditLog.action == "skill_library_added",
                                                AuditLog.detail == "quantum widgetry"))
        job = db.scalar(select(Job).where(Job.title == "Widget Lead"))
        assert job.required_skills == ["quantum widgetry", "python"]


def test_job_form_panel_edits_an_existing_composite(rec):
    from app.models import CompositeSkill
    with SessionLocal() as db:
        if not db.query(CompositeSkill).filter_by(key="widget ops").first():
            db.add(CompositeSkill(key="widget ops", name="Widget ops", alt_names=["wops"], components=["a"],
                                  source="job", reviewed=False))
            db.commit()
    form = {"job_id": "0", "title": "Panel Job", "required_skills": "wops", "nice_skills": "", "knockouts": "",
            "min_years": "0", "education_level": "", "shortlist_threshold": "70", "reject_threshold": "35",
            "interview_difficulty": "medium", "sk_key": ["widget ops"], "sk_name": ["Widget Operations"],
            "sk_components": ["a, b"], "sk_orig_name": ["Widget ops"], "sk_orig_components": ["a"],
            "sk_proposed": ["0"], "sk_alts": ["wops"]}
    assert rec.post("/recruiter/jobs/save", data=form, follow_redirects=False).status_code == 303
    with SessionLocal() as db:
        c = db.query(CompositeSkill).filter_by(key="widget ops").one()
        assert c.name == "Widget Operations" and c.components == ["a", "b"] and c.reviewed
        job = db.scalar(select(Job).where(Job.title == "Panel Job"))
        assert job.required_skills == ["widget ops"]
    edit = rec.get(f"/recruiter/jobs/{job.id}/edit").text
    assert 'name="sk_name" value="Widget Operations"' in edit and 'target="_blank"' in edit
