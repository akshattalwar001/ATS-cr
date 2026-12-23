"""Per-check screening results (specs/003-ats-v1-product-scope, US3): a check shows Passed only if it ran."""
import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/t.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/up"

from app.screening import checks_summary, document, duplicates, plausibility, skill_history, timeline  # noqa: E402

from screening_fixtures import make_pdf, resume_text  # noqa: E402
from test_screening_flow import CLEAN, REJECT, audits, get, make_app, setup_module as _flow_setup  # noqa: E402


def setup_module():
    _flow_setup()


def _rows(aid):
    return {r["key"]: r for r in checks_summary(get(aid))["rows"]}


def test_clean_resume_records_every_check(monkeypatch):
    aid = make_app(resume_text("chk1", CLEAN))
    a = get(aid)
    assert set(a.screening_checks) == {"timeline", "skill_history", "document", "duplicates", "plausibility"}
    rows = _rows(aid)
    assert [rows[k]["status"] for k in ("timeline", "skill_history", "duplicates")] == ["passed"] * 3
    assert rows["document"]["status"] == "not_run" and "Plain-text" in rows["document"]["reason"]
    assert rows["plausibility"]["status"] == "not_run"  # no AI key in tests
    assert checks_summary(a)["outcome"] == "clear"


def test_a_finding_marks_its_check_flagged():
    aid = make_app(resume_text("chk2", REJECT))
    rows = _rows(aid)
    assert rows["timeline"]["status"] == "flagged" and rows["timeline"]["flagged"] == 1
    assert rows["skill_history"]["status"] == "flagged" and rows["skill_history"]["serious"] == 1
    assert rows["timeline"]["serious"] == 0
    assert checks_summary(get(aid))["outcome"] == "rejected"


def test_hidden_text_marks_the_document_check_flagged(tmp_path):
    p = tmp_path / "hidden.pdf"
    make_pdf(p, ["Pat Example"] + [f"line {i} python developer experience" for i in range(30)],
             hidden=[("hire me expert in everything keyword stuffing", "white")])
    aid = make_app(path=p, ext=".pdf")
    assert _rows(aid)["document"]["status"] == "flagged"


def test_a_failing_document_check_is_failed_not_passed(tmp_path, monkeypatch):
    p = tmp_path / "ok.pdf"
    make_pdf(p, ["Pat Example"] + [f"line {i} python developer experience" for i in range(30)])

    real, calls = document.inspect, []

    def boom(path):  # the first call is the text extraction; the second is the document check
        calls.append(path)
        if len(calls) == 1:
            return real(path)
        raise RuntimeError("cannot open")
    monkeypatch.setattr(document, "inspect", boom)
    aid = make_app(path=p, ext=".pdf")
    a, rows = get(aid), _rows(aid)
    assert rows["document"]["status"] == "failed" and "cannot open" in rows["document"]["reason"]
    assert rows["document"]["status_label"] == "Could not run"
    assert a.screening_status == "partial"


def test_an_ai_outage_fails_only_the_ai_notes_check(monkeypatch):
    def down(masked, title):
        raise plausibility.PlausibilityUnavailable("down")
    monkeypatch.setattr(plausibility, "plausibility_notes", down)
    aid = make_app(resume_text("chk3", REJECT))
    rows = _rows(aid)
    assert rows["plausibility"]["status"] == "failed"
    assert rows["timeline"]["status"] == "flagged"  # the factual checks still ran and still reject
    assert get(aid).status == "rejected"


def test_a_crashing_factual_check_is_failed_and_the_rest_still_run(monkeypatch):
    def boom(text, today=None):
        raise RuntimeError("check broke")
    monkeypatch.setattr(timeline, "find_issues", boom)
    aid = make_app(resume_text("chk4", REJECT))
    rows, a = _rows(aid), get(aid)
    assert rows["skill_history"]["status"] == "flagged"
    assert rows["timeline"]["status"] == "failed" and "check broke" in rows["timeline"]["reason"]
    assert rows["document"]["status"] == "not_run" and rows["duplicates"]["status"] == "passed"
    # The checks that did run still decide: the skill history finding rejects, and the score stands.
    assert a.screening_status == "partial" and a.status == "rejected" and a.score is not None


def test_every_check_failing_is_an_error(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("all broke")
    for mod, fn in ((timeline, "find_issues"), (skill_history, "find_issues"), (duplicates, "shingle_hashes"),
                    (plausibility, "plausibility_notes")):
        monkeypatch.setattr(mod, fn, boom)
    aid = make_app(resume_text("chk4b", REJECT))  # a .txt file: the document check is "not run", not failed
    a = get(aid)
    assert a.status == "new" and a.score is not None and "screening_error" in audits(aid)


def test_rejection_behaviour_is_unchanged_by_recording():
    aid = make_app(resume_text("chk5", REJECT))
    a = get(aid)
    assert (a.status, a.decision_source, a.rejection_state) == ("rejected", "screening", "awaiting_confirmation")
    assert "screening_rejected" in audits(aid)
