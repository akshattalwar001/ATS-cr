"""Screening set scoring (spec 005 T053). Offline."""
from evals import datasets as ds
from evals.runner import SetResult, apply_targets, decide_status
from evals.sets import screening


def _case(cid, expected, planted=None):
    return ds.GoldenCase(id=cid, basis="b", expected=[{"value": expected, "source": "construction"}],
                         input={"planted": planted})


def _out(kinds=(), source="", status="ok"):
    return {"findings": [{"kind": k, "factual": k != "plausibility"} for k in kinds], "decision_source": source,
            "screening_status": status, "status": "rejected" if source == "screening" else "new"}


METRICS = {"false_automatic_rejections": ds.Metric("false_automatic_rejections", 0, "max", 0),
           "planted_found_min": ds.Metric("planted_found_min", 0.9, "min", 0.05)}


def test_planted_found_and_clean_not_flagged_passes():
    cases = [_case("c1", "clean"), _case("o1", "timeline", "overlap"), _case("h1", "document", "hidden")]
    outs = [_out(), _out(["timeline"], "screening"), _out(["hidden_text"], "screening")]
    r = screening.SET.score(cases, outs, SetResult(name="screening"))
    apply_targets(r, METRICS)
    m = {x.name: x.value for x in r.metrics}
    assert m["false_automatic_rejections"] == 0 and m["planted_found_min"] == 1.0
    assert decide_status(r) == "passed"


def test_false_rejection_fails_the_set():
    cases = [_case("c1", "clean"), _case("o1", "timeline", "overlap")]
    outs = [_out(["duplicate"], "screening"), _out(["timeline"], "screening")]
    r = screening.SET.score(cases, outs, SetResult(name="screening"))
    apply_targets(r, METRICS)
    assert decide_status(r) == "failed"
    assert any("rejected automatically" in f["reason"] for f in r.failing)
    assert {x.name: x.value for x in r.metrics}["clean_flagged_duplicates"] == 1.0


def test_missed_planted_problem_is_listed():
    cases = [_case("t1", "skill_history", "tool age")]
    r = screening.SET.score(cases, [_out(["plausibility"])], SetResult(name="screening"))
    assert {x.name: x.value for x in r.metrics}["found_skill_history"] == 0.0
    assert "not found by skill_history" in r.failing[0]["reason"]


def test_repo_dataset_has_enough_clean_and_planted():
    s = ds.load("screening")
    clean = [c for c in s.active if c.expected_value == "clean"]
    assert len(clean) >= 100 and len(s.active) - len(clean) >= 100
    for c in s.active:
        if c.input.get("resume_file"):
            assert (ds.set_dir("screening") / c.input["resume_file"]).is_file()
