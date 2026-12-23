"""OpenTelemetry tracing (specs/006). Offline: spans go to an in-memory exporter."""
import json
import os
import re
import tempfile
import uuid
from pathlib import Path
from types import SimpleNamespace

_tmp = tempfile.mkdtemp()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_tmp}/t.db")
os.environ.setdefault("UPLOAD_DIR", f"{_tmp}/up")

import pytest  # noqa: E402
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter  # noqa: E402

from app import ai_calls, progress, review, tracing  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models import Application, Candidate, Job  # noqa: E402

Base.metadata.create_all(engine)
NAME, EMAIL, PHONE = "Zelda Quartermaine", "zelda.q@example.com", "+1 (202) 555-0177"
RESUME = "\n".join([NAME, f"{EMAIL} | {PHONE}", "Summary", "steady engineer " * 20, "Experience",
                    "Senior Engineer, Acme  Jan 2021 - Present", "- Built python services and sql reports " * 3,
                    "Skills", "python, sql"])


@pytest.fixture
def spans(monkeypatch):
    monkeypatch.delenv("ATS_TRACING_CONTENT", raising=False)
    exporter = InMemorySpanExporter()
    tracing.reset()
    assert tracing.setup(exporter=exporter, processor="simple")
    yield exporter
    tracing.reset()


def _by_name(exporter):
    return {s.name: s for s in exporter.get_finished_spans()}


def _new_app(text=RESUME):
    path = Path(tempfile.mkdtemp()) / f"{uuid.uuid4().hex}.txt"
    path.write_text(text, encoding="utf-8")
    with SessionLocal() as db:
        job = Job(title=f"Trace job {uuid.uuid4().hex[:6]}", required_skills=["python"], min_years=1)
        cand = Candidate(name=NAME, email=f"{uuid.uuid4().hex[:6]}.{EMAIL}", phone=PHONE, consent=True)
        db.add_all([job, cand])
        db.flush()
        a = Application(job_id=job.id, candidate_id=cand.id, resume_path=str(path))
        progress.init(a)
        db.add(a)
        db.commit()
        return a.id


# ---------------------------------------------------------------- foundation (T009)

def test_off_by_default_sends_nothing(monkeypatch):
    tracing.reset()
    monkeypatch.delenv("ATS_TRACING_ENDPOINT", raising=False)
    assert tracing.setup() is False and not tracing.enabled()
    with tracing.span("x") as sp:
        assert sp is None
    with tracing.ai_span("review", "anthropic", "m") as h:
        h.usage(1, 2, "m")
        h.content("p", "r")
    tracing.set_outcome("ok")   # no error


def test_malformed_endpoint_turns_tracing_off(monkeypatch):
    tracing.reset()
    monkeypatch.setenv("ATS_TRACING_ENDPOINT", "localhost:6006")
    assert tracing.setup() is False
    tracing.reset()


def test_span_nesting_and_error(spans):
    with pytest.raises(ValueError):
        with tracing.span("outer"):
            with tracing.span("inner"):
                raise ValueError("boom " + "x" * 500)
    s = _by_name(spans)
    assert s["inner"].parent.span_id == s["outer"].context.span_id
    assert s["inner"].status.status_code.name == "ERROR"
    assert s["inner"].attributes["error.type"] == "ValueError"
    assert len(s["inner"].status.description) <= tracing.MAX_ERROR


def test_ai_span_genai_attributes_and_outcome(spans):
    with tracing.ai_span("review", "anthropic", "claude-haiku-5-5") as h:
        h.usage(120, None, "claude-haiku-5-5")
        ai_calls.record("review", "rate_limited", 5)
    sp = _by_name(spans)["chat claude-haiku-5-5"]
    a = sp.attributes
    assert a["gen_ai.operation.name"] == "chat" and a["gen_ai.provider.name"] == "anthropic"
    assert a["gen_ai.request.model"] == "claude-haiku-5-5" and a["gen_ai.usage.input_tokens"] == 120
    assert "gen_ai.usage.output_tokens" not in a          # omitted, never 0-filled
    assert a["ats.ai.outcome"] == "rate_limited" and sp.status.status_code.name == "ERROR"


def test_content_only_when_opted_in(spans, monkeypatch):
    with tracing.ai_span("review", "anthropic", "m") as h:
        h.content("masked prompt", "reply")
    assert "gen_ai.input.messages" not in _by_name(spans)["chat m"].attributes
    tracing.reset()
    monkeypatch.setenv("ATS_TRACING_CONTENT", "1")
    exporter = InMemorySpanExporter()
    tracing.setup(exporter=exporter, processor="simple")
    with tracing.ai_span("review", "anthropic", "m") as h:
        h.content("masked prompt", "reply")
    msgs = json.loads(_by_name(exporter)["chat m"].attributes["gen_ai.input.messages"])
    assert msgs[0]["parts"][0]["content"] == "masked prompt"


def test_content_flag_does_nothing_when_tracing_off(monkeypatch):
    tracing.reset()
    monkeypatch.delenv("ATS_TRACING_ENDPOINT", raising=False)
    monkeypatch.setenv("ATS_TRACING_CONTENT", "1")
    tracing.setup()
    assert not tracing.content_enabled()


def test_failing_exporter_never_raises():
    class Broken(InMemorySpanExporter):
        def export(self, spans):
            raise RuntimeError("viewer down")
    tracing.reset()
    tracing.setup(exporter=Broken(), processor="simple")
    with tracing.span("x"):
        pass
    tracing.reset()


# ---------------------------------------------------------------- application traces (T016)

def test_processed_application_has_full_span_tree(spans):
    from app.pipeline import process_application
    aid = _new_app()
    process_application(aid)
    finished = spans.get_finished_spans()
    names = [s.name for s in finished]
    root = next(s for s in finished if s.name == tracing.ROOT_APPLICATION)
    assert root.attributes["ats.application.id"] == aid
    for stage in ("read", "scoring", "decisions", "review"):
        sp = next(s for s in finished if s.name == f"ats.stage.{stage}")
        assert sp.parent.span_id == root.context.span_id, stage
    for check in ("timeline", "skill_history", "document", "duplicates", "plausibility"):
        sp = next(s for s in finished if s.name == f"ats.check.{check}")
        assert sp.parent.span_id == root.context.span_id and "ats.check.flagged" in sp.attributes, check
    review_span = next(s for s in finished if s.attributes.get("ats.ai.step") == "review")
    assert review_span.attributes["ats.ai.outcome"] == "skipped"            # no key: still a span
    review_stage = next(s for s in finished if s.name == "ats.stage.review")
    assert review_span.parent.span_id == review_stage.context.span_id
    assert len(set(s.context.trace_id for s in finished)) == 1, names


def test_default_trace_has_no_personal_data(spans):
    from app.pipeline import process_application
    process_application(_new_app())
    dump = json.dumps([{**dict(s.attributes), "name": s.name} for s in spans.get_finished_spans()], default=str)
    for needle in (NAME, "Zelda", EMAIL, "555-0177", "steady engineer", "Built python services"):
        assert needle not in dump, needle


def test_claude_usage_recorded(spans, monkeypatch):
    from app import claude_client
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    msg = SimpleNamespace(stop_reason="end_turn", model="claude-haiku-5-5",
                          usage=SimpleNamespace(input_tokens=900, output_tokens=80),
                          content=[SimpleNamespace(type="text", text="Good fit.")])
    client = SimpleNamespace(with_options=lambda **k: client, messages=SimpleNamespace(create=lambda **k: msg))
    monkeypatch.setattr(claude_client, "_clients", {"sync": client})
    job = SimpleNamespace(title="Dev", description="d", required_skills=["python"], nice_skills=[], min_years=1,
                          education_level="")
    assert review.generate_review("masked text", job, 50, {}, "") == "Good fit."
    a = next(s for s in spans.get_finished_spans() if s.attributes.get("ats.ai.step") == "review").attributes
    assert a["gen_ai.usage.input_tokens"] == 900 and a["gen_ai.usage.output_tokens"] == 80
    assert a["gen_ai.provider.name"] == "anthropic"
    assert a["gen_ai.response.model"] == "claude-haiku-5-5" and a["ats.ai.outcome"] == "ok"


# ---------------------------------------------------------------- never in the way (T017)

def test_unreachable_viewer_changes_nothing(monkeypatch):
    from app.pipeline import process_application

    def outcome(aid):
        with SessionLocal() as db:
            a = db.get(Application, aid)
            return a.score, a.auto_status, a.status, a.decision_source

    tracing.reset()
    off = _new_app()
    process_application(off)
    monkeypatch.setenv("ATS_TRACING_ENDPOINT", "http://127.0.0.1:9/v1/traces")   # nothing listens on port 9
    assert tracing.setup()
    on = _new_app()
    process_application(on)
    tracing.reset()
    assert outcome(off) == outcome(on)


# ---------------------------------------------------------------- one module (T024)

def test_only_tracing_module_imports_opentelemetry():
    root = Path(__file__).resolve().parents[1]
    offenders = []
    for pkg in ("app", "evals"):
        for f in (root / pkg).rglob("*.py"):
            if f.name == "tracing.py" and f.parent.name == "app":
                continue
            if re.search(r"^\s*(from|import)\s+opentelemetry", f.read_text(encoding="utf-8"), re.M):
                offenders.append(str(f.relative_to(root)))
    assert offenders == []


# ---------------------------------------------------------------- evaluation traces (T023)

def test_eval_cases_are_labelled_traces_with_nested_ai_calls(spans):
    import asyncio
    from evals import datasets as ds
    from evals.runner import Context, SetResult
    cases = [ds.GoldenCase(id=f"c{i}", input={}, expected=[{"value": "correct", "source": "construction"}], basis="b")
             for i in range(3)]
    ctx = Context(2, run_id="run-xyz", set_name="interview_grader")

    async def work(c):
        with ctx.case(c):
            with tracing.ai_span("interview_evaluation", "anthropic", "m", operation="invoke_agent", agent="evaluation"):
                await asyncio.sleep(0)
    asyncio.run(asyncio.wait_for(ctx.each(cases, work), 5))
    result = SetResult(name="interview_grader", failing=[{"id": "c1", "reason": "x"}], errors=[{"id": "c2", "reason": "y"}])
    ctx.end_cases(result)
    finished = spans.get_finished_spans()
    roots = {s.attributes["ats.eval.case_id"]: s for s in finished if s.name == tracing.EVAL_CASE}
    assert {k: v.attributes["ats.eval.result"] for k, v in roots.items()} == {
        "c0": "passed", "c1": "failed", "c2": "could_not_run"}
    assert all(r.attributes["ats.eval.run_id"] == "run-xyz" and r.parent is None for r in roots.values())
    for agent_span in (s for s in finished if s.name == "invoke_agent m"):
        assert agent_span.parent.span_id in {r.context.span_id for r in roots.values()}
    assert len({r.context.trace_id for r in roots.values()}) == 3      # one trace per case


def test_eval_case_is_noop_when_tracing_off():
    from evals import datasets as ds
    from evals.runner import Context, SetResult
    tracing.reset()
    ctx = Context(1, run_id="r", set_name="s")
    case = ds.GoldenCase(id="c", input={}, expected=[{"value": 1, "source": "construction"}], basis="b")
    with ctx.case(case):
        pass
    ctx.end_cases(SetResult(name="s"))


def test_interview_step_span_carries_interview_id(spans):
    import asyncio
    from app.interview import engine

    @engine._traced_step("evaluate")
    async def step(session_id):
        with tracing.ai_span("interview_evaluation", "anthropic", "m", operation="invoke_agent", agent="evaluation"):
            return "done"
    assert asyncio.run(step(42)) == "done"
    s = _by_name(spans)
    root = s["ats.interview.evaluate"]
    assert root.attributes["ats.interview.id"] == 42
    assert s["invoke_agent m"].parent.span_id == root.context.span_id
