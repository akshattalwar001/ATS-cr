"""Resume integrity screening, run right after scoring.

Five factual checks (timeline, skill history, hidden text, duplicates, shared contact) and one
AI plausibility note. Any factual finding rejects the application automatically; the rejection
is marked as automated, audited, and a recruiter can confirm or overturn it. Plausibility notes
never reject. See specs/001-resume-integrity-screening.
"""
from datetime import date, datetime, timezone

from ..models import Application, AuditLog, ScreeningFinding
from . import document, duplicates, plausibility, skill_history, timeline
from .base import FACTUAL_KINDS, Finding, ScreeningResult  # noqa: F401


def _audit(db, action, app_id, detail=""):
    db.add(AuditLog(actor="screening", action=action, application_id=app_id, detail=detail))


def apply_rejection_rule(db, app: Application, factual_kinds: list, word_count: int, min_words: int,
                         details: str = "") -> bool:
    """Reject `app` automatically when the rule allows it. Returns True if it did (or already was)."""
    if app.decided_by_human or app.screening_locked:
        return False
    # Near-empty text usually means extraction failed, so it goes to a person, never to reject. The one
    # exception is hidden text: a file that is nearly all hidden keywords is the evasion, not a failure.
    if word_count < min_words and "hidden_text" not in factual_kinds:
        return False
    if not factual_kinds:
        return False
    if app.decision_source == "screening" and app.rejection_state in ("awaiting_confirmation", "confirmed"):
        return True  # already rejected by an earlier run
    if app.shortlist_state == "auto":  # rejection wins over an unconfirmed automatic shortlist
        app.shortlist_state = "withdrawn"
        _audit(db, "shortlist_withdrawn", app.id, "rejected by integrity screening")
    app.status = "rejected"
    app.auto_status = "reject"
    app.decision_source = "screening"
    app.rejection_state = "awaiting_confirmation"
    app.auto_rejected_at = datetime.now(timezone.utc)
    _audit(db, "screening_rejected", app.id,
           ("findings=" + ",".join(sorted(set(factual_kinds)))
            + ((" | " + details) if details else ""))[:500])
    return True


def _withdraw_if_basis_gone(db, app: Application):
    """A rescore removed every factual finding behind a still-unconfirmed automated rejection."""
    if app.decision_source == "screening" and app.rejection_state == "awaiting_confirmation":
        app.status, app.decision_source, app.rejection_state = "new", "", ""
        app.auto_rejected_at = None
        _audit(db, "screening_rejection_withdrawn", app.id, "no factual findings remain")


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
    kinds = [r.kind for r in other.findings if r.factual]
    apply_rejection_rule(db, other, kinds, len((other.resume_text or "").split()), min_words, mirror.summary)


def run_screening(db, app: Application, text: str, masked: str, min_words: int = 30) -> ScreeningResult:
    """Run every check, store the findings, and apply the rejection rule. Does not commit."""
    app.person_key = duplicates.person_key(app.candidate.email)
    status = "ok"
    findings: list[Finding] = []

    try:
        report = document.inspect(app.resume_path)
        app.doc_meta = report.meta
        findings += report.hidden
    except Exception:
        app.doc_meta = {}

    today = date.today()
    findings += timeline.find_issues(text, today)
    findings += skill_history.find_issues(text, today)

    hashes = duplicates.shingle_hashes(masked)
    app.shingles = hashes
    findings += duplicates.find(db, app, hashes)
    findings += duplicates.shared_contacts(db, app)

    try:
        findings += plausibility.plausibility_notes(masked, app.job.title)
    except Exception:
        status = "partial"

    word_count = len(text.split())
    if word_count < min_words:
        status = "skipped"
    details = "; ".join(f"{f.kind}: {f.summary}" for f in findings if f.factual)

    _store(db, app, findings)
    for f in findings:
        if f.kind in ("duplicate", "shared_contact") and f.related_application_id:
            _mirror(db, app, f, min_words)

    factual_kinds = [f.kind for f in findings if f.factual]
    rejected = apply_rejection_rule(db, app, factual_kinds, word_count, min_words, details)
    if not factual_kinds and not rejected:
        _withdraw_if_basis_gone(db, app)

    app.screened_at = datetime.now(timezone.utc)
    app.screening_status = status
    _audit(db, "screening_run", app.id,
           f"status={status} findings={len(findings)} factual={len(factual_kinds)}")
    return ScreeningResult(findings=findings, rejected=rejected, status=status)
