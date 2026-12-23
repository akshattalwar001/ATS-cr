from datetime import date

from app.screening import skill_history, timeline

from screening_fixtures import resume_text

TODAY = date(2026, 12, 15)


def _timeline(roles):
    return timeline.find_issues(resume_text("tl-" + "".join(roles)[:20], roles), TODAY)


def test_parses_month_and_year_ranges():
    roles = timeline.parse_roles(resume_text("p", [
        "Backend Engineer, Acme  Jan 2020 - Mar 2022",
        "Data Engineer, Beta  03/2022 - Present",
        "Analyst, Gamma  2015 - 2017"]))
    assert [(r.start, r.end) for r in roles] == [((2020, 1), (2022, 3)), ((2022, 3), None), ((2015, None), (2017, None))]


def test_overlapping_full_time_roles_are_never_flagged():
    assert _timeline(["Senior Engineer, Acme  Jan 2020 - Present", "Lead Developer, Beta  Jun 2020 - Dec 2021"]) == []
    assert _timeline(["Engineer, Acme  Jan 2020 - Mar 2021", "Engineer, Beta  Mar 2021 - Present"]) == []


def test_no_title_drop_or_jump_between_roles_held_at_the_same_time():
    # specs/013: a junior-titled engagement beside a senior one is not a drop, and the reverse is not a jump
    assert _timeline(["Director of Engineering, Acme  Jan 2015 - Present",
                      "Software Engineer, Beta  Jan 2019 - Present"]) == []
    assert _timeline(["Software Engineer, Acme  Jan 2019 - Present",
                      "Director of Engineering, Beta  Jun 2019 - Present"]) == []
    # two roles started together after an earlier senior one: the senior one of the pair keeps it from being a drop
    assert _timeline(["Director of Engineering, Acme  Jan 2012 - Dec 2018",
                      "Director of Engineering, Beta  Jan 2019 - Present",
                      "Software Engineer, Gamma  Feb 2019 - Present"]) == []


def test_education_and_projects_are_not_jobs():
    text = "\n".join(["Summary", "x " * 40, "Experience", "Software Engineer, Acme  Jan 2020 - Present",
                      "Education", "B.Tech Computer Science, State University  2016 - 2020",
                      "Master of Science, Other University  Jan 2021 - Dec 2022",
                      "Projects", "Side project  Jan 2020 - Present"])
    assert timeline.find_issues(text, TODAY) == []


def test_title_regression_and_jump():
    reg = _timeline(["Director of Engineering, Acme  Jan 2015 - Dec 2018", "Software Engineer, Beta  Jan 2019 - Present"])
    assert [x.evidence["type"] for x in reg] == ["regression"]
    jump = _timeline(["Software Engineer, Acme  Jan 2019 - Jun 2019", "Director of Engineering, Beta  Jul 2019 - Present"])
    assert [x.evidence["type"] for x in jump] == ["jump"]
    # one rank up or down is ordinary
    assert _timeline(["Software Engineer, Acme  Jan 2018 - Dec 2019", "Senior Software Engineer, Beta  Jan 2020 - Present"]) == []
    # a big step after a long time is fine
    assert _timeline(["Software Engineer, Acme  Jan 2012 - Dec 2018", "Director of Engineering, Beta  Jan 2019 - Present"]) == []


def test_missing_dates_raise_nothing():
    assert timeline.find_issues("Summary\n" + "word " * 50 + "\nExperience\nEngineer at Acme\nEngineer at Beta", TODAY) == []


def _skills(text):
    return skill_history.find_issues(text, TODAY)


def test_tool_age_claim_is_flagged():
    f = _skills("I have 20 years of Kubernetes experience building clusters.")
    assert [(x.evidence["tool"], x.evidence["claimed_years"], x.evidence["release_year"]) for x in f] == [("kubernetes", 20, 2014)]
    assert "20 years with kubernetes" in f[0].summary
    f1 = _skills("8 years of LangChain experience")
    assert [(x.evidence["tool"], x.evidence["claimed_years"]) for x in f1] == [("langchain", 8)]
    f2 = _skills("Skills: LangChain (7 years), Python (10 years)")
    assert [x.evidence["tool"] for x in f2] == ["langchain"]


def test_plausible_or_unlisted_claims_are_ignored():
    assert _skills("6 years of Kubernetes and 20 years of Python and SQL") == []
    assert _skills("13 years with Kubernetes") == []  # age 12, one year of early-access allowance
    assert [x.evidence["claimed_years"] for x in _skills("14 years with Kubernetes")] == [14]
    assert _skills("Used Terraform for 12 years") == []  # phrasing is not a claim of the form "N years ... tool"


def test_total_years_above_role_span_is_flagged():
    text = resume_text("ty", ["Engineer, Acme  2022 - Present"], ["Over 12 years of professional experience in software."])
    f = _skills(text)
    assert len(f) == 1 and f[0].evidence["type"] == "total_years" and f[0].evidence["claimed_years"] == 12
    ok = resume_text("ty2", ["Engineer, Acme  2015 - Present"], ["Over 12 years of professional experience in software."])
    assert _skills(ok) == []


def test_no_dated_roles_means_no_total_years_finding():
    assert _skills("Seasoned engineer with 20 years of experience.") == []
