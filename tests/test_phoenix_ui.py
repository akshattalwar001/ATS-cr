"""Phoenix datasets, experiments and annotations (specs/007), with a stub client. Offline."""
import json
from types import SimpleNamespace

import pytest

from app import phoenix_ui, tracing
from evals import datasets as ds
from evals.runner import Context, SetResult


class Stub:
    """Records every call; mimics the shapes the module reads."""

    def __init__(self, existing=None, fail=None):
        self.calls = []
        self.existing = existing or {}
        self.fail = fail
        stub = self

        class Datasets:
            def get_dataset(self, *, dataset):
                stub.calls.append(("get_dataset", dataset))
                if dataset in stub.existing:
                    return stub.existing[dataset]
                raise ValueError("not found")

            def create_dataset(self, **kw):
                stub.calls.append(("create_dataset", kw))
                ex = [{"id": f"ex{i}", "metadata": m} for i, m in enumerate(kw["metadata"])]
                d = {"id": "ds1", "examples": ex}
                stub.existing[kw["name"]] = d
                return d

        class Experiments:
            def create(self, **kw):
                if stub.fail == "experiment":
                    raise RuntimeError("phoenix down")
                stub.calls.append(("create_experiment", kw))
                return {"id": "exp1"}

            def log_run(self, **kw):
                stub.calls.append(("log_run", kw))
                return {"id": f"run-{kw['dataset_example_id']}"}

            def log_evaluation(self, **kw):
                stub.calls.append(("log_evaluation", kw))

            def get_experiment_url(self, *, dataset_id, experiment_id):
                return f"http://phoenix/datasets/{dataset_id}/compare?experimentId={experiment_id}"

        class Spans:
            def log_span_annotations(self, *, span_annotations):
                stub.calls.append(("span_annotations", list(span_annotations)))

            def add_span_annotation(self, **kw):
                stub.calls.append(("add_span_annotation", kw))

        self.datasets, self.experiments, self.spans = Datasets(), Experiments(), Spans()

    def of(self, name):
        return [c[1] for c in self.calls if c[0] == name]


@pytest.fixture
def stub():
    s = Stub()
    phoenix_ui.set_client(s)
    yield s
    phoenix_ui.set_client(None)


def _cases(n=3):
    return [ds.GoldenCase(id=f"c{i}", input={"question": f"Q{i}"}, expected=[{"value": "correct", "source": "construction"}],
                          basis="written to be correct") for i in range(n)]


def _planned(cases, version=1):
    evalset = ds.EvalSet(name="interview_grader", version=version, description="", author="", created_on="",
                         metrics={}, cases=cases)
    return [("interview_grader", None, evalset, cases)]


def _rep(status="failed", per_case=None):
    return {"run_id": "20261222-170000-interview_grader", "config": {"datasets": {"interview_grader": 1}},
            "results": {"interview_grader": {"status": status, "extra": {"per_case": per_case or {}}}}}


def _records():
    return {"interview_grader": {
        "c0": {"result": "passed", "reason": "", "trace_id": "a" * 32, "span_id": "b" * 16},
        "c1": {"result": "failed", "reason": "graded incorrect", "trace_id": "c" * 32, "span_id": "d" * 16},
        "c2": {"result": "could_not_run", "reason": "rate limited", "trace_id": "", "span_id": ""}}}


def test_off_without_url(monkeypatch):
    phoenix_ui.set_client(None)
    monkeypatch.delenv("ATS_PHOENIX_URL", raising=False)
    assert not phoenix_ui.enabled()
    assert "not configured" in phoenix_ui.record_run(_rep(), _planned(_cases()), {})["_"]["status"]


def test_record_run_creates_dataset_experiment_runs_and_evaluations(stub):
    out = phoenix_ui.record_run(_rep(per_case={"verdict_agreement": {"c0": 1, "c1": 0}}), _planned(_cases()), _records())
    assert out["interview_grader"]["url"].startswith("http://phoenix/") and out["interview_grader"]["runs"] == 3
    created = stub.of("create_dataset")[0]
    assert created["name"] == "ats-eval-interview_grader-v1"
    assert [m["case_id"] for m in created["metadata"]] == ["c0", "c1", "c2"]
    assert stub.of("create_experiment")[0]["experiment_name"] == "20261222-170000-interview_grader"
    runs = {r["dataset_example_id"]: r for r in stub.of("log_run")}
    assert runs["ex0"]["trace_id"] == "a" * 32 and runs["ex0"]["error"] is None
    assert runs["ex2"]["trace_id"] is None and runs["ex2"]["error"] == "rate limited"
    evals = stub.of("log_evaluation")
    results = {e["experiment_run_id"]: e for e in evals if e["name"] == "result"}
    assert results["run-ex1"]["label"] == "failed" and results["run-ex1"]["score"] == 0.0
    assert {e["score"] for e in evals if e["name"] == "verdict_agreement"} == {1.0, 0.0}


def test_annotations_only_for_traced_cases(stub):
    phoenix_ui.record_run(_rep(), _planned(_cases()), _records())
    anns = stub.of("span_annotations")[0]
    assert [a["span_id"] for a in anns] == ["b" * 16, "d" * 16]
    assert anns[1]["result"]["label"] == "failed" and anns[1]["annotator_kind"] == "CODE"


def test_existing_dataset_version_is_reused(stub):
    phoenix_ui.record_run(_rep(), _planned(_cases()), _records())
    phoenix_ui.record_run(_rep(), _planned(_cases()), _records())
    assert len(stub.of("create_dataset")) == 1 and len(stub.of("create_experiment")) == 2
    phoenix_ui.record_run(_rep(), _planned(_cases(), version=2), _records())
    assert stub.of("create_dataset")[-1]["name"] == "ats-eval-interview_grader-v2"


def test_phoenix_failure_returns_status_and_never_raises(stub):
    stub.fail = "experiment"
    out = phoenix_ui.record_run(_rep(), _planned(_cases()), _records())
    assert "phoenix down" in out["interview_grader"]["status"]


def test_recruiter_annotation_has_no_personal_data(stub):
    app = SimpleNamespace(trace_span_id="e" * 16, candidate=SimpleNamespace(name="Pat Example", email="pat@example.com"),
                          notes="private recruiter note")
    phoenix_ui.annotate_decision(app, "shortlist", "overturned", "hold")
    body = stub.of("add_span_annotation")[0]
    assert body["span_id"] == "e" * 16 and body["annotator_kind"] == "HUMAN" and body["label"] == "overturned"
    assert body["metadata"] == {"kind": "shortlist", "new_status": "hold"}
    dump = json.dumps(body)
    assert "Pat" not in dump and "example.com" not in dump and "private" not in dump


def test_recruiter_annotation_skipped_without_trace(stub):
    phoenix_ui.annotate_decision(SimpleNamespace(trace_span_id=""), "rejection", "confirmed", "rejected")
    assert stub.of("add_span_annotation") == []


def test_session_ids_and_current_ids_on_spans():
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    exp = InMemorySpanExporter()
    tracing.reset()
    tracing.setup(exporter=exp, processor="simple")
    with tracing.application_span(7):
        tid, sid = tracing.current_ids()
    with tracing.interview_span("evaluate", 9):
        pass
    tracing.reset()
    spans = {s.name: s for s in exp.get_finished_spans()}
    assert spans[tracing.ROOT_APPLICATION].attributes["session.id"] == "application-7"
    assert spans["ats.interview.evaluate"].attributes["session.id"] == "interview-9"
    assert len(tid) == 32 and len(sid) == 16
    assert tracing.current_ids() == ("", "")


def test_runner_keeps_case_records():
    tracing.reset()
    ctx = Context(1, run_id="r", set_name="s")
    c = _cases(2)
    for case in c:
        with ctx.case(case):
            pass
    ctx.end_cases(SetResult(name="s", case_ids=["c0", "c1"], failing=[{"id": "c1", "reason": "wrong"}]))
    rec = ctx.case_records["s"]
    assert rec["c0"]["result"] == "passed" and rec["c1"] == {**rec["c1"], "result": "failed", "reason": "wrong"}


def test_per_case_metrics_become_scored_trace_annotations(stub):
    phoenix_ui.record_run(_rep(per_case={"verdict_agreement": {"c0": 1, "c1": 0}}), _planned(_cases()), _records())
    anns = stub.of("span_annotations")[0]
    scored = {(a["span_id"], a["result"]["score"]) for a in anns if a["name"] == "verdict_agreement"}
    assert scored == {("b" * 16, 1.0), ("d" * 16, 0.0)}
