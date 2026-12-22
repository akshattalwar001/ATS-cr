"""Report status rules (T022a) and baseline comparison (T038)."""
import json
from datetime import datetime

from evals import datasets as ds
from evals import report
from evals.runner import MetricResult, SetResult, apply_targets, decide_status

METRICS = {
    "agreement": ds.Metric("agreement", 0.8, "min", 0.05),
    "padded_pass": ds.Metric("padded_pass", 0.05, "max", 0.05),
    "contact_leaks": ds.Metric("contact_leaks", 0, "max", 0.0),
}


def _result(agreement=0.9, padded=0.0, leaks=0, judge=0.1, failed_to_run=0, total=20):
    r = SetResult(name="interview_grader", cases_total=total, cases_failed_to_run=failed_to_run,
                  case_ids=[f"c{i}" for i in range(total)])
    r.metrics = [MetricResult("agreement", agreement, successes=round(agreement * total), n=total),
                 MetricResult("padded_pass", padded, successes=round(padded * total), n=total),
                 MetricResult("contact_leaks", leaks),
                 MetricResult("unsupported_statements", judge, unverified=True)]
    apply_targets(r, METRICS)
    r.status = decide_status(r)
    return r


def _rep(r, run_id="20261222-100000-x", version=1):
    now = datetime(2026, 12, 22, 10)
    return report.build(run_id, now, now, [r], {"datasets": {r.name: version}, "steps": {}},
                        {"estimated": 1, "made": 1, "failed": 0, "cost_usd_estimate": 0.01})


def test_status_rules():
    assert _result().status == "passed"
    assert _result(agreement=0.5).status == "failed"
    assert _result(failed_to_run=3).status == "incomplete"      # 15% > 10%
    assert _result(failed_to_run=2).status == "passed"          # 10% is not above
    assert _result(judge=0.9).status == "passed"                # unverified never decides


def test_wilson_attached_and_files_written(tmp_path):
    r = _result()
    assert r.metrics[0].ci and r.metrics[0].ci[0] < 0.9 < r.metrics[0].ci[1]
    jp, mp = report.write(_rep(r), tmp_path)
    data = json.loads(jp.read_text(encoding="utf-8"))
    assert data["results"]["interview_grader"]["status"] == "passed"
    md = mp.read_text(encoding="utf-8")
    assert "unverified" in md and "interview_grader: PASSED" in md


def test_no_baseline_offered_as_first(tmp_path):
    rep = _rep(_result())
    c = report.compare("interview_grader", rep["results"]["interview_grader"], 1, tmp_path)
    assert c == {"baseline": None}


def test_regression_rules(tmp_path):
    base = _rep(_result(agreement=0.90), run_id="base")
    report.accept_baseline(base, None, tmp_path)
    same = _rep(_result(agreement=0.90))
    c = report.compare("interview_grader", same["results"]["interview_grader"], 1, tmp_path)
    assert c["baseline"] == "base" and not any(m["regression"] for m in c["metrics"].values())
    worse = _rep(_result(agreement=0.84))      # 6 points below, tolerance 5
    c = report.compare("interview_grader", worse["results"]["interview_grader"], 1, tmp_path)
    assert c["metrics"]["agreement"]["regression"]
    assert report.any_regression({"interview_grader": c})
    leak = _rep(_result(leaks=1))              # zero-target measure: any increase
    c = report.compare("interview_grader", leak["results"]["interview_grader"], 1, tmp_path)
    assert c["metrics"]["contact_leaks"]["regression"]


def test_changed_dataset_compares_shared_cases(tmp_path):
    b = _result(total=4)
    b.extra["per_case"] = {"agreement": {"c0": 1, "c1": 1, "c2": 0, "c3": 1}}
    report.accept_baseline(_rep(b, run_id="base", version=1), None, tmp_path)
    n = _result(total=4)
    n.case_ids = ["c0", "c1", "new1", "new2"]
    n.extra["per_case"] = {"agreement": {"c0": 1, "c1": 1, "new1": 0, "new2": 0}}
    c = report.compare("interview_grader", _rep(n, version=2)["results"]["interview_grader"], 2, tmp_path)
    assert "Dataset version changed" in c["note"]
    assert c["metrics"]["agreement"]["baseline"] == 1.0 and c["metrics"]["agreement"]["value"] == 1.0


def test_fingerprint_recorded_in_report():
    r = _result()
    now = datetime(2026, 12, 22, 10)
    rep = report.build("x", now, now, [r], {"steps": {"interview_evaluation": {"model": "m", "fingerprint": "abc123"}},
                                            "datasets": {"interview_grader": 1}}, {})
    assert "abc123" in report.to_markdown(rep)


def test_sampled_run_compares_only_shared_cases(tmp_path):
    b = _result(total=4)
    b.extra["per_case"] = {"agreement": {"c0": 1, "c1": 1, "c2": 0, "c3": 0}}
    report.accept_baseline(_rep(b, run_id="base", version=1), None, tmp_path)
    n = _result(total=2)
    n.case_ids = ["c0", "c1"]                      # a --sample run of the same dataset version
    n.extra["per_case"] = {"agreement": {"c0": 1, "c1": 1}}
    c = report.compare("interview_grader", _rep(n, version=1)["results"]["interview_grader"], 1, tmp_path)
    assert "different cases" in c["note"]
    assert c["metrics"]["agreement"]["baseline"] == 1.0 and not c["metrics"]["agreement"]["regression"]
