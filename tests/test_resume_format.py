"""Formatted resume (specs/003-ats-v1-product-scope, US1): standard sections, and nothing lost, added or changed."""
import re
import time
from collections import Counter

import pytest

from app.resume_format import format_resume, output_lines
from resume_fixtures import ALL, NEAR_EMPTY, NO_HEADINGS, ODD_ORDER, TYPICAL, LEFTOVER_BEFORE_HEADING


def _src_lines(text):
    return [re.sub(r"\s+", " ", x).strip() for x in text.splitlines() if x.strip()]


def _keys(fr):
    return [s.key for s in fr.sections]


@pytest.mark.parametrize("name", list(ALL))
def test_every_source_line_appears_exactly_once_unchanged(name):
    text = ALL[name]
    fr = format_resume(text)
    assert Counter(output_lines(fr)) == Counter(_src_lines(text))


def test_a_typical_resume_gets_standard_sections_in_standard_order():
    fr = format_resume(TYPICAL)
    assert _keys(fr) == ["header", "summary", "experience", "education", "skills", "certifications", "projects", "other"]
    assert fr.complete and fr.note == ""
    assert fr.sections[0].lines[0] == "Jordan Sample"


def test_odd_section_order_is_put_in_standard_order():
    assert _keys(format_resume(ODD_ORDER)) == ["header", "summary", "experience", "education", "skills"]


def test_experience_is_most_recent_first_whatever_the_source_order():
    fr = format_resume(ODD_ORDER)
    exp = next(s for s in fr.sections if s.key == "experience")
    assert [e.lines[0].split(",")[0] for e in exp.entries] == ["Platform Engineer", "Systems Engineer"]
    older_first = TYPICAL.replace("Acme Corp\nSenior Software Engineer\nJan 2019 - Present",
                                  "Zeta\nOld Role\nJan 2001 - Dec 2002")
    exp = next(s for s in format_resume(older_first).sections if s.key == "experience")
    assert exp.entries[0].dates.startswith("Mar 2015") and exp.entries[1].dates.startswith("Jan 2001")


def test_entries_group_heading_lines_with_their_date_and_bullets():
    exp = next(s for s in format_resume(TYPICAL).sections if s.key == "experience")
    assert len(exp.entries) == 2
    first = exp.entries[0]
    assert first.lines[:3] == ["Acme Corp", "Senior Software Engineer", "Jan 2019 - Present"]
    assert len(first.lines) == 5 and first.dates == "Jan 2019 - Present"


def test_unicode_bullets_and_accents_survive():
    from resume_fixtures import BULLETS_AND_UNICODE
    fr = format_resume(BULLETS_AND_UNICODE)
    assert "Senior Designer, Studio Ñandú  Oct 2020 - Present".replace("  ", " ") in output_lines(fr)
    assert any(l.startswith("•") for l in output_lines(fr))


def test_no_headings_goes_to_other_and_says_so():
    fr = format_resume(NO_HEADINGS)
    assert not fr.complete and "No section headings" in fr.note
    assert Counter(output_lines(fr)) == Counter(_src_lines(NO_HEADINGS))


def test_lines_that_cannot_be_placed_land_in_other_with_a_note():
    fr = format_resume(LEFTOVER_BEFORE_HEADING)
    other = next(s for s in fr.sections if s.key == "other")
    assert any("hardworking" in l for l in other.lines)
    assert not fr.complete and "could not be placed" in fr.note
    assert "Hiking, chess" in other.lines  # content under a known but unmapped heading stays in Other


def test_near_empty_text_is_flagged_not_dropped():
    fr = format_resume(NEAR_EMPTY)
    assert not fr.complete and "Very little text" in fr.note
    assert Counter(output_lines(fr)) == Counter(_src_lines(NEAR_EMPTY))


def test_empty_text_does_not_crash():
    fr = format_resume("")
    assert fr.sections == [] and not fr.complete


def test_formatting_is_fast():
    big = (TYPICAL + "\n") * 40
    t = time.perf_counter()
    format_resume(big)
    assert time.perf_counter() - t < 0.1
