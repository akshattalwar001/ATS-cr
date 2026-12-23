"""Shared helpers for sets that run synthetic resumes through the product's scoring code."""
from __future__ import annotations

from types import SimpleNamespace

JOB_DEFAULTS = {"knockouts": [], "shortlist_threshold": 70.0, "reject_threshold": 35.0, "use_llm": False,
                "auto_shortlist": True, "auto_reject": True, "location": "Remote", "is_open": True, "interview_difficulty": "medium"}


def job_ns(job: dict) -> SimpleNamespace:
    return SimpleNamespace(**{**JOB_DEFAULTS, **job})


def masked_text(case) -> str:
    """Mask exactly as pipeline.process_application does (constitution Principle I)."""
    from app.parser import mask_identity
    c = case.input["candidate"]
    return mask_identity(case.input["resume_text"], c["name"], c["email"], c["phone"])


def run_pipeline(job: dict, candidate: dict, resume_text: str | None = None, resume_file: str | None = None,
                 use_llm: bool = False, keep: bool = False) -> dict:
    """Run one resume through `pipeline.process_application` in the isolated database.

    Creates a job, candidate and application, runs the real pipeline synchronously, reads back what it decided,
    then deletes the application (unless `keep`) so later cases are not compared with it by the duplicates check.
    Only ever call this after `evals.isolation.isolate()`.
    """
    import uuid
    from pathlib import Path

    from app.db import SessionLocal
    from app.models import Application, Candidate, Job
    from app.pipeline import process_application
    from evals.isolation import workdir

    path = resume_file
    if path is None:
        path = str(workdir() / "uploads" / f"{uuid.uuid4().hex}.txt")
        Path(path).write_text(resume_text or "", encoding="utf-8")
    with SessionLocal() as db:
        j = Job(**{k: v for k, v in {**JOB_DEFAULTS, **job, "use_llm": use_llm}.items()
                   if k in Job.__table__.columns.keys()})
        c = Candidate(name=candidate["name"], email=candidate["email"], phone=candidate.get("phone", ""), consent=True)
        db.add_all([j, c])
        db.flush()
        a = Application(job_id=j.id, candidate_id=c.id, resume_path=path)
        db.add(a)
        db.commit()
        app_id, job_id, cand_id = a.id, j.id, c.id
    process_application(app_id)
    with SessionLocal() as db:
        a = db.get(Application, app_id)
        out = {"application_id": app_id, "score": a.score, "auto_status": a.auto_status, "status": a.status,
               "decision_source": a.decision_source, "shortlist_state": a.shortlist_state,
               "rejection_state": a.rejection_state, "screening_status": a.screening_status,
               "llm_score": (a.breakdown or {}).get("llm_score"),
               "findings": [{"kind": f.kind, "factual": f.factual} for f in a.findings]}
        if not keep:
            db.delete(a)
            db.delete(db.get(Job, job_id))
            db.delete(db.get(Candidate, cand_id))
            db.commit()
    return out


def cleanup(app_ids: list[int]) -> None:
    """Delete applications kept by run_pipeline(keep=True), with their job and candidate."""
    from app.db import SessionLocal
    from app.models import Application
    with SessionLocal() as db:
        for aid in app_ids:
            a = db.get(Application, aid)
            if a is None:
                continue
            job, cand = a.job, a.candidate
            db.delete(a)
            db.flush()
            db.delete(job)
            db.delete(cand)
        db.commit()
