"""Candidate profile: tab shell, scorecard and per-check tabs (specs/003-ats-v1-product-scope, US2 and US3)."""
import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/t.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/up"

import pytest  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.models import Application  # noqa: E402

from screening_fixtures import resume_text  # noqa: E402
from test_screening_flow import (CLEAN, DROP, REJECT, audits, get, make_app, outbox, recruiter,  # noqa: E402,F401
                                 setup_module as _flow_setup)

TABS = ["overview", "resume", "timeline", "skill_history", "document", "duplicates", "plausibility", "interview"]


def setup_module():
    _flow_setup()


def _page(c, aid, tab=""):
    return c.get(f"/recruiter/applications/{aid}" + (f"?tab={tab}" if tab else ""))


def test_default_tab_is_overview_and_every_tab_opens(recruiter):
    aid = make_app(resume_text("tab1", CLEAN), name="Tab One")
    for t in TABS:
        r = _page(recruiter, aid, t)
        assert r.status_code == 200, t
        # The header (name, job, score and decision) is on every tab.
        assert "Tab One" in r.text and "Score " in r.text and "Undecided" in r.text, t
    assert 'aria-current="page"' in _page(recruiter, aid).text
    assert "Integrity screening" in _page(recruiter, aid).text  # overview has the scorecard


def test_unknown_tab_falls_back_to_overview(recruiter):
    aid = make_app(resume_text("tab2", CLEAN))
    r = _page(recruiter, aid, "nonsense")
    assert r.status_code == 200 and "Integrity screening" in r.text


def test_interview_tab_without_interviews(recruiter):
    aid = make_app(resume_text("tab3", CLEAN))
    assert "No interview yet" in _page(recruiter, aid, "interview").text


def test_actions_redirect_back_to_the_same_tab(recruiter):
    aid = make_app(resume_text("tab4", REJECT))  # rejected by screening, awaiting confirmation
    r = recruiter.post(f"/recruiter/applications/{aid}/screening/confirm", data={"tab": "document"},
                       follow_redirects=False)
    assert r.status_code == 303 and "tab=document" in r.headers["location"] and "notice=" in r.headers["location"]
    aid2 = make_app(resume_text("tab5", REJECT))
    r = recruiter.post(f"/recruiter/applications/{aid2}/screening/overturn", data={"tab": "resume", "status": "hold"},
                       follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].endswith("?tab=resume")
    r = recruiter.post(f"/recruiter/applications/{aid2}/screening/overturn", data={"status": "hold"},
                       follow_redirects=False)
    assert r.status_code in (303, 409)  # already overturned: 409; never a crash


def test_scorecard_has_one_line_per_check_with_links(recruiter):
    aid = make_app(resume_text("sc1", REJECT))
    page = _page(recruiter, aid).text
    for key in ["timeline", "skill_history", "document", "duplicates", "plausibility"]:
        assert f"/recruiter/applications/{aid}?tab={key}" in page, key
    assert "Rejected automatically" in page and "1 flagged" in page


def test_clean_candidate_shows_clear_and_every_check_says_it_found_nothing(recruiter):
    aid = make_app(resume_text("sc2", CLEAN))
    page = _page(recruiter, aid).text
    assert "Clear" in page and "Items to verify" not in page
    for key in ["timeline", "skill_history", "duplicates"]:
        assert "This check ran and found nothing" in _page(recruiter, aid, key).text, key


def test_timeline_tab_lists_the_roles_and_marking_checked_lowers_the_count(recruiter):
    aid = make_app(resume_text("sc3", DROP))
    tl = _page(recruiter, aid, "timeline").text
    assert "Title level drops" in tl and "Director of Engineering" in tl and "Software Engineer" in tl
    assert "<i title=\"open items\">1</i>" in _page(recruiter, aid, "overview").text.replace("\n", "")
    fid = get(aid).findings[0].id
    recruiter.post(f"/recruiter/findings/{fid}/check", data={"note": "ok", "tab": "timeline"}, follow_redirects=False)
    assert "<i title=\"open items\">1</i>" not in _page(recruiter, aid, "overview").text.replace("\n", "")
    assert "finding_checked" in audits(aid)


def test_older_application_shows_not_recorded_never_passed(recruiter):
    aid = make_app(resume_text("sc4", CLEAN))
    with SessionLocal() as db:  # simulate an application screened before per-check results existed
        a = db.get(Application, aid)
        a.screening_checks = {}
        db.commit()
    page = _page(recruiter, aid).text
    assert "Not recorded" in page and "Passed" not in page
    assert "not shown as passed" in _page(recruiter, aid, "timeline").text


def test_application_not_yet_screened_shows_pending(recruiter):
    aid = make_app(resume_text("sc5", CLEAN), run=False)
    page = _page(recruiter, aid).text
    assert "Screening not finished" in page and "Pending" in page
    assert "Screening has not finished" in _page(recruiter, aid, "timeline").text


def test_ai_notes_tab_is_labelled_a_prompt_not_a_fact(recruiter):
    aid = make_app(resume_text("sc6", CLEAN))
    t = _page(recruiter, aid, "plausibility").text
    assert "A prompt for a person, not a fact" in t
    assert "Not run" in t and "AI notes are off" in t  # no AI key in tests


def test_rejection_banner_links_to_the_checks_behind_it(recruiter):
    aid = make_app(resume_text("sc7", REJECT))
    assert f'href="?tab=timeline"' in _page(recruiter, aid).text


@pytest.mark.parametrize("tab", ["timeline", "skill_history", "document", "duplicates", "plausibility"])
def test_check_tabs_never_expose_findings_to_candidates(tab):
    from fastapi.testclient import TestClient
    from app.main import app
    anon = TestClient(app)
    aid = make_app(resume_text("sc8", REJECT))
    r = anon.get(f"/recruiter/applications/{aid}?tab={tab}", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/recruiter/login"


def test_resume_tab_shows_formatted_sections_and_original_view(recruiter):
    from resume_fixtures import TYPICAL
    aid = make_app(TYPICAL, name="Jordan Sample")
    page = _page(recruiter, aid, "resume").text
    assert "Work experience" in page and "Senior Software Engineer" in page and "Jan 2019 - Present" in page
    assert page.index("Work experience") < page.index("Education") < page.index("Skills")
    orig = recruiter.get(f"/recruiter/applications/{aid}?tab=resume&view=original").text
    assert "PROFESSIONAL SUMMARY" in orig  # the extracted text exactly as read
    assert audits(aid).count("resume_viewed") == 2


def test_resume_tab_with_no_text_says_so(recruiter):
    aid = make_app("", run=False)
    assert "No text could be read" in _page(recruiter, aid, "resume").text
