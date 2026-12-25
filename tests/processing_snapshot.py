"""Snapshot of what processing produces for the demo data, with Claude stubbed (specs/011 SC-002, SC-006).

Run as a separate process, because seeding wipes its database:

    python tests/processing_snapshot.py <out.json>

DATABASE_URL and UPLOAD_DIR must point at throwaway locations. The output is keyed by candidate email and
holds every decision-relevant field plus the audit actions, so two runs (before and after a change to the
orchestration) can be compared field by field. Timestamps are left out. `seconds` is the processing time.
"""
import json
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _stub_claude():
    from app import claude_client

    def text(step, prompt, **kw):
        return f"{step} note ({len(prompt)} chars)"

    def structured(step, prompt, schema, **kw):
        if step == "plausibility":
            notes = [{"quote": "Senior Engineer", "reason": "Scale looks large."}] if "Overlap Demo" in prompt else []
            return schema.model_validate({"notes": notes})
        if step == "llm_score":
            return schema.model_validate({"score": 60, "reason": "stub"})
        raise claude_client.ClaudeError("not stubbed", "skipped")

    claude_client.available = lambda: True
    claude_client.text = text
    claude_client.structured = structured


def snapshot() -> dict:
    _stub_claude()
    from app.db_update import run_steps
    run_steps(os.environ["DATABASE_URL"])      # seeding needs an up-to-date database
    # The recorded results include automatic shortlists, so this run opens the fairness lock and switches it on.
    from sqlalchemy import event
    from app import fairness_gate, shortlisting
    from app.models import Job
    fairness_gate.check = lambda: fairness_gate.Lock("open")
    shortlisting.matched_by_ai = lambda app: True
    event.listen(Job, "init", lambda target, args, kwargs: kwargs.setdefault("auto_shortlist", True))
    import seed
    from app.db import SessionLocal
    from app.models import Application, AuditLog
    from sqlalchemy import select
    random.seed(7)
    t0 = time.perf_counter()
    seed.main()
    seconds = time.perf_counter() - t0
    out = {}
    with SessionLocal() as db:
        for a in db.scalars(select(Application).order_by(Application.id)):
            actions = sorted(db.scalars(select(AuditLog.action).where(AuditLog.application_id == a.id)))
            out[a.candidate.email] = {
                "score": a.score, "breakdown": a.breakdown, "explanation": a.explanation,
                "auto_status": a.auto_status, "status": a.status, "knocked_out": a.knocked_out,
                "decision_source": a.decision_source, "rejection_state": a.rejection_state,
                "shortlist_state": a.shortlist_state, "screening_status": a.screening_status,
                "findings": sorted(f.kind for f in a.findings) if hasattr(a, "findings") else None,
                "pipeline": {k: v.get("state") for k, v in (a.pipeline or {}).items()},
                "ai_review": a.ai_review, "audit": actions,
            }
    return {"applications": out, "seconds": round(seconds, 2)}


if __name__ == "__main__":
    result = snapshot()
    with open(sys.argv[1], "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1, sort_keys=True, default=str)
    print(f"{len(result['applications'])} applications in {result['seconds']}s")
