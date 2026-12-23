"""Resume integrity screening, run right after scoring.

Five factual checks (timeline, skill history, hidden text, duplicates, shared contact) and one
AI plausibility note. A serious finding (`base.is_serious`) rejects the application automatically
when its job has `auto_reject` on; the rejection is marked as automated, audited, and a recruiter can
confirm or overturn it. Every other finding is a note to check and never rejects.
See specs/001-resume-integrity-screening and specs/016-fair-auto-rejection.
"""
from datetime import date, datetime, timezone

from .. import tracing
from ..models import Application, AuditLog, ScreeningFinding
from . import document, duplicates, plausibility, skill_history, timeline
from .base import (CHECK_ORDER, CHECK_STATUS_LABELS, CHECKS, FACTUAL_KINDS, Finding, ScreeningResult,  # noqa: F401
                   check_for_kind)


def _audit(db, action, app_id, detail=""):
    db.add(AuditLog(actor="screening", action=action, application_id=app_id, detail=detail))


NO_BASIS = "no serious findings remain"
SETTING_OFF = "automatic rejection is off for this job"


def allows_rejection(app: Application) -> bool:
    """The setting of the job this application belongs to (specs/016 FR-005 to FR-007)."""
    return bool(app.job and app.job.auto_reject)


def is_waiting(app: Application) -> bool:
    """Rejected by screening, and no person has confirmed, overturned or decided it."""
    return (app.decision_source == "screening" and app.rejection_state == "awaiting_confirmation"
            and not app.decided_by_human)


def apply_rejection_rule(db, app: Application, serious_kinds: list, word_count: int, min_words: int,
                         details: str = "") -> bool:
    """Reject `app` automatically when the rule allows it. Returns True if it did (or already was)."""
    if app.decided_by_human or app.screening_locked:
        return False
    # Near-empty text usually means extraction failed, so it goes to a person, never to reject. The one
    # exception is hidden text: a file that is nearly all hidden keywords is the evasion, not a failure.
    if word_count < min_words and "hidden_text" not in serious_kinds:
        return False
    if not serious_kinds:
        return False
    if app.decision_source == "screening" and app.rejection_state in ("awaiting_confirmation", "confirmed"):
        return True  # already rejected by an earlier run
    if not allows_rejection(app):
        return False
    if app.shortlist_state == "auto":  # rejection wins over an unconfirmed automatic shortlist
        app.shortlist_state = "withdrawn"
        _audit(db, "shortlist_withdrawn", app.id, "rejected by integrity screening")
    app.status = "rejected"
    app.auto_status = "reject"
    app.decision_source = "screening"
    app.rejection_state = "awaiting_confirmation"
    app.auto_rejected_at = datetime.now(timezone.utc)
    _audit(db, "screening_rejected", app.id,
           ("findings=" + ",".join(sorted(set(serious_kinds)))
            + ((" | " + details) if details else ""))[:500])
    return True


def withdraw(db, app: Application, reason: str) -> None:
    """Return a waiting rejection to undecided. The caller checks `is_waiting` and sets the suggestion."""
    app.status, app.decision_source, app.rejection_state = "new", "", ""
    app.auto_rejected_at = None
    _audit(db, "screening_rejection_withdrawn", app.id, reason)


def _store(db, app: Application, findings: list) -> list:
    """Replace this application's findings, keeping checked ones that are found again."""
    wanted = {f.fingerprint(): f for f in findings}
    kept = set()
    for row in list(app.findings):
        if row.state == "checked" and row.fingerprint in wanted:
            kept.add(row.fingerprint)
        else:
            app.findings.remove(row)
    for fp, f in wanted.items():
        if fp in kept:
            continue
        app.findings.append(ScreeningFinding(
            kind=f.kind, factual=f.factual, summary=f.summary, evidence=f.evidence,
            fingerprint=fp, related_application_id=f.related_application_id))
    return findings


def _mirror(db, app: Application, f: Finding, min_words: int):
    """Add the same finding to the other application in a pair, and run the rejection rule on it."""
    other = db.get(Application, f.related_application_id)
    if other is None:
        return
    mirror = Finding(kind=f.kind, summary=f.summary.replace(f"#{other.id}", f"#{app.id}"),
                     evidence=dict(f.evidence), related_application_id=app.id)
    fp = mirror.fingerprint()
    if not any(r.fingerprint == fp for r in other.findings):
        other.findings.append(ScreeningFinding(
            kind=mirror.kind, factual=True, summary=mirror.summary, evidence=mirror.evidence,
            fingerprint=fp, related_application_id=app.id))
    kinds = [r.kind for r in other.findings if r.serious]
    details = "; ".join(f"{r.kind}: {r.summary}" for r in other.findings if r.serious)
    apply_rejection_rule(db, other, kinds, len((other.resume_text or "").split()), min_words, details)


def _record(app: Application, key: str, status: str, flagged: int = 0, reason: str = "") -> None:
    """Store one check's result on the application (display state; never read by a decision)."""
    data = dict(app.screening_checks or {})
    data[key] = {"status": status, "flagged": flagged, "reason": reason[:160],
                 "ran_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    app.screening_checks = data  # reassign so the JSON column is seen as changed


def collect_findings(db, app: Application, text: str, masked: str, on_check=None):
    """See _collect. Wraps it so an open check span is always closed, even if something raises."""
    checks = tracing.check_spans()   # one span per check (specs/006)
    try:
        return _collect(db, app, text, masked, on_check, checks)
    except BaseException as e:
        checks.close(e)
        raise
    finally:
        checks.close()


def _collect(db, app: Application, text: str, masked: str, on_check, checks):
    """Run the five checks one after another and record each one's result. Returns (findings, status).

    Writes only display and bookkeeping fields (`screening_checks`, `doc_meta`, `shingles`, `person_key`);
    findings are stored and decisions made later by `store_and_decide`. `on_check(key, state, count, reason)`
    is called as each check finishes so a caller can show progress and commit.

    A check that raises is recorded as failed and the others still run; the run is then `partial`. Only when
    every check fails does the exception propagate (the pipeline sets `screening_status = "error"`).
    """
    app.person_key = duplicates.person_key(app.candidate.email)
    app.screening_checks = {}
    status = "ok"
    today = date.today()
    by_check: dict[str, list[Finding]] = {}

    def finish(key: str, found: list, *, state: str | None = None, reason: str = "") -> None:
        by_check[key] = found
        tracing.set_check_flagged(len(found))
        st = state or ("flagged" if found else "passed")
        _record(app, key, st, len(found), reason)
        if on_check:
            on_check(key, {"passed": "done", "not_run": "done", "failed": "failed"}.get(st, st), len(found), reason)

    failures: list[Exception] = []

    def fail(key: str, exc: Exception) -> None:
        nonlocal status
        status = "partial"
        failures.append(exc)
        tracing.mark_error(exc)
        finish(key, [], state="failed", reason=f"{type(exc).__name__}: {exc}")

    checks.enter("timeline")
    try:
        finish("timeline", timeline.find_issues(text, today))
    except Exception as e:
        fail("timeline", e)
    checks.enter("skill_history")
    try:
        finish("skill_history", skill_history.find_issues(text, today))
    except Exception as e:
        fail("skill_history", e)

    checks.enter("document")
    if app.resume_path.lower().endswith((".txt", ".md")):
        app.doc_meta = {}
        finish("document", [], state="not_run", reason="Plain-text file: there is no hidden text to find.")
    else:
        try:
            report = document.inspect(app.resume_path)
            app.doc_meta = report.meta
            finish("document", list(report.hidden))
        except Exception as e:
            app.doc_meta = {}
            fail("document", e)

    checks.enter("duplicates")
    try:
        hashes = duplicates.shingle_hashes(masked)
        app.shingles = hashes
        finish("duplicates", duplicates.find(db, app, hashes) + duplicates.shared_contacts(db, app))
    except Exception as e:
        fail("duplicates", e)

    checks.enter("plausibility")
    try:
        notes = plausibility.plausibility_notes(masked, app.job.title)
        if not notes and not plausibility.available():
            finish("plausibility", [], state="not_run", reason="AI notes are off: no AI key is set.")
        else:
            finish("plausibility", notes)
    except Exception as e:
        fail("plausibility", e)

    checks.close()
    if failures and not any(c.get("status") in ("passed", "flagged") for c in app.screening_checks.values()):
        raise failures[0]

    # Keep the order the findings have always been stored in.
    findings = (by_check["document"] + by_check["timeline"] + by_check["skill_history"]
                + by_check["duplicates"] + by_check["plausibility"])
    return findings, status


def mark_checks_unsaved(app: Application, reason: str) -> None:
    """Turn every recorded passed/flagged check into failed (its findings were not stored). Never raises."""
    try:
        data = dict(app.screening_checks or {})
        for key, rec in data.items():
            if isinstance(rec, dict) and rec.get("status") in ("passed", "flagged"):
                data[key] = {**rec, "status": "failed", "reason": reason[:160]}
        app.screening_checks = data
    except Exception:
        pass


def store_and_decide(db, app: Application, findings: list, status: str, text: str, min_words: int = 30) -> ScreeningResult:
    """Store the findings, mirror duplicate pairs, apply the rejection rule. Does not commit."""
    word_count = len(text.split())
    if word_count < min_words:
        status = "skipped"
    details = "; ".join(f"{f.kind}: {f.summary}" for f in findings if f.serious)

    _store(db, app, findings)
    for f in findings:
        if f.kind in ("duplicate", "shared_contact") and f.related_application_id:
            _mirror(db, app, f, min_words)

    serious_kinds = [f.kind for f in findings if f.serious]
    if is_waiting(app) and not (serious_kinds and allows_rejection(app)):
        withdraw(db, app, SETTING_OFF if serious_kinds else NO_BASIS)      # specs/016 FR-009
        rejected = False
    else:
        rejected = apply_rejection_rule(db, app, serious_kinds, word_count, min_words, details)

    app.screened_at = datetime.now(timezone.utc)
    app.screening_status = status
    _audit(db, "screening_run", app.id,
           f"status={status} findings={len(findings)} serious={len(serious_kinds)}")
    return ScreeningResult(findings=findings, rejected=rejected, status=status)


def run_screening(db, app: Application, text: str, masked: str, min_words: int = 30, on_check=None) -> ScreeningResult:
    """Run every check, store the findings, and apply the rejection rule. Does not commit."""
    findings, status = collect_findings(db, app, text, masked, on_check)
    return store_and_decide(db, app, findings, status, text, min_words)


def checks_summary(app: Application) -> dict:
    """What the recruiter sees for screening: one row per check plus the overall outcome.

    A check shows Passed only if it ran. Stored results are merged with the live findings, so marking an item as
    checked lowers the open count and a mirror finding added later still shows. Applications screened before
    per-check results were recorded show Not recorded (never Passed).
    """
    stored = app.screening_checks or {}
    live: dict[str, list[int]] = {}
    for f in app.findings:
        c = live.setdefault(check_for_kind(f.kind), [0, 0, 0])
        c[0] += 1
        c[2] += f.serious
        if f.state == "open":
            c[1] += 1
    screened = app.screened_at is not None
    rows = []
    for key in CHECK_ORDER:
        meta, rec = CHECKS[key], stored.get(key)
        flagged, open_, serious = live.get(key, [0, 0, 0])
        reason = ""
        ran_at = ""
        if rec:
            status = rec.get("status", "")
            reason = rec.get("reason", "")
            ran_at = rec.get("ran_at", "")
            if status in ("passed", "flagged"):
                status = "flagged" if flagged else "passed"
        elif not screened:
            status = "pending"
        else:
            status = "flagged" if flagged else "not_recorded"
        rows.append({"key": key, "label": meta["label"], "explain": meta["explain"], "factual": meta["factual"],
                     "status": status, "status_label": CHECK_STATUS_LABELS[status], "flagged": flagged, "serious": serious,
                     "open": open_, "reason": reason, "ran_at": ran_at})
    open_total = sum(r["open"] for r in rows)
    if app.decision_source == "screening" and app.rejection_state in ("awaiting_confirmation", "confirmed"):
        outcome = "rejected"
    elif not screened:
        outcome = "error" if app.screening_status == "error" else "pending"
    elif app.screening_status == "error":
        outcome = "error"
    elif open_total:
        outcome = "items_to_verify"
    else:
        outcome = "clear"
    labels = {"rejected": "Rejected automatically", "pending": "Screening not finished",
              "error": "Screening could not run", "items_to_verify": "Items to verify", "clear": "Clear"}
    return {"rows": rows, "outcome": outcome, "outcome_label": labels[outcome], "open_total": open_total}
