"""Runner: estimate, spend limit, incomplete rule, real-data refusal, isolation (T025)."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from evals import __main__ as cli
from evals import isolation, runner
from evals.runner import MetricResult, SetResult

ROOT = Path(__file__).resolve().parents[1]


class StubSet:
    name = "review"
    steps = ["review"]
    judges = []

    def __init__(self, fail_ids=()):
        self.fail_ids = set(fail_ids)
        self.ran = 0

    def estimate_calls(self, cases, opts):
        return {"review": len(cases) * 100}

    async def run(self, cases, opts, ctx):
        self.ran += 1
        r = SetResult(name="review")
        for c in cases:
            if c.id in self.fail_ids:
                r.cases_failed_to_run += 1
                r.errors.append({"id": c.id, "reason": "provider down"})
        r.metrics = [MetricResult("x", 1.0)]
        return r

    def fingerprints(self):
        return {"review": {"model": "m", "fingerprint": "f"}}


def _dataset(root, n=10, text="python dev jo@example.com"):
    d = root / "review"
    d.mkdir(parents=True)
    (d / "meta.json").write_text(json.dumps({"name": "review", "version": 1, "metrics": [
        {"name": "x", "target": 0.5, "direction": "min"}]}), encoding="utf-8")
    (d / "cases.jsonl").write_text("\n".join(json.dumps(
        {"id": f"c{i}", "input": {"t": text}, "expected": [{"value": 1, "source": "construction"}], "basis": "b"})
        for i in range(n)), encoding="utf-8")


@pytest.fixture
def env(tmp_path, monkeypatch):
    _dataset(tmp_path / "data")
    monkeypatch.setattr(runner.ds, "ROOT", tmp_path / "data")
    monkeypatch.setattr(isolation, "isolate", lambda: tmp_path)
    monkeypatch.setattr(isolation, "init_db", lambda: None)
    import evals.report as report
    monkeypatch.setattr(report, "REPORTS", tmp_path / "reports")
    monkeypatch.setattr(report, "BASELINES", tmp_path / "baselines")
    stub = StubSet()
    monkeypatch.setattr(runner, "load_set", lambda name: stub)
    return stub


def test_estimate_only_makes_no_calls(env, capsys):
    assert cli.main(["run", "review", "--estimate-only"]) == cli.EXIT_OK
    assert env.ran == 0 and "Estimate: 1000 AI calls" in capsys.readouterr().out


def test_spend_limit_stops_unless_allowed(env, monkeypatch):
    monkeypatch.setenv("EVAL_SPEND_LIMIT_USD", "0.01")
    assert cli.main(["run", "review"]) == cli.EXIT_SPEND and env.ran == 0
    assert cli.main(["run", "review", "--allow-spend"]) == cli.EXIT_OK and env.ran == 1


def test_incomplete_when_many_cases_fail(env, monkeypatch, tmp_path):
    env.fail_ids = {"c0", "c1"}
    assert cli.main(["run", "review"]) == cli.EXIT_FAIL
    rep = json.loads(next((tmp_path / "reports").glob("*.json")).read_text(encoding="utf-8"))
    assert rep["results"]["review"]["status"] == "incomplete"
    assert rep["comparison"]["review"] == {"baseline": None}


def test_real_data_refused(tmp_path, monkeypatch):
    _dataset(tmp_path / "bad", text="mail someone@gmail.com")
    monkeypatch.setattr(runner.ds, "ROOT", tmp_path / "bad")
    monkeypatch.setattr(isolation, "isolate", lambda: tmp_path)
    monkeypatch.setattr(runner, "load_set", lambda name: StubSet())
    assert cli.main(["run", "review", "--estimate-only"]) == cli.EXIT_DATA


def test_unknown_set_is_usage_error(monkeypatch):
    called = []
    monkeypatch.setattr(isolation, "isolate", lambda: called.append(1))
    assert cli.main(["run", "nope", "--estimate-only"]) == cli.EXIT_DATA
    assert called == []  # rejected before the environment is touched


def test_isolation_redirects_database_in_a_fresh_process():
    code = ("import evals.isolation as i; d = i.isolate(); import app.db as db; "
            "print(db.DATABASE_URL); print(d.as_posix())")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                         env={**os.environ, "DATABASE_URL": "sqlite:///./ats.db"}, timeout=120)
    assert out.returncode == 0, out.stderr
    url, tmp = out.stdout.split()[-2:]
    assert tmp in url and "ats.db" not in url


def test_isolation_refuses_after_app_import():
    import app.db  # noqa: F401  (already imported by other tests; make sure)
    isolation._STATE.clear()
    with pytest.raises(isolation.IsolationError):
        isolation.isolate()


def test_missing_judge_controls_do_not_crash(env, monkeypatch, tmp_path, capsys):
    from evals import judges
    env.judges = ["judge_without_controls"]
    monkeypatch.setattr(judges, "is_stale", lambda j: True)
    monkeypatch.setattr(judges, "CONTROLS", tmp_path / "no-controls")
    assert cli.main(["run", "review"]) == cli.EXIT_OK
    assert "no usable control cases" in capsys.readouterr().err
    rep = json.loads(next((tmp_path / "reports").glob("*.json")).read_text(encoding="utf-8"))
    assert "self-check skipped" in rep["config"]["judges"]["judge_without_controls"]["warnings"][0]


def test_sample_keeps_paired_cases_together():
    from evals import datasets as ds
    cases = [ds.GoldenCase(id=f"p{i}-{j}", input={"group": f"g{i}"}, expected=[{"value": 1, "source": "construction"}],
                           basis="b") for i in range(5) for j in range(2)]
    s = ds.EvalSet(name="screening", version=1, description="", author="", created_on="", metrics={}, cases=cases)
    picked = runner.select_cases(s, runner.Opts(sample=3))
    groups = {}
    for c in picked:
        groups.setdefault(c.input["group"], []).append(c.id)
    assert all(len(v) == 2 for v in groups.values())
