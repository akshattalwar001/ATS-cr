"""The three recruiter screens of specs/014: candidate page, candidate list filters, Fill the form progress."""
import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/t.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/up"

import re  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.models import Application, Job  # noqa: E402

from screening_fixtures import resume_text  # noqa: E402
from test_screening_flow import (CLEAN, DROP, audits, get, make_app, outbox, recruiter,  # noqa: E402,F401
                                 setup_module as _flow_setup)

OVERLAP = ["Software Engineer, Acme  Jan 2020 - Present", "Software Engineer, Beta  Jun 2021 - Jun 2023"]


def setup_module():
    _flow_setup()


def _job(title):
    with SessionLocal() as db:
        job = Job(title=title, description="Build.", required_skills=["python", "kubernetes"], nice_skills=["docker"],
                  min_years=1)
        db.add(job)
        db.commit()
        return job.id


def _set(aid, **values):
    with SessionLocal() as db:
        a = db.get(Application, aid)
        for k, v in values.items():
            setattr(a, k, v)
        db.commit()


def _page(c, aid, tab=""):
    r = c.get(f"/recruiter/applications/{aid}" + (f"?tab={tab}" if tab else ""))
    assert r.status_code == 200
    return r.text


# ---- candidate page

def test_overview_puts_the_key_facts_before_the_detail(recruiter):
    aid = make_app(resume_text("ov", CLEAN), name="Glance Person", job_id=_job("Glance"))
    page = _page(recruiter, aid)
    for words in ["Required skills", "Missing", "kubernetes", "Relevant experience", "Needs attention", "Undecided"]:
        assert words in page, words
    # specs/015: the decision panel comes first (beside the tabs, above them on narrow screens).
    assert page.index("Your decision") < page.index("Needs attention") < page.index("Integrity screening")
    assert page.index("Integrity screening") < page.index("How the score was built")


def test_tabs_show_roles_and_skills_when_nothing_was_found(recruiter):
    aid = make_app(resume_text("clean", CLEAN), job_id=_job("Clean"))
    tl = _page(recruiter, aid, "timeline")
    assert "This check ran and found nothing" in tl and "Work history" in tl
    assert "Senior Software Engineer" in tl and "Apr 2022" in tl
    sk = _page(recruiter, aid, "skill_history")
    for skill in ["python", "kubernetes", "docker"]:
        assert f"<b>{skill}</b>" in sk, skill
    assert "Not shown in the resume" in sk


def test_overlapping_roles_are_a_neutral_note(recruiter):
    aid = make_app(resume_text("lap", OVERLAP), job_id=_job("Lap"))
    tl = _page(recruiter, aid, "timeline")
    assert "Ran alongside another role" in tl and "To verify" not in tl
    assert get(aid).findings == [] and get(aid).status != "rejected"


def test_role_titles_are_masked(recruiter):
    lines = ["Software Engineer, Zelda Quill Studio  Jan 2020 - Present"]
    aid = make_app(resume_text("mask", lines), name="Zelda Quill", job_id=_job("Mask"))
    main = _page(recruiter, aid, "timeline").split("Work history", 1)[1]
    assert "Software Engineer" in main and "Zelda" not in main and "Quill" not in main


def test_a_finding_sits_on_its_role_and_can_be_marked_checked(recruiter):
    aid = make_app(resume_text("drop", DROP))
    tl = _page(recruiter, aid, "timeline")
    history = tl.split("Work history", 1)[1]
    assert "To verify" in history and "Title level drops" in history and "Mark checked" in history
    fid = get(aid).findings[0].id
    recruiter.post(f"/recruiter/findings/{fid}/check", data={"tab": "timeline"}, follow_redirects=False)
    assert "Checked by" in _page(recruiter, aid, "timeline")
    assert "finding_checked" in audits(aid)


def test_viewing_adds_no_new_audit_entries(recruiter):
    aid = make_app(resume_text("aud", CLEAN), job_id=_job("Audit"))
    before = audits(aid)
    for tab in ["", "timeline", "skill_history"]:
        _page(recruiter, aid, tab)
    assert audits(aid) == before


# ---- candidate list

def _list(c, job_id, query=""):
    r = c.get(f"/recruiter/jobs/{job_id}?{query}")
    assert r.status_code == 200
    table = r.text.split("<tbody>", 1)[1].split("</tbody>", 1)[0]
    return r.text, re.findall(r'<span class="n">([^<]+)</span>', table)


def _data(skills, years):
    return {"method": "ai", "roles": [], "experience": {"overall_months": years * 12, "source": "roles", "per_skill": {}},
            "skills": [{"skill": s, "kind": "required", "type": t, "verified": True, "component": ""}
                       for s, t in skills.items()]}


def _three(title):
    job_id = _job(title)
    ids = {}
    for name, score, skills, years in [("High", 90, {"python": "direct", "kubernetes": "direct"}, 8),
                                       ("Mid", 60, {"python": "inferred", "kubernetes": "none"}, 3),
                                       ("Low", 30, None, 0)]:
        ids[name] = make_app("", name=name, job_id=job_id, run=False)
        _set(ids[name], score=score, match_data=_data(skills, years) if skills else None,
             auto_status="review" if name != "High" else "shortlist")
    return job_id, ids


def test_sort_and_filters_combine_with_the_status_tabs(recruiter):
    job_id, _ = _three("Filters")
    assert _list(recruiter, job_id)[1] == ["High", "Mid", "Low"]
    assert _list(recruiter, job_id, "sort=asc")[1] == ["Low", "Mid", "High"]
    assert _list(recruiter, job_id, "min_score=40&max_score=90")[1] == ["High", "Mid"]
    assert _list(recruiter, job_id, "skill=python&skill=kubernetes")[1] == ["High", "Mid"]
    assert _list(recruiter, job_id, "skill=python&skill=kubernetes&match=all")[1] == ["High"]
    page, names = _list(recruiter, job_id, "view=review&skill=python&max_score=70")
    assert names == ["Mid"] and "has python (inferred)" in page and "1 of 2 required skills" in page
    assert "Showing 1 of 2. 1 hidden" in page
    assert 'href="?view=all&amp;max_score=70&amp;skill=python"' in page and 'href="?view=review">Clear filters' in page
    assert "All <i>1</i>" in page and "Needs review <i>1</i>" in page
    assert "Skills (1 picked)" in page and '<details class="skill-dd">' in page


def test_two_sort_lists_and_no_year_filter(recruiter):
    job_id, ids = _three("Experience")
    for name in ids:
        _set(ids[name], score=70)
    _set(ids["Low"], match_data=_data({}, 5))
    assert _list(recruiter, job_id)[1] == ["High", "Low", "Mid"]                  # equal scores: most experience
    page, names = _list(recruiter, job_id, "exp=least&min_years=5")
    assert names == ["Mid", "Low", "High"]                      # the old year parameter is ignored
    assert 'name="min_years"' not in page and "Sort by score" in page and "Then by experience" in page
    assert 'href="?view=review&amp;exp=least"' in page


def test_bad_parameters_are_ignored_and_filtering_changes_nothing(recruiter):
    job_id, ids = _three("Bad")
    before = {k: (get(i).status, get(i).auto_status, audits(i)) for k, i in ids.items()}
    names = _list(recruiter, job_id, "min_score=x&max_years=-1&skill=cobol&view=nonsense&sort=up")[1]
    assert names == ["High", "Mid", "Low"]
    assert {k: (get(i).status, get(i).auto_status, audits(i)) for k, i in ids.items()} == before


# ---- Fill the form

def test_new_job_page_shows_progress_and_still_posts_to_autofill(recruiter, fake_claude):
    page = recruiter.get("/recruiter/jobs/new").text
    assert 'formaction="/recruiter/jobs/autofill"' in page and 'id="fill-status"' in page
    assert "Reading the posting" in page and "pageshow" in page
