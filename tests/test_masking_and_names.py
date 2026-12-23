"""Identity masking must not damage the text it leaves, and must find the right name to remove."""
import pytest

from app.parser import candidate_name, estimate_years, find_phone, mask_identity


def test_a_short_name_never_touches_other_words():
    text = "Ana Ali\nSenior Data Analyst, quality lead 2015 - 2019\nAna's team; ANA ALI"
    m = mask_identity(text, "Ana Ali")
    assert "Senior Data Analyst, quality lead 2015 - 2019" in m
    assert "Ana's" not in m and "ANA" not in m and not m.startswith("Ana")


def test_the_same_resume_reads_the_same_for_every_name():
    body = "\nSenior Data Analyst, quality lead\nAcme 2015 - 2019\nBeta 01.2019 - 03.2021"
    seen = {mask_identity(n + body, n).replace("[REDACTED] [REDACTED]", "[REDACTED]")
            for n in ("Ana Ali", "Bob Jones", "Lea Data-Smith", "Art Tyler")}
    assert len(seen) == 1


@pytest.mark.parametrize("dates", ["2015 - 2019", "2015-2019 2019-2021", "01.2015 - 03.2019", "15.01.2015 - 20.03.2019",
                                   "2015-01-15 - 2019-02-01"])
def test_dates_are_not_phone_numbers(dates):
    assert dates in mask_identity(f"Acme {dates}", "Jane Doe") and find_phone(dates) == ""


@pytest.mark.parametrize("phone", ["+1 555 010 1234", "(415) 555-0134", "2025550123", "+44 20 7946 1998",
                                   "06 12 34 56 78", "555.010.1234", "+91 98765 43210"])
def test_phone_numbers_are_still_masked(phone):
    digits = "".join(c for c in phone if c.isdigit())
    m = mask_identity(f"Call {phone} now", "Jane Doe")
    assert digits[-4:] not in "".join(c for c in m if c.isdigit())
    assert find_phone(f"Acme 2015 - 2019\nCall {phone}").endswith(phone.lstrip("("))


def test_masked_text_keeps_years_of_experience():
    assert estimate_years(mask_identity("Jane Doe\nAcme 2015 - 2019", "Jane Doe")) == 4.0


def test_a_name_that_is_a_month_leaves_dates_alone():
    m = mask_identity("May Chen\nAcme May 2019 - Jun 2021\nBeta May - Aug 2022\nMay led the team", "May Chen")
    assert "May 2019 - Jun 2021" in m and "May - Aug 2022" in m
    assert "May Chen" not in m and "May led" not in m


def test_names_inside_profile_links_are_masked():
    m = mask_identity("linkedin.com/in/janedoe99 https://github.com/jane-doe/app example.com", "Jane Doe").lower()
    assert "jane" not in m and "doe" not in m and "github.com/" in m


EMAIL = "maria.lopez@example.com | +1 555 010 1234"


@pytest.mark.parametrize("text,expected", [
    (f"CURRICULUM VITAE\nMaria Lopez\n{EMAIL}", "Maria Lopez"),
    (f"Python, SQL, Docker, AWS\nMaria Lopez\n{EMAIL}", "Maria Lopez"),
    (f"Senior Python Developer\nMaria Lopez | {EMAIL}", "Maria Lopez"),
    (f"Resume of Maria Lopez\n{EMAIL}", "Maria Lopez"),
    (f"Name: maria lopez\n{EMAIL}", "maria lopez"),
    (f"MARIA LOPEZ - Salesforce Consultant\n{EMAIL}", "MARIA LOPEZ"),
    ("Machine Learning\nCloud Architect\nJean-Luc O'Brien\nParis\njl99@example.com", "Jean-Luc O'Brien"),
    ("Jane Doe\nNew York\nxk@example.com", "Jane Doe"),
    ("张伟\nxk@example.com", "张伟"),
])
def test_the_name_is_found_past_headings_roles_and_skills(text, expected):
    assert candidate_name(text) == expected


def test_the_file_name_is_used_only_when_it_is_a_name():
    assert candidate_name("PROFILE\nskills and work", "maria_lopez_resume_2024") == "Maria Lopez"
    assert candidate_name("PROFILE\nskills and work", "python-developer-cv") == "Unknown"
    assert candidate_name("", "") == "Unknown"


def test_a_skills_headline_survives_masking():
    text = f"Python SQL Docker\nMaria Lopez\n{EMAIL}\nBuilt Python services on Docker"
    m = mask_identity(text, candidate_name(text))
    assert "Built Python services on Docker" in m and "Maria" not in m
