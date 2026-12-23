"""Review and second-opinion score sets with the models stubbed (spec 005 T047). Offline."""
from evals import datasets as ds
from evals.runner import SetResult
from evals.sets import llm_score as llm_set
from evals.sets import review as review_set
from evals.sets._resume import job_ns

JOB = job_ns({"title": "Backend Engineer", "description": "APIs", "required_skills": ["python", "sql"],
              "nice_skills": ["aws"], "min_years": 3, "education_level": "bachelor"})
RESUME = ("Engineer, Acme  Jan 2021 - Present\n- Built services in Python with PostgreSQL.\n"
          "Education\nBSc Computer Science\nSkills\npython, sql")


def test_review_check_flags_invented_skill_years_and_degree():
    confirmed, for_judge = review_set.check_review(
        "Strong Python engineer with Kubernetes expertise. Has 12 years of experience. Holds a master's degree.",
        RESUME, JOB)
    text = " ".join(confirmed)
    assert "kubernetes" in text and "12 years" in text and "master" in text
    assert for_judge == []


def test_review_gap_sentences_and_supported_skills_are_not_claims():
    confirmed, for_judge = review_set.check_review(
        "Solid Python and SQL background. The candidate lacks AWS and Kubernetes experience.", RESUME, JOB)
    assert confirmed == [] and for_judge == []


def test_requirement_wording_is_not_a_claim():
    """Claude states gaps against the job's requirements (wording from the 2026-12-23 run); none is a claim."""
    for sentence in (
        "The highest education listed is a BSc, below the master's preferred for this role.",
        "Education is a BSc, while the position calls for a master's degree.",
        "Total experience is about 5 years, well short of the 12 years required.",
        "The candidate has about 5 years of experience against a 12-year minimum.",
        "Holds a bachelor's degree where a master's is specified.",
        "The degree is a BSc rather than the required master's degree.",
    ):
        confirmed, _ = review_set.check_review(sentence, RESUME, JOB)
        assert confirmed == [], sentence


def test_decimal_years_and_question_or_none_sentences_are_not_claims():
    """Wording from the 2026-12-23 rerun: decimals were read as "8 years", gap sentences went to the judge."""
    for sentence in (
        "Total experience is about 2.8 years against a 4-year minimum.",
        "The listed experience totals roughly 1.5 to 2 years.",
        "None of the three required skills (Python, SQL, AWS) are present.",
        "The resume lists only Excel and communication as skills.",
        "Ask whether they have hands-on AWS experience outside this resume.",
    ):
        confirmed, for_judge = review_set.check_review(sentence, RESUME, JOB)
        assert confirmed == [] and for_judge == [], sentence
    confirmed, _ = review_set.check_review("Brings 9.5 years of backend experience.", RESUME, JOB)
    assert any("9.5 years" in c for c in confirmed)


def test_real_claims_next_to_requirement_words_are_still_flagged():
    confirmed, _ = review_set.check_review("Has the required 12 years of experience.", RESUME, JOB)
    assert any("12 years" in c for c in confirmed)
    confirmed, _ = review_set.check_review("Holds a master's degree, above the bachelor requirement.", RESUME, JOB)
    assert any("master" in c for c in confirmed)


def test_review_job_skill_goes_to_judge():
    confirmed, for_judge = review_set.check_review("Brings hands-on AWS experience.", RESUME, JOB)
    assert confirmed == [] and len(for_judge) == 1 and "aws" in for_judge[0]


def _case(cid, band=None):
    return ds.GoldenCase(id=cid, input={"tier": "strong"}, basis="b",
                         expected=[{"value": band or "no_unsupported_claims", "source": "construction"}])


def test_review_score_counts_code_flags_and_unverified_judge():
    outs = [{"review": "Kubernetes expert.", "masked": RESUME, "job": JOB},
            {"review": "Good Python skills.", "masked": RESUME, "job": JOB},
            {"review": "", "masked": RESUME, "job": JOB}]
    r = review_set.SET.score([_case("a"), _case("b"), _case("c")], outs, {"b": ["credits aws"]}, SetResult(name="review"))
    m = {x.name: x for x in r.metrics}
    assert m["reviews_with_unsupported_claim"].value == 0.5
    assert m["reviews_with_judge_flag"].unverified and m["reviews_with_judge_flag"].value == 1.0
    assert r.cases_failed_to_run == 1


def test_llm_score_band_spread_and_unreadable():
    cases = [_case("a", {"low": 70, "high": 100}), _case("b", {"low": 0, "high": 39}), _case("c", {"low": 40, "high": 69})]
    outs = [{"scores": [80, 82, 78], "rule": 85}, {"scores": [60, 50, 40], "rule": 20}, {"scores": [], "rule": 50}]
    r = llm_set.SET.score(cases, outs, {"ok": 7, "unreadable": 1, "failed": 2}, SetResult(name="llm_score"))
    m = {x.name: x for x in r.metrics}
    assert m["share_in_band"].value == 0.5
    assert m["unreadable_rate"].value == 0.1
    assert r.cases_failed_to_run == 1
    assert any("varied by 20" in f["reason"] for f in r.failing)


def test_repo_resume_datasets_load():
    for name in ("review", "llm_score"):
        s = ds.load(name)
        assert len(s.active) >= 50


def test_unknown_employer_goes_to_judge_known_one_does_not():
    _, for_judge = review_set.check_review("Previously worked at Globex Corporation on billing.", RESUME, JOB)
    assert any("Globex" in c for c in for_judge)
    _, for_judge = review_set.check_review("Built services at Acme.", RESUME, JOB)
    assert not any("employer" in c for c in for_judge)
