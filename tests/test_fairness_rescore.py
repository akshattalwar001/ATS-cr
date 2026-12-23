"""specs/013 FR-003, FR-004: the one-time re-score of every job withdraws overlap-only rejections."""
from sqlalchemy import delete, select

from test_screening_flow import audits, get, make_app, setup_module as _flow_setup  # noqa: F401  (sets the test DB)

from app import pipeline
from app.db import SessionLocal
from app.models import Application, AuditLog, Job, ScreeningFinding

from screening_fixtures import resume_text

OVERLAP = ["Senior Engineer, Acme  Jan 2020 - Present", "Lead Developer, Beta  Jun 2020 - Dec 2021"]
JOB = "Closed Fairness Job"


def setup_module():
    _flow_setup()
    with SessionLocal() as db:
        if not db.scalar(select(Job).where(Job.title == JOB)):
            db.add(Job(title=JOB, description="Build services.", required_skills=["python"], min_years=1,
                       is_open=False))
            db.commit()


def _rejected_for_overlap(tag, job_id=None, state="awaiting_confirmation", **fields):
    """An application as the old rule left it: rejected by screening, with an overlap finding."""
    aid = make_app(resume_text(tag, OVERLAP), run=False, job_id=job_id, status="rejected",
                   decision_source="screening", rejection_state=state, **fields)
    with SessionLocal() as db:
        db.add(ScreeningFinding(application_id=aid, kind="timeline", summary="Two full-time roles overlap",
                                evidence={"type": "overlap"}))
        db.commit()
    return aid


def _forget_runs():
    with SessionLocal() as db:
        db.execute(delete(AuditLog).where(AuditLog.action.in_([pipeline.FAIR_DONE, pipeline.FAIR_JOB])))
        db.commit()


def test_withdraws_overlap_only_rejections_once_and_leaves_decisions_alone():
    with SessionLocal() as db:
        closed = db.scalar(select(Job.id).where(Job.title == JOB))
    waiting = _rejected_for_overlap("fair1")
    on_closed_job = _rejected_for_overlap("fair2", job_id=closed)
    confirmed = _rejected_for_overlap("fair3", state="confirmed", decided_by_human=True)
    _forget_runs()

    assert pipeline.fairness_rescore() >= 3

    for aid in (waiting, on_closed_job):
        a = get(aid)
        assert a.status != "rejected" and a.rejection_state == ""
        assert "screening_rejection_withdrawn" in audits(aid)
        assert [f for f in a.findings if f.kind == "timeline"] == []
    kept = get(confirmed)
    assert kept.status == "rejected" and kept.rejection_state == "confirmed"
    with SessionLocal() as db:
        assert db.scalar(select(AuditLog.id).where(AuditLog.action == pipeline.FAIR_DONE))
    assert pipeline.fairness_rescore() == 0                    # it runs once


def test_a_restart_skips_jobs_already_done(monkeypatch):
    with SessionLocal() as db:
        ids = list(db.scalars(select(Job.id).order_by(Job.id)))
    _forget_runs()
    with SessionLocal() as db:
        for j in ids:
            db.add(AuditLog(actor="system", action=pipeline.FAIR_JOB, detail=f"job={j}"))
        db.commit()
    calls = []
    monkeypatch.setattr(pipeline, "process_application", calls.append)
    assert pipeline.fairness_rescore() == 0 and calls == []
    with SessionLocal() as db:
        assert db.scalar(select(Application.id))


def test_a_rejection_with_another_factual_finding_stays():
    aid = make_app(resume_text("fair4", ["Director of Engineering, Acme  Jan 2015 - Dec 2018",
                                         "Software Engineer, Beta  Jan 2019 - Present",
                                         "Kubernetes (30 years)"]))
    assert get(aid).status == "rejected"
    _forget_runs()
    pipeline.fairness_rescore()
    a = get(aid)
    assert a.status == "rejected" and sorted(f.kind for f in a.findings) == ["skill_history", "timeline"]
