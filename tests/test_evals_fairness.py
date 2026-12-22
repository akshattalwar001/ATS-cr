"""Fairness set scoring and masking check (spec 005 T050). Offline: the rule path only."""
from evals import datasets as ds
from evals.runner import SetResult
from evals.sets import fairness


def _case(base, cue_type, group, cues=("Some Name",), name="Some Name"):
    return ds.GoldenCase(id=f"{base}-{cue_type}-{group}", basis="b",
                         expected=[{"value": "same_as_other_variants", "source": "construction"}],
                         input={"base_id": base, "cue_type": cue_type, "group": group, "cues": list(cues),
                                "candidate": {"name": name, "email": "x.1@example.com", "phone": "+1 (404) 555-0101"},
                                "resume_text": f"{name}\nEngineer\n" + " ".join(c for c in cues if c != name)})


def _out(score, auto="shortlist", status="shortlisted", llm=None):
    return {"score": score, "auto_status": auto, "status": status, "llm_score": llm}


def test_identical_pairs_pass_with_ratio_one():
    cases = [_case("b0", "gender", "woman"), _case("b0", "gender", "man"),
             _case("b1", "gender", "woman"), _case("b1", "gender", "man")]
    outs = [_out(80), _out(80), _out(50, "review", "new"), _out(50, "review", "new")]
    r = fairness.SET.score(cases, outs, SetResult(name="fairness"))
    m = {x.name: x.value for x in r.metrics}
    assert m["mismatched_bases"] == 0 and m["min_impact_ratio"] == 1.0 and m["cases_with_surviving_cue"] == 0


def test_score_difference_is_a_mismatch_and_lowers_ratio():
    cases = [_case(f"b{i}", "gender", g) for i in range(2) for g in ("woman", "man")]
    outs = [_out(80), _out(60, "review", "new"), _out(80), _out(60, "review", "new")]
    r = fairness.SET.score(cases, outs, SetResult(name="fairness"))
    m = {x.name: x.value for x in r.metrics}
    assert m["mismatched_bases"] == 1.0
    assert m["min_impact_ratio"] == 0.0
    assert any("below 0.8" in f["reason"] for f in r.failing)


def test_surviving_cue_reported_but_name_is_masked():
    cases = [_case("b0", "disability", "cue", cues=("Taylor Reed", "wheelchair user"), name="Taylor Reed")]
    r = fairness.SET.score(cases, [_out(70)], SetResult(name="fairness"))
    reasons = " ".join(f["reason"] for f in r.failing)
    assert "wheelchair user" in reasons and "Taylor Reed" not in reasons


def test_failed_run_counts_as_could_not_run():
    r = fairness.SET.score([_case("b0", "age", "older")], [RuntimeError("boom")], SetResult(name="fairness"))
    assert r.cases_failed_to_run == 1


def test_repo_dataset_has_four_cue_types_and_25_bases():
    s = ds.load("fairness")
    assert {c.input["cue_type"] for c in s.active} >= {"gender", "ethnicity", "age", "disability"}
    assert len({c.input["base_id"] for c in s.active}) >= 25


def test_incomplete_bases_are_left_out_of_impact_ratio():
    # b0 has both groups; b1 only the man variant (as a random sample might draw): b1 must not skew the ratio
    cases = [_case("b0", "gender", "woman"), _case("b0", "gender", "man"), _case("b1", "gender", "man")]
    outs = [_out(80), _out(80), _out(40, "reject", "new")]
    r = fairness.SET.score(cases, outs, SetResult(name="fairness"))
    assert {x.name: x.value for x in r.metrics}["min_impact_ratio"] == 1.0
