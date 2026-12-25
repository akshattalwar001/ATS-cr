"""Live pipeline and background mailbox fetch (specs/003-ats-v1-product-scope, US7). Mail is stubbed: no network."""
import os
import tempfile
from datetime import datetime, timedelta, timezone

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/t.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/up"

import pytest  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app import email_intake, graph_client, progress, runs  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models import Application, AuditLog, ProcessingRun  # noqa: E402

from screening_fixtures import resume_text  # noqa: E402
from test_screening_flow import (CLEAN, REJECT, JOB_TITLE, get, make_app, recruiter,  # noqa: E402,F401
                                 setup_module as _flow_setup)


def setup_module():
    _flow_setup()


def _fake_mailbox(monkeypatch, messages, attachments):
    monkeypatch.setattr(graph_client, "iter_unread_pages",
                        lambda n: iter([messages[i:i + 50] for i in range(0, min(len(messages), n), 50)]))
    monkeypatch.setattr(graph_client, "download_attachments", lambda mid: attachments.get(mid, []))
    monkeypatch.setattr(graph_client, "mark_read", lambda mid: None)


def _msg(mid, subject, sender, has=True):
    return {"id": mid, "subject": subject, "from_email": sender, "from_name": "Sam Sender",
            "received": "2026-01-01T00:00:00Z", "has_attachments": has}


def _att(tag, roles):
    return [{"name": "cv.txt", "bytes": resume_text(tag, roles).encode()}]


def test_new_application_has_a_pipeline_that_ends_done():
    a = get(make_app(resume_text("pr1", CLEAN)))
    assert a.pipeline["read"]["state"] == "done" and a.pipeline["scoring"]["state"] == "done"
    assert a.pipeline["done"]["state"] == "done" and progress.finished(a)
    assert a.pipeline["decisions"]["state"] in ("done", "flagged")


def test_a_rejected_application_shows_the_flagged_stage_and_decision():
    a = get(make_app(resume_text("pr2", REJECT)))
    assert a.pipeline["timeline"]["state"] == "flagged" and a.pipeline["timeline"]["count"] == 1
    assert a.pipeline["decisions"]["state"] == "flagged"


def test_application_pipeline_route(recruiter):
    aid = make_app(resume_text("pr3", CLEAN))
    d = recruiter.get(f"/recruiter/applications/{aid}/pipeline").json()
    assert d["finished"] is True and list(d["stages"]) == list(progress.STAGES)
    assert recruiter.get("/recruiter/applications/99999/pipeline").status_code == 404


def test_unfinished_application_shows_the_strip(recruiter):
    aid = make_app(resume_text("pr4", CLEAN), run=False)
    with SessionLocal() as db:
        a = db.get(Application, aid)
        progress.init(a)
        progress.mark(db, a, "read", "done")
        progress.mark(db, a, "scoring", "running")
        db.commit()
    page = recruiter.get(f"/recruiter/applications/{aid}").text
    assert "Still being processed" in page and "ATS scoring" in page and "pl-strip" in page
    assert "Still being processed" not in recruiter.get(f"/recruiter/applications/{make_app(resume_text('pr5', CLEAN))}").text


def test_fetch_starts_a_run_and_redirects_to_it(recruiter, monkeypatch):
    _fake_mailbox(monkeypatch, [], {})
    r = recruiter.post("/recruiter/fetch-email", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/recruiter/runs/")
    rid = int(r.headers["location"].rsplit("/", 1)[1])
    s = recruiter.get(f"/recruiter/runs/{rid}/status").json()
    assert s["status"] == "done" and s["tally"] == {} and s["retrieve"]["found"] == 0
    assert "run_started" in [x.action for x in _audits()]
    assert "All open jobs, up to 10: no new applicants in the mailbox." in recruiter.get(f"/recruiter/runs/{rid}").text


def _audits():
    with SessionLocal() as db:
        return db.scalars(select(AuditLog).order_by(AuditLog.id)).all()   # PostgreSQL has no order of its own


def test_run_processes_each_message_and_tallies(recruiter, monkeypatch):
    subj = f"Application: {JOB_TITLE}"
    msgs = [_msg("run-a", subj, "run.a@example.com"),
            _msg("run-b", subj, "run.b@example.com"),
            _msg("run-c", "Totally unrelated xyzzy", "run.c@example.com"),
            _msg("run-d", subj, "run.d@example.com", has=False)]
    _fake_mailbox(monkeypatch, msgs, {"run-a": _att("ra", CLEAN), "run-b": _att("rb", REJECT),
                                     "run-c": _att("rc", CLEAN)})
    r = recruiter.post("/recruiter/fetch-email", follow_redirects=False)
    rid = int(r.headers["location"].rsplit("/", 1)[1])
    s = recruiter.get(f"/recruiter/runs/{rid}/status").json()
    assert s["status"] == "done"
    assert s["tally"] == {"ingested": 2, "no_job_match": 1, "no_resume": 1}
    by = {i["message_id"]: i for i in s["items"]}
    assert by["run-a"]["screening"] == "clear" and by["run-a"]["decision"] == "new"
    assert by["run-b"]["screening"] == "rejected" and by["run-b"]["decision"] == "rejected"
    tl = by["run-b"]["stages"]["timeline"]
    assert (tl["state"], tl["count"]) == ("flagged", 1)
    assert "run-c" not in by  # no job match: counted, not listed (specs/009 FR-010)
    assert by["run-d"]["outcome"] == "no_resume"
    assert s["progress"]["steps_done"] == s["progress"]["steps_total"] and s["progress"]["resumes_total"] == 3
    # Counts and states only: no finding details in the status JSON.
    assert "title level" not in str(s).lower() and "evidence" not in str(s)
    page = recruiter.get(f"/recruiter/runs/{rid}").text
    assert "All open jobs, up to 10: 2 new, 1 no resume, 1 no job match." in page and "ATS scoring" in page and "Open" in page
    # The applications are linked to the run and the usual audit entries exist.
    with SessionLocal() as db:
        linked = db.scalars(select(Application).where(Application.processing_run_id == rid)).all()
    assert len(linked) == 2
    assert "email_fetched" in [x.action for x in _audits()]


def test_a_mailbox_failure_marks_the_run_failed_and_audits(recruiter, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("mailbox unreachable")
    monkeypatch.setattr(graph_client, "iter_unread_pages", boom)
    r = recruiter.post("/recruiter/fetch-email", follow_redirects=False)
    rid = int(r.headers["location"].rsplit("/", 1)[1])
    s = recruiter.get(f"/recruiter/runs/{rid}/status").json()
    assert s["status"] == "failed" and "mailbox unreachable" in s["retrieve"]["error"]
    assert "Could not reach the mailbox" in recruiter.get(f"/recruiter/runs/{rid}").text
    assert "email_fetch_failed" in [x.action for x in _audits()]


def test_a_running_run_is_reused_and_a_stalled_one_is_not(recruiter, monkeypatch):
    _fake_mailbox(monkeypatch, [], {})
    with SessionLocal() as db:
        for r in db.scalars(select(ProcessingRun)).all():
            db.delete(r)
        run = ProcessingRun(status="running", started_by="x", retrieve={}, items=[], tally={})
        db.add(run)
        db.commit()
        rid = run.id
    r = recruiter.post("/recruiter/fetch-email", follow_redirects=False)
    assert r.headers["location"] == f"/recruiter/runs/{rid}"
    assert recruiter.get(f"/recruiter/runs/{rid}/status").json()["status"] == "running"
    with SessionLocal() as db:
        db.get(ProcessingRun, rid).updated_at = datetime.now(timezone.utc) - timedelta(minutes=11)
        db.commit()
    assert recruiter.get(f"/recruiter/runs/{rid}/status").json()["status"] == "stalled"  # computed on read
    with SessionLocal() as db:
        assert db.get(ProcessingRun, rid).status == "running"  # never stored
    r = recruiter.post("/recruiter/fetch-email", follow_redirects=False)
    assert r.headers["location"] != f"/recruiter/runs/{rid}"


def test_run_routes_need_login_and_404_when_unknown(recruiter):
    from fastapi.testclient import TestClient
    from app.main import app
    anon = TestClient(app)
    assert anon.get("/recruiter/runs/1/status", follow_redirects=False).status_code == 303
    assert recruiter.get("/recruiter/runs/999999/status").status_code == 404
    assert recruiter.get("/recruiter/runs/999999").status_code == 404


def test_partial_page_is_just_the_body(recruiter, monkeypatch):
    _fake_mailbox(monkeypatch, [], {})
    r = recruiter.post("/recruiter/fetch-email", follow_redirects=False)
    html = recruiter.get(r.headers["location"] + "?partial=1").text
    assert 'id="run-body"' in html and "<html" not in html


def test_a_failing_progress_callback_never_stops_intake(monkeypatch):
    _fake_mailbox(monkeypatch, [_msg("cb-1", f"Application: {JOB_TITLE}", "cb.one@example.com")],
                  {"cb-1": _att("cb", CLEAN)})

    def bad(*a, **k):
        raise RuntimeError("display broke")
    results = email_intake.poll_mailbox(on_retrieved=bad, on_created=bad, on_result=bad)
    assert [r["status"] for r in results] == ["ingested"]


def test_a_failed_stage_shows_its_reason_as_visible_text(recruiter, monkeypatch):
    from app.screening import skill_history

    def boom(text, today=None):
        raise RuntimeError("history broke")
    monkeypatch.setattr(skill_history, "find_issues", boom)
    aid = make_app(resume_text("pr9", CLEAN))
    with SessionLocal() as db:  # show the strip, which only appears while processing is unfinished
        a = db.get(Application, aid)
        p = dict(a.pipeline)
        p["done"] = {"state": "running"}
        a.pipeline = p
        db.commit()
    page = recruiter.get(f"/recruiter/applications/{aid}").text
    assert 'class="pl-reason"' in page and "history broke" in page


def test_one_failed_attachment_download_does_not_stop_the_batch(recruiter, monkeypatch):
    subj = f"Application: {JOB_TITLE}"
    msgs = [_msg("dl-a", subj, "dl.a@example.com"), _msg("dl-b", subj, "dl.b@example.com"),
            _msg("dl-c", subj, "dl.c@example.com")]
    _fake_mailbox(monkeypatch, msgs, {"dl-a": _att("dla", CLEAN), "dl-c": _att("dlc", CLEAN)})

    def download(mid):
        if mid == "dl-b":
            raise RuntimeError("503 Service Unavailable")
        return {"dl-a": _att("dla", CLEAN), "dl-c": _att("dlc", CLEAN)}[mid]
    monkeypatch.setattr(graph_client, "download_attachments", download)
    r = recruiter.post("/recruiter/fetch-email", follow_redirects=False)
    s = recruiter.get(r.headers["location"] + "/status").json()
    assert s["status"] == "done"
    assert s["tally"] == {"ingested": 2, "error": 1}
    by = {i["message_id"]: i for i in s["items"]}
    assert by["dl-b"]["outcome"] == "error" and "503" in by["dl-b"]["reason"]


# ---------- specs/009: fetch panel, validation, summary line and audit ----------
from app.models import Job  # noqa: E402


def _open_job(title, is_open=True):
    with SessionLocal() as db:
        j = Job(title=title, required_skills=["python"], min_years=1, is_open=is_open)
        db.add(j)
        db.commit()
        return j.id


def test_dashboard_shows_the_fetch_panel_with_open_jobs_only(recruiter):
    _open_job("Panel Visible Geologist")
    _open_job("Panel Closed Geologist", is_open=False)
    page = recruiter.get("/recruiter").text
    assert 'class="fetch-panel"' in page and "All open jobs" in page and 'name="limit"' in page
    assert "Panel Visible Geologist" in page.split('class="fetch-panel"')[1].split("</details>")[0]
    assert "Panel Closed Geologist" not in page.split('class="fetch-panel"')[1].split("</details>")[0]


@pytest.mark.parametrize("form,code", [
    ({"job": "999999", "limit": "10"}, "job_closed"), ({"job": "abc", "limit": "10"}, "job_closed"),
    ({"job": "all", "limit": "0"}, "bad_limit"), ({"job": "all", "limit": "-1"}, "bad_limit"),
    ({"job": "all", "limit": "101"}, "bad_limit"), ({"job": "all", "limit": "abc"}, "bad_limit"),
])
def test_bad_fetch_requests_are_refused_before_the_mailbox(recruiter, monkeypatch, form, code):
    def boom(*a, **k):
        raise AssertionError("mailbox must not be touched")
    monkeypatch.setattr(graph_client, "iter_unread_pages", boom)
    before = len([x for x in _audits() if x.action == "run_started"])
    r = recruiter.post("/recruiter/fetch-email", data=form, follow_redirects=False)
    assert r.headers["location"] == f"/recruiter?fetch_error={code}"
    assert len([x for x in _audits() if x.action == "run_started"]) == before  # refused starts are not audited
    page = recruiter.get(r.headers["location"]).text
    assert '<details class="fetch-panel" open>' in page


def test_a_closed_job_is_refused(recruiter, monkeypatch):
    _fake_mailbox(monkeypatch, [], {})
    jid = _open_job("Refused Closed Potter", is_open=False)
    r = recruiter.post("/recruiter/fetch-email", data={"job": str(jid), "limit": "5"}, follow_redirects=False)
    assert r.headers["location"] == "/recruiter?fetch_error=job_closed"
    assert "That job is no longer open" in recruiter.get(r.headers["location"]).text


def test_fetch_for_one_job_records_job_and_limit(recruiter, monkeypatch):
    jid = _open_job("Recorded Kiln Operator")
    msgs = [_msg("rk-1", "Recorded Kiln Operator", "rk1@example.com"),
            _msg("rk-2", f"Application: {JOB_TITLE}", "rk2@example.com")]
    _fake_mailbox(monkeypatch, msgs, {"rk-1": _att("rk1", CLEAN), "rk-2": _att("rk2", CLEAN)})
    r = recruiter.post("/recruiter/fetch-email", data={"job": str(jid), "limit": "4"}, follow_redirects=False)
    s = recruiter.get(r.headers["location"] + "/status").json()
    assert s["retrieve"]["job_id"] == jid and s["retrieve"]["limit"] == 4
    assert s["tally"] == {"ingested": 1, "other_job": 1}
    assert [i["message_id"] for i in s["items"]] == ["rk-1"]
    page = recruiter.get(r.headers["location"]).text
    assert "Recorded Kiln Operator, up to 4: 1 new. Left unread: 1 for other jobs." in page
    started = [x for x in _audits() if x.action == "run_started"][-1]
    assert started.detail == f"mailbox job={jid} limit=4"
    fetched = [x for x in _audits() if x.action == "email_fetched"][-1]
    assert "other_job=1" in fetched.detail and "scanned=2" in fetched.detail and "ceiling_hit=False" in fetched.detail


def _run(tally, **retrieve):
    return ProcessingRun(status="done", tally=tally, retrieve={"job_title": "Kiln Operator", "limit": 10, **retrieve})


def test_summary_line_wording():
    assert runs.summary_line(_run({"ingested": 3, "duplicate": 1, "other_job": 4})) == \
        "Kiln Operator, up to 10: 3 new, 1 duplicate. Left unread: 4 for other jobs."
    assert runs.summary_line(_run({"ingested": 10, "left_at_limit": 2})) == \
        "Kiln Operator, up to 10: 10 new. Left unread: 2 after reaching the limit."
    assert runs.summary_line(_run({"no_job_match": 2}, ceiling_hit=True, scanned=500)) == \
        "Kiln Operator, up to 10: 2 no job match. Stopped after checking 500 emails; fetch again for more."
    assert runs.summary_line(_run({})) == "Kiln Operator, up to 10: no new applicants in the mailbox."
    assert runs.summary_line(_run({"other_job": 3})) == "Kiln Operator, up to 10: 0 new. Left unread: 3 for other jobs."


def test_close_match_is_shown_on_the_run_and_candidate_pages(recruiter, monkeypatch):
    jid = _open_job("Lighthouse Cartographer")
    _fake_mailbox(monkeypatch, [_msg("lc-1", "Lighthouse Cartographr", "lc1@example.com")],
                  {"lc-1": _att("lc1", CLEAN)})
    r = recruiter.post("/recruiter/fetch-email", data={"job": str(jid), "limit": "1"}, follow_redirects=False)
    s = recruiter.get(r.headers["location"] + "/status").json()
    item = s["items"][0]
    assert item["match"] == "close"
    assert "close match" in recruiter.get(r.headers["location"]).text
    page = recruiter.get(f"/recruiter/applications/{item['application_id']}").text
    assert "Matched by close subject" in page and "Lighthouse Cartographr" in page
