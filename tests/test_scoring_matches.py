"""score_from_matches (specs/012 FR-010, FR-012, FR-015, FR-017 to FR-020; constitution 3.3.0 III). Pure, offline."""
from types import SimpleNamespace

import pytest

from app.scoring import recency_weight, score_from_matches

JOB = SimpleNamespace(required_skills=["salesforce", "sql"], nice_skills=["python"], knockouts=["eu work permit"],
                      min_years=4, education_level="bachelor")
PARSED = {"education": "bachelor"}


def m(skill, kind, typ, verified=True):
    return {"skill": skill, "kind": kind, "type": typ, "verified": verified, "quotes": ["q"] if verified else []}


def data(**over):
    d = {"version": 1, "method": "ai",
         "skills": [m("salesforce", "required", "components"), m("sql", "required", "direct"),
                    m("python", "nice", "direct"), m("eu work permit", "knockout", "direct")],
         "experience": {"overall_months": 48, "per_skill": {"salesforce": {"months": 48, "recency": 1.0},
                                                            "sql": {"months": 48, "recency": 1.0}}},
         "outcomes": [{"quote": "q", "verified": True}, {"quote": "q2", "verified": True}],
         "signals": []}
    d.update(over)
    return d


def test_full_marks_add_up_to_100():
    r = score_from_matches(data(), JOB, PARSED)
    b = r["breakdown"]
    assert (b["required"], b["nice"], b["experience"], b["education"], b["outcomes"], b["deduction"]) == (50, 10, 20, 10, 10, 0)
    assert r["score"] == 100 and not r["knocked_out"]


def test_inferred_counts_half_and_unverified_counts_nothing():
    d = data(skills=[m("salesforce", "required", "inferred"), m("sql", "required", "direct", verified=False),
                     m("python", "nice", "direct"), m("eu work permit", "knockout", "direct")])
    b = score_from_matches(d, JOB, PARSED)["breakdown"]
    assert b["required"] == round(50 * (0.5 + 0) / 2, 1)
    assert b["required_missing"] == ["sql"]


@pytest.mark.parametrize("years,weight", [(0, 1.0), (2, 1.0), (3, 0.9), (4, 0.8), (6, 0.6), (7, 0.5), (12, 0.5)])
def test_recency_curve(years, weight):
    assert recency_weight(years) == weight


def test_experience_uses_recency_weighted_years_per_required_skill():
    d = data(experience={"overall_months": 96, "per_skill": {"salesforce": {"months": 24, "recency": 1.0},
                                                             "sql": {"months": 96, "recency": 0.5}}})
    # salesforce 2 yrs / 4 = 0.5; sql 8 yrs * 0.5 = 4 / 4 = 1.0 -> mean 0.75 -> 15 points
    assert score_from_matches(d, JOB, PARSED)["breakdown"]["experience"] == 15


def test_outcomes_capped_and_only_verified():
    d = data(outcomes=[{"verified": True}, {"verified": True}, {"verified": True}, {"verified": False}])
    assert score_from_matches(d, JOB, PARSED)["breakdown"]["outcomes"] == 10
    d = data(outcomes=[{"verified": True}, {"verified": False}])
    assert score_from_matches(d, JOB, PARSED)["breakdown"]["outcomes"] == 5


def test_deduction_only_from_verified_signals_and_capped():
    d = data(signals=[{"kind": "stuffing", "severity": 3, "verified": True},
                      {"kind": "incoherence", "severity": 9, "verified": True},
                      {"kind": "stuffing", "severity": 5, "verified": False}])
    r = score_from_matches(d, JOB, PARSED)
    assert r["breakdown"]["deduction"] == 8 and r["score"] == 92
    assert "Profile signals: -8" in r["explanation"]


def test_keyword_fallback_rescales_to_100():
    d = data(method="keyword", outcomes=[], signals=[], not_assessed=["outcomes", "signals"])
    r = score_from_matches(d, JOB, PARSED)
    assert r["score"] == 100 and r["breakdown"]["method"] == "keyword"
    assert "Matched by keywords" in r["explanation"]


def test_missed_knockout_is_flagged_not_scored_down():
    d = data(skills=[m("salesforce", "required", "direct"), m("sql", "required", "direct"),
                     m("python", "nice", "direct"), m("eu work permit", "knockout", "none")])
    r = score_from_matches(d, JOB, PARSED)
    assert r["knocked_out"] and r["breakdown"]["knockouts_missing"] == ["eu work permit"] and r["score"] == 100


def test_same_matches_same_score():
    assert score_from_matches(data(), JOB, PARSED) == score_from_matches(data(), JOB, PARSED)


def test_empty_lists_and_no_minimum_give_full_points():
    job = SimpleNamespace(required_skills=[], nice_skills=[], knockouts=[], min_years=0, education_level="")
    r = score_from_matches({"method": "ai", "skills": [], "outcomes": [], "signals": []}, job, {"education": ""})
    assert r["score"] == 90   # no outcomes credited


# ---------------------------------------------------------------- review fixes: parts add up (FR-022, SC-005)

def _sum(b):
    return round(b["required"] + b["nice"] + b["experience"] + b["education"] + b["outcomes"] - b["deduction"], 1)


def test_keyword_parts_are_rescaled_and_add_up():
    d = data(method="keyword", outcomes=[], signals=[], not_assessed=["outcomes", "signals"],
             skills=[m("salesforce", "required", "direct"), m("sql", "required", "none", verified=False),
                     m("python", "nice", "none"), m("eu work permit", "knockout", "direct")])
    r = score_from_matches(d, JOB, PARSED)
    b = r["breakdown"]
    assert _sum(b) == r["score"]
    assert b["max"] == {"required": 55.6, "nice": 11.1, "experience": 22.2, "education": 11.1, "outcomes": 0}
    assert b["not_assessed"] == ["outcomes", "signals"] and b["outcomes"] == 0
    full = score_from_matches(data(method="keyword"), JOB, PARSED)
    assert full["score"] == 100 and _sum(full["breakdown"]) == 100


def test_ai_parts_add_up_after_rounding():
    job = SimpleNamespace(required_skills=["a", "b", "c"], nice_skills=["x", "y", "z"], knockouts=[],
                          min_years=0, education_level="")
    d = {"method": "ai", "skills": [m("a", "required", "direct"), m("b", "required", "none"),
                                    m("c", "required", "none"), m("x", "nice", "direct"), m("y", "nice", "direct"),
                                    m("z", "nice", "none")],
         "outcomes": [], "signals": []}
    r = score_from_matches(d, job, {"education": ""})
    assert _sum(r["breakdown"]) == r["score"]
    assert r["breakdown"]["max"]["outcomes"] == 10 and r["breakdown"]["not_assessed"] == []


def test_deduction_never_takes_score_below_zero_and_parts_still_add_up():
    job = SimpleNamespace(required_skills=["a"], nice_skills=["b"], knockouts=[], min_years=5, education_level="phd")
    d = {"method": "ai", "skills": [m("a", "required", "none"), m("b", "nice", "none")], "outcomes": [],
         "signals": [{"kind": "stuffing", "severity": 5, "verified": True},
                     {"kind": "incoherence", "severity": 5, "verified": True}]}
    r = score_from_matches(d, job, {"education": ""})
    assert r["score"] == 0 and _sum(r["breakdown"]) == 0


def test_duplicate_outcomes_count_once_and_only_credited_are_listed():
    d = data(outcomes=[{"quote": "Cut costs by 40%", "verified": True}, {"quote": "cut costs by 40%.", "verified": True}])
    r = score_from_matches(d, JOB, PARSED)
    assert r["breakdown"]["outcomes"] == 5 and "Outcomes: 1 credited" in r["explanation"]
    d = data(outcomes=[{"quote": f"Result {i} grew 10%", "verified": True} for i in range(4)])
    r = score_from_matches(d, JOB, PARSED)
    assert len(r["breakdown"]["outcomes_credited"]) == 2 and "Outcomes: 2 credited" in r["explanation"]


def test_unmatched_required_skill_earns_no_experience():
    d = data(skills=[m("salesforce", "required", "direct"), m("sql", "required", "none", verified=False),
                     m("python", "nice", "direct"), m("eu work permit", "knockout", "direct")])
    # sql has 48 months stored (e.g. older data) but is not matched: ratios 1.0 and 0 -> 10 points
    assert score_from_matches(d, JOB, PARSED)["breakdown"]["experience"] == 10


def test_stored_llm_opinion_is_ignored():
    assert score_from_matches(data(llm={"score": 12.0, "reason": "x"}), JOB, PARSED)["score"] == 100
