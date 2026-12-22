from .db import SessionLocal
from .models import Application, AuditLog
from .parser import extract_text, mask_identity, EMAIL_RE, PHONE_RE
from .scoring import rule_score, decide
from .llm import llm_score
from .review import generate_review
from . import ai_calls, progress, shortlisting, tracing
from .screening import collect_findings, mark_checks_unsaved, store_and_decide

MIN_WORDS = 30  # below this the extraction almost certainly failed; don't auto-reject


def process_application(app_id: int) -> None:
    with ai_calls.for_application(app_id), tracing.application_span(app_id):  # specs/005 and 006
        try:
            _process(app_id)
        except Exception as e:
            _record_crash(app_id, e)
            raise


def _record_crash(app_id: int, exc: Exception) -> None:
    """After an unexpected failure, mark every unfinished stage as failed so no page waits forever.

    Uses a fresh session, because the failed one may hold a broken transaction. Never raises.
    """
    try:
        with SessionLocal() as db:
            app = db.get(Application, app_id)
            if app is None:
                return
            progress.fail_rest(app, f"Stopped: {type(exc).__name__}. A person needs to review this application.")
            db.add(AuditLog(actor="system", action="pipeline_error", application_id=app_id, detail=str(exc)[:300]))
            db.commit()
    except Exception:
        pass


def _process(app_id: int) -> None:
    """Score and screen one application.

    Progress is recorded on `Application.pipeline` and committed at stage boundaries (and after each screening
    check) so the recruiter's pipeline view shows real state. Each stage's output is valid on its own, so a
    partial commit is safe. Progress writes never block the work (see app/progress.py).
    """
    db = SessionLocal()
    stage = tracing.stages()   # one span per stage, opened where progress is recorded
    try:
        app = db.get(Application, app_id)
        if app is None:
            return
        job, cand = app.job, app.candidate
        progress.init(app)
        tid, sid = tracing.current_ids()   # the root span is current here (specs/007 recruiter feedback)
        if tid:
            app.trace_id, app.trace_span_id = tid, sid
        stage.enter("read")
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
            return
        app.resume_text = text
        progress.mark(db, app, "read", "done")
        stage.enter("scoring")
        progress.mark(db, app, "scoring", "running")
        db.commit()
        masked = mask_identity(text, cand.name, cand.email, cand.phone)
        res = rule_score(masked, job)
        score, explanation = res["score"], res["explanation"]
        breakdown = res["breakdown"]

        if job.use_llm:
            llm = llm_score(masked, job)
            if llm:
                breakdown["rule_score"] = score
                breakdown["llm_score"] = llm["score"]
                score = round((score + llm["score"]) / 2, 1)
                explanation += f"; AI: {llm['reason']}"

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
        stage.close()   # the screening checks are spans of their own

        # Integrity screening never blocks scoring: a failure is recorded and the score stands. The checks run
        # outside any savepoint so each one's progress can be committed as it finishes; the findings are then
        # stored, and the rejection rule applied, inside a savepoint as before.
        order = ("timeline", "skill_history", "document", "duplicates", "plausibility")

        def on_check(key, state, count, reason):
            progress.mark(db, app, key, state, count=count or None, reason=reason)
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
            db.add(AuditLog(actor="system", action="screening_error", application_id=app.id,
                            detail=str(e)[:300]))
        db.commit()

        # Automatic shortlisting (constitution II): runs after screening so a rejection always wins.
        stage.enter("decisions")
        progress.mark(db, app, "decisions", "running")
        db.commit()
        try:
            with db.begin_nested():
                shortlisting.apply(db, app, job, MIN_WORDS)
        except Exception as e:
            db.add(AuditLog(actor="system", action="shortlist_error", application_id=app.id,
                            detail=str(e)[:300]))
        if app.decision_source == "screening" and app.rejection_state == "awaiting_confirmation":
            progress.mark(db, app, "decisions", "flagged", reason="Rejected automatically")
        elif app.shortlist_state == "auto":
            progress.mark(db, app, "decisions", "flagged", reason="Shortlisted automatically")
        else:
            progress.mark(db, app, "decisions", "done", reason="No automatic decision")
        progress.mark(db, app, "done", "running")
        db.commit()

        stage.enter("review")
        app.ai_review = generate_review(masked, job, score, breakdown, app.explanation)
        db.add(AuditLog(actor="system", action="scored", application_id=app.id,
                        detail=f"score={score} auto={app.auto_status}"))
        progress.mark(db, app, "done", "done")
        db.commit()
    except BaseException as e:
        stage.close(e)
        raise
    finally:
        stage.close()
        db.close()
