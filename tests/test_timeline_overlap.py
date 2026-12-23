"""specs/013: overlapping roles are never a finding (rule details in test_screening_timeline.py)."""
from datetime import date

from app.screening import timeline

from screening_fixtures import resume_text

TODAY = date(2026, 12, 15)


def _find(roles):
    return timeline.find_issues(resume_text("ov-" + "".join(roles)[:30], roles), TODAY)


def test_several_concurrent_contracts_raise_nothing():
    assert _find(["Salesforce Developer, Acme  Jan 2022 - Present",
                  "Salesforce Developer, Beta  Mar 2022 - Present",
                  "Senior Developer, Gamma  Jun 2023 - Mar 2024"]) == []


def test_title_checks_still_work_between_consecutive_roles():
    found = _find(["Director of Engineering, Acme  Jan 2015 - Dec 2018", "Software Engineer, Beta  Jan 2019 - Present"])
    assert [f.evidence["type"] for f in found] == ["regression"]
