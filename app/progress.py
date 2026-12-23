"""Display state for the processing pipeline: which stage each application is at.

Progress is only ever shown to recruiters. It never feeds a decision. `mark` swallows its own errors, so a
failure to record progress can never block scoring (constitution Principle IV). It does not commit: the
caller (pipeline.process_application) commits at stage boundaries so other requests can see the state.
"""
from datetime import datetime, timezone

# Per-application stages, in display order. The screening sub-steps match screening.base.CHECKS.
STAGES = ("read", "matching", "scoring", "timeline", "skill_history", "document", "duplicates", "plausibility",
          "decisions", "done")
STAGE_LABELS = {
    "read": "Read and organise", "matching": "Skill matching", "scoring": "ATS scoring", "timeline": "Timeline",
    "skill_history": "Skill history", "document": "Document", "duplicates": "Duplicates",
    "plausibility": "AI notes", "decisions": "Automatic decisions", "done": "Done",
}
STATES = ("pending", "running", "done", "flagged", "failed")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def init(app) -> None:
    """Reset every stage to pending (a new application, or a re-score)."""
    try:
        app.pipeline = {s: {"state": "pending"} for s in STAGES}
    except Exception:
        pass


def mark(db, app, stage: str, state: str, count: int | None = None, reason: str = "") -> None:
    """Record one stage's state. Never raises, never commits."""
    try:
        if stage not in STAGES or state not in STATES:
            return
        data = dict(app.pipeline or {})
        entry = {"state": state, "at": _now()}
        if count is not None:
            entry["count"] = count
        if reason:
            entry["reason"] = reason[:160]
        data[stage] = entry
        app.pipeline = data  # reassign so the JSON column is seen as changed
    except Exception:
        pass


def fail_rest(app, reason: str, only=None) -> None:
    """Mark every stage that is still pending or running (optionally only those in `only`) as failed.

    Used when the work stops early, so the view never shows a stage as waiting forever. Never raises.
    """
    try:
        data = dict(app.pipeline or {})
        for s in STAGES:
            if only is not None and s not in only:
                continue
            if (data.get(s) or {}).get("state", "pending") in ("pending", "running"):
                data[s] = {"state": "failed", "at": _now(), "reason": reason[:160]}
        app.pipeline = data
    except Exception:
        pass


def finished(app) -> bool:
    """True when no stage is pending or running."""
    p = app.pipeline or {}
    if not p:
        return True  # older applications have no recorded pipeline: nothing to show
    return all(v.get("state") not in ("pending", "running") for v in p.values())


def stages_view(app) -> list[dict]:
    """Stages in display order with labels, for templates and JSON."""
    p = dict(app.pipeline or {})
    if p and "matching" not in p and finished(app):
        # Processed before skill matching existed (specs/012): the stage did not run, it is not waiting.
        p["matching"] = {"state": "done", "reason": "Not run: processed before skill matching"}
    return [{"key": s, "label": STAGE_LABELS[s], "state": (p.get(s) or {}).get("state", "pending"),
             "count": (p.get(s) or {}).get("count"), "reason": (p.get(s) or {}).get("reason", "")}
            for s in STAGES]
