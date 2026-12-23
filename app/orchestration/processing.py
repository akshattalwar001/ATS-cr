"""Application processing as a checkpointed LangGraph graph (specs/011, contracts/processing_graph.md).

read -> scoring -> screening -> decisions -> review -> finish, the same stages, order and writes as the
sequential pipeline it replaces. Each node opens its own DB session, reloads the application, does its
stage (progress marks, savepoints, audit rows) and commits, so a resumed node sees exactly the database an
uninterrupted run would. Graph state carries only the application id, the identity-masked text and the
scoring results handed to later nodes; the raw resume text is read from the database where it is needed.

Checkpoints are written synchronously after each node, so a run that stops (crash, restart) continues from
the first unfinished node. Only app.pipeline starts or resumes runs.
"""
from typing import TypedDict

from .. import progress, shortlisting, tracing
from ..db import SessionLocal
from ..llm import llm_score
from ..models import Application, AuditLog
from ..parser import EMAIL_RE, PHONE_RE, extract_text, mask_identity
from ..review import generate_review
from ..parser import parse_resume
from ..scoring import decide, score_from_matches
from ..screening import collect_findings, mark_checks_unsaved, store_and_decide
from . import checkpoints

MIN_WORDS = 30  # below this the extraction almost certainly failed; don't auto-reject
NODES = ("read", "matching", "scoring", "screening", "decisions", "review", "finish")
SCREENING_ORDER = ("timeline", "skill_history", "document", "duplicates", "plausibility")


class ProcessingState(TypedDict, total=False):
    app_id: int
    stop: bool              # read failed: skip straight to finish
    masked: str             # identity-masked resume text (never the raw text)
    score: float
    breakdown: dict
    knocked_out: bool


def _staged(key: str | None):
    """Run a node body inside its stage span (as the sequential pipeline did); None = no stage span."""
    def deco(fn):
        def node(state: ProcessingState) -> dict:
            stage = tracing.stages()
            if key:
                stage.enter(key)
            db = SessionLocal()
            try:
                app = db.get(Application, state["app_id"])
                if app is None:
                    return {"stop": True}
                return fn(db, app, state) or {}
            except BaseException as e:
                stage.close(e)
                raise
            finally:
                stage.close()
                db.close()
        node.__name__ = fn.__name__
        return node
    return deco


@_staged("read")
def read(db, app, state):
    progress.mark(db, app, "read", "running")
    db.commit()
    try:
        text = extract_text(app.resume_path)
    except Exception as e:
        app.auto_status = "review"
        app.explanation = f"Could not read resume ({e}). Needs manual review."
        progress.mark(db, app, "read", "failed", reason=str(e))
        progress.fail_rest(app, "Not run: the resume could not be read.")
        db.commit()
        return {"stop": True}
    app.resume_text = text
    progress.mark(db, app, "read", "done")
    db.commit()
    return {"stop": False}


@_staged("matching")
def matching(db, app, state):
    """Gate 2 (specs/012): match the masked resume to the job's composite skills, with verified quotes."""
    from .. import skill_matching
    cand = app.candidate
    progress.mark(db, app, "matching", "running")
    db.commit()
    masked = mask_identity(app.resume_text or "", cand.name, cand.email, cand.phone)
    data = skill_matching.match_application(db, app.job, masked)
    app.match_data = data
    db.add(AuditLog(actor="system", action="skills_matched", application_id=app.id,
                    detail=skill_matching.counts(data)))
    progress.mark(db, app, "matching", "done",
                  reason="Matched by keywords (AI unavailable)" if data["method"] == "keyword" else "")
    db.commit()
    return {"masked": masked}


@_staged("scoring")
def scoring(db, app, state):
    job, cand = app.job, app.candidate
    text = app.resume_text or ""
    progress.mark(db, app, "scoring", "running")
    db.commit()
    masked = state.get("masked") or mask_identity(text, cand.name, cand.email, cand.phone)
    if not app.match_data:
        # A run that never passed the matching node (e.g. resumed from a pre-012 checkpoint at "scoring"):
        # never score from an empty skill list, which would give free credit and skip knockouts (FR-012).
        from .. import skill_matching
        data = skill_matching.keyword_match(job, masked)
        app.match_data = data
        db.add(AuditLog(actor="system", action="skills_matched", application_id=app.id,
                        detail=skill_matching.counts(data)))
        progress.mark(db, app, "matching", "done", reason="Matched by keywords (matching step did not run)")
    # Constitution 3.3.0 III: the score comes from the stored, verified matches (deterministic).
    res = score_from_matches(app.match_data, job, parse_resume(masked))
    score, explanation = res["score"], res["explanation"]
    breakdown = res["breakdown"]

    if job.use_llm:
        # FR-017/FR-018: the second opinion is stored with the matches, so scoring the same stored matches
        # again gives the same score. A fresh matching run starts without it.
        stored = (app.match_data or {}).get("llm")
        llm = stored if isinstance(stored, dict) and "score" in stored else llm_score(masked, job)
        if llm:
            if stored is not llm:
                app.match_data = {**(app.match_data or {}),
                                  "llm": {"score": float(llm["score"]), "reason": str(llm.get("reason", ""))[:500]}}
            breakdown["rule_score"] = score
            breakdown["llm_score"] = llm["score"]
            score = round((score + llm["score"]) / 2, 1)
            explanation += f"; AI: {llm.get('reason', '')}"

    # parse_resume ran on masked text, so contact fields come back blank.
    # Recover them from the original text for the recruiter's reference.
    parsed = res["parsed"]
    email, phone = EMAIL_RE.search(text), PHONE_RE.search(text)
    parsed["email"] = email.group(0) if email else ""
    parsed["phone"] = phone.group(0).strip() if phone else ""

    app.parsed = parsed
    app.breakdown = breakdown
    app.score = score
    app.explanation = explanation
    app.knocked_out = res["knocked_out"]

    if parsed.get("word_count", 0) < MIN_WORDS:
        # Extraction succeeded but produced almost no text: a scanned/empty resume
        # should go to a human, never be auto-rejected on a near-zero score.
        app.auto_status = "review"
        app.explanation = (explanation + " ") if explanation else ""
        app.explanation += "Very little text extracted; needs manual review."
    else:
        app.auto_status = decide(score, res["knocked_out"], job)
    progress.mark(db, app, "scoring", "done")
    db.commit()
    return {"masked": masked, "score": score, "breakdown": breakdown, "knocked_out": res["knocked_out"]}


@_staged(None)   # the screening checks are spans of their own
def screening(db, app, state):
    # Integrity screening never blocks scoring: a failure is recorded and the score stands. The checks run
    # outside any savepoint so each one's progress can be committed as it finishes; the findings are then
    # stored, and the rejection rule applied, inside a savepoint. The rules look at the application as it is
    # now, so a person's decision made while a run was stopped is respected (FR-027).
    text, masked = app.resume_text or "", state["masked"]
    order = SCREENING_ORDER

    def on_check(key, st, count, reason):
        progress.mark(db, app, key, st, count=count or None, reason=reason)
        nxt = order.index(key) + 1
        if nxt < len(order):
            progress.mark(db, app, order[nxt], "running")
        db.commit()

    progress.mark(db, app, "timeline", "running")
    db.commit()
    collected = False
    try:
        findings, status = collect_findings(db, app, text, masked, on_check)
        collected = True
        with db.begin_nested():
            store_and_decide(db, app, findings, status, text, MIN_WORDS)
    except Exception as e:
        app.screening_status = "error"
        if collected:
            # The checks ran but their findings were not saved: do not let a flagged check read as Passed.
            mark_checks_unsaved(app, "Ran, but the results could not be saved.")
            progress.fail_rest(app, "Results could not be saved.", only=order)
            for key in order:
                if (app.pipeline or {}).get(key, {}).get("state") in ("done", "flagged"):
                    progress.mark(db, app, key, "failed", reason="Results could not be saved.")
        progress.fail_rest(app, "Not run: screening stopped.", only=order)
        db.add(AuditLog(actor="system", action="screening_error", application_id=app.id, detail=str(e)[:300]))
    db.commit()


@_staged("decisions")
def decisions(db, app, state):
    # Automatic shortlisting (constitution II): runs after screening so a rejection always wins.
    progress.mark(db, app, "decisions", "running")
    db.commit()
    try:
        with db.begin_nested():
            shortlisting.apply(db, app, app.job, MIN_WORDS)
    except Exception as e:
        db.add(AuditLog(actor="system", action="shortlist_error", application_id=app.id, detail=str(e)[:300]))
    if app.decision_source == "screening" and app.rejection_state == "awaiting_confirmation":
        progress.mark(db, app, "decisions", "flagged", reason="Rejected automatically")
    elif app.shortlist_state == "auto":
        progress.mark(db, app, "decisions", "flagged", reason="Shortlisted automatically")
    else:
        progress.mark(db, app, "decisions", "done", reason="No automatic decision")
    progress.mark(db, app, "done", "running")
    db.commit()


@_staged("review")
def review(db, app, state):
    score = state["score"]
    app.ai_review = generate_review(state["masked"], app.job, score, state["breakdown"], app.explanation)
    db.add(AuditLog(actor="system", action="scored", application_id=app.id,
                    detail=f"score={score} auto={app.auto_status}"))
    progress.mark(db, app, "done", "done")
    db.commit()


def finish(state: ProcessingState) -> dict:
    with SessionLocal() as db:
        app = db.get(Application, state["app_id"])
        if app is not None:
            app.processing_state = "done"
            db.commit()
    return {}


def _after_read(state: ProcessingState) -> str:
    return "finish" if state.get("stop") else "matching"


def build():
    """Compile the graph with the current checkpoint saver."""
    from langgraph.graph import END, START, StateGraph
    g = StateGraph(ProcessingState)
    for name, fn in (("read", read), ("matching", matching), ("scoring", scoring), ("screening", screening), ("decisions", decisions),
                     ("review", review), ("finish", finish)):
        g.add_node(name, fn)
    g.add_edge(START, "read")
    g.add_conditional_edges("read", _after_read, {"finish": "finish", "matching": "matching"})
    g.add_edge("matching", "scoring")
    g.add_edge("scoring", "screening")
    g.add_edge("screening", "decisions")
    g.add_edge("decisions", "review")
    g.add_edge("review", "finish")
    g.add_edge("finish", END)
    return g.compile(checkpointer=checkpoints.saver())


def next_node(app_id: int) -> str | None:
    """The node an unfinished run would continue at, or None if there is no usable checkpoint.

    Raises if the checkpoint exists but cannot be read (the caller restarts the run)."""
    snap = build().get_state(checkpoints.config(app_id))
    if not snap or not snap.values or not snap.next:
        return None
    return snap.next[0]


def start(app_id: int) -> None:
    build().invoke({"app_id": app_id}, checkpoints.config(app_id), durability="sync")
    checkpoints.delete(app_id)


def resume(app_id: int) -> None:
    build().invoke(None, checkpoints.config(app_id), durability="sync")
    checkpoints.delete(app_id)
