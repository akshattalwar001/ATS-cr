"""The recruiter screens' view models (specs/014). Pure: plain objects, no database, no AI."""
from datetime import date
from types import SimpleNamespace as NS

from starlette.datastructures import QueryParams

from app.candidate_view import Filters, apply_filters, facts, parse_filters, skill_history, timeline

TODAY = date(2026, 12, 1)
RESUME = """Jane Roe
jane@example.com

Experience
Senior Engineer, Acme  Jan 2022 - Present
Engineer, Jane Roe Consulting  Mar 2021 - Jun 2022
Junior Engineer, Initech  Jan 2019 - Jun 2020
"""


def job(required=("python", "sql"), nice=("docker",)):
    return NS(required_skills=list(required), nice_skills=list(nice))


def match(skill, kind="required", type="direct", verified=True):
    return {"skill": skill, "kind": kind, "type": type, "verified": verified, "component": ""}


def md(skills, months=48, source="roles", per_skill=None, roles=(), method="ai"):
    return {"method": method, "skills": skills, "roles": list(roles),
            "experience": {"overall_months": months, "source": source, "per_skill": per_skill or {}}}


def app(id=1, score=70.0, match_data=None, text=RESUME, j=None):
    return NS(id=id, score=score, match_data=match_data, resume_text=text, job=j or job(),
              candidate=NS(name="Jane Roe", email="jane@example.com", phone=""))


def finding(kind="timeline", evidence=None, summary="Something to check"):
    return NS(id=9, kind=kind, evidence=evidence or {}, summary=summary, state="open")


# ---- facts

def test_inferred_counts_as_having_the_skill_and_unverified_does_not():
    f = facts(app(match_data=md([match("python", type="inferred"), match("sql", verified=False),
                                 match("docker", "nice", "none")])))
    assert f["matched"] == {"python": "inferred"}
    assert (f["required_matched"], f["required_total"], f["required_missing"]) == (1, 2, ["sql"])
    assert f["years"] == 4.0


def test_keyword_matches_count():
    f = facts(app(match_data=md([match("python"), match("sql")], method="keyword")))
    assert f["required_matched"] == 2


def test_without_match_data_years_come_from_the_resume_and_skills_are_unknown():
    f = facts(app(match_data=None))
    assert not f["has_skill_data"] and f["years"] and f["years_source"] == "resume"


def test_no_dated_roles_and_no_stated_years_is_unknown_not_zero():
    assert facts(app(match_data=md([], months=0, source="stated")))["years"] is None
    assert facts(app(match_data=md([], months=0, source="roles")))["years"] == 0


# ---- timeline

def test_timeline_orders_newest_first_with_gaps_and_neutral_overlaps():
    t = timeline(app(), [], TODAY)
    rows = t["rows"]
    assert [r["start"] for r in rows] == ["Jan 2022", "Mar 2021", "Jan 2019"]
    assert rows[0]["end"] == "Present" and rows[0]["duration"] == "5 yrs"
    assert rows[0]["overlaps"] and rows[1]["overlaps"] and not rows[2]["overlaps"]
    assert rows[1]["gap_before"] == "8 mo" and not rows[0]["gap_before"]
    assert not any(r["flagged"] or r["findings"] for r in rows) and not t["findings"]


def test_timeline_titles_are_masked():
    titles = " ".join(r["title"] for r in timeline(app(), [], TODAY)["rows"])
    assert "Jane" not in titles and "Roe" not in titles and "Acme" in titles


def test_year_only_roles_show_approximate_length_and_only_clear_gaps():
    text = "Experience\nAnalyst, Acme 2021 - 2023\nIntern, Initech 2017 - 2018\n"
    rows = timeline(app(text=text), [], TODAY)["rows"]
    assert rows[0]["duration"] == "about 2 yrs" and rows[0]["gap_before"] == "about 2 yrs"


def test_findings_sit_on_their_roles_and_unmatched_ones_are_kept():
    on = finding(evidence={"roles": [{"start": "Jan 2019", "end": "Jun 2020"}]}, summary="Jane Roe: title drops")
    off = finding(evidence={"roles": [{"start": "Jan 1990", "end": "Feb 1991"}]})
    t = timeline(app(), [on, off], TODAY)
    row = t["rows"][2]
    assert row["flagged"] and row["findings"][0]["f"] is on and "Jane" not in row["findings"][0]["summary"]
    assert [x["f"] for x in t["findings"]] == [off]


def test_stored_roles_add_skills_merge_by_dates_and_extra_ones_are_added():
    roles = [{"title": "Senior Engineer", "start": [2022, 1], "end": None, "skills": ["python"],
              "dates_verified": True},
             {"title": "Side project", "start": [2018, 1], "end": [2018, 6], "skills": ["sql"],
              "dates_verified": False}]
    rows = timeline(app(match_data=md([], roles=roles)), [], TODAY)["rows"]
    assert len(rows) == 4 and rows[0]["skills"] == ["python"]
    assert rows[-1]["title"] == "Side project" and not rows[-1]["confirmed"]


def test_a_date_label_is_replaced_by_the_stored_job_title():
    text = "Experience\nData Analyst at Acme\nDuration: Jan 2020 - Jun 2021\n"
    roles = [{"title": "Data Analyst", "start": [2020, 1], "end": [2021, 6], "dates_verified": True}]
    rows = timeline(app(text=text, match_data=md([], roles=roles)), [], TODAY)["rows"]
    assert [r["title"] for r in rows] == ["Data Analyst"]


def test_stored_entries_without_any_date_are_left_out():
    roles = [{"title": "Chess bot", "date_text": "", "start": None, "end": None},
             {"title": "Intern", "date_text": "Aug to Oct 2018", "start": None, "end": None}]
    titles = [r["title"] for r in timeline(app(match_data=md([], roles=roles)), [], TODAY)["rows"]]
    assert "Chess bot" not in titles and titles[-1] == "Intern"


def test_keyword_roles_do_not_claim_skills():
    roles = [{"title": "Senior Engineer", "start": [2022, 1], "end": None, "skills": ["python"]}]
    rows = timeline(app(match_data=md([], roles=roles, method="keyword")), [], TODAY)["rows"]
    assert rows[0]["skills"] == []


def test_no_dated_roles_gives_the_stated_years():
    t = timeline(app(text="Summary\n7 years of experience with Python."), [], TODAY)
    assert t["rows"] == [] and t["stated_years"] == 7


# ---- skill history

def test_skill_history_lists_every_job_skill_with_time_and_roles():
    roles = [{"title": "Senior Engineer", "start": [2022, 1], "end": None, "skills": ["python"]}]
    data = md([match("python"), match("sql", type="none")], roles=roles,
              per_skill={"python": {"months": 30, "last_used": [2026, 12], "recency": 1.0}})
    rows = {r["skill"]: r for r in skill_history(app(match_data=data), [], TODAY)["rows"]}
    assert list(rows) == ["python", "sql", "docker"]
    assert rows["python"]["years"] == 2.5 and rows["python"]["last_used"] == "Dec 2026"
    assert [r["title"] for r in rows["python"]["roles"]] == ["Senior Engineer Acme"]
    assert rows["sql"]["type"] == "none" and rows["sql"]["years"] is None and rows["sql"]["assessed"]
    assert not rows["docker"]["assessed"] and rows["docker"]["kind"] == "nice"


def test_skill_findings_go_on_their_skill_or_above_the_list():
    tool = finding("skill_history", {"type": "tool_age", "tool": "docker"})
    total = finding("skill_history", {"type": "total_years"})
    s = skill_history(app(match_data=md([])), [tool, total], TODAY)
    assert [x["f"] for x in s["rows"][2]["findings"]] == [tool]
    assert [x["f"] for x in s["findings"]] == [total]


# ---- filters

def test_parse_drops_bad_values():
    q = QueryParams("sort=sideways&min_score=80&max_score=20&min_years=2&max_years=5&skill=python&skill=cobol"
                    "&match=most")
    assert parse_filters(q, job()) == Filters(skills=["python"])


def _set():
    apps = [app(1, 90, md([match("python"), match("sql")], months=72)),
            app(2, 60, md([match("python", type="inferred")], months=24)),
            app(3, 40, None, text=""), app(4, None, md([], months=0, source="stated"))]
    return apps, {a.id: facts(a) for a in apps}


def _ids(filters):
    apps, f = _set()
    kept, hidden = apply_filters(apps, filters, f)
    return [a.id for a in kept], hidden


def test_sort_both_ways_keeps_unscored_last():
    assert _ids(Filters()) == ([1, 2, 3, 4], 0)
    assert _ids(Filters(sort="asc")) == ([3, 2, 1, 4], 0)


def test_score_range_includes_its_ends():
    assert _ids(Filters(min_score=60, max_score=90)) == ([1, 2], 1)


def test_skills_any_and_all():
    assert _ids(Filters(skills=["python", "sql"])) == ([1, 2], 1)
    assert _ids(Filters(skills=["python", "sql"], match="all")) == ([1], 1)


def test_experience_orders_hide_nobody_and_put_unknown_last():
    assert _ids(Filters(sort="most_exp")) == ([1, 2, 3, 4], 0)
    assert _ids(Filters(sort="least_exp")) == ([2, 1, 3, 4], 0)     # 3 and 4: years unknown


def test_equal_experience_is_ordered_by_higher_score():
    apps = [app(1, 40, md([], months=24)), app(2, 80, md([], months=24))]
    f = {a.id: facts(a) for a in apps}
    for sort in ("most_exp", "least_exp"):
        assert [a.id for a in apply_filters(apps, Filters(sort=sort), f)[0]] == [2, 1]


def test_query_round_trips():
    f = Filters(sort="most_exp", min_score=10, skills=["python", "sql"], match="all")
    assert parse_filters(QueryParams(f.query("hold")), job()) == f
