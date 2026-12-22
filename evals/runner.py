"""Run evaluation sets: estimate and spend limit, concurrency, failure accounting (research R11, R14).

Imports nothing from `app` at module level; sets import the app lazily, after `isolation.isolate()`.
"""
from __future__ import annotations

import asyncio
import importlib
import inspect
import json
import os
import random
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import datasets as ds

PRICES = Path(__file__).resolve().parent / "prices.json"
INCOMPLETE_SHARE = 0.10  # more than this share of cases failing to run makes a set incomplete


@dataclass
class Opts:
    sample: int | None = None
    repeats: int = 5
    allow_spend: bool = False
    estimate_only: bool = False
    seed: int = 7
    with_llm_score: bool = False


@dataclass
class MetricResult:
    name: str
    value: float | None
    successes: int | None = None  # for rates: numerator, so a Wilson interval can be attached
    n: int | None = None
    unverified: bool = False      # judge-based: shown, never decides pass or fail (FR-023)
    note: str = ""
    target: float | None = None
    direction: str | None = None
    tolerance: float | None = None
    passed: bool | None = None
    ci: tuple[float, float] | None = None


@dataclass
class SetResult:
    name: str
    metrics: list[MetricResult] = field(default_factory=list)
    failing: list[dict] = field(default_factory=list)      # cases that ran but missed expectations
    cases_total: int = 0
    cases_failed_to_run: int = 0
    errors: list[dict] = field(default_factory=list)       # cases that could not run (provider failure etc.)
    extra: dict = field(default_factory=dict)
    duration_s: float = 0.0
    status: str = ""
    case_ids: list[str] = field(default_factory=list)


class SpendLimitExceeded(Exception):
    pass


class Context:
    """Passed to each set: concurrency control, call counting and per-case trace spans (specs/006)."""

    def __init__(self, concurrency: int, run_id: str = "", set_name: str = ""):
        self.sem = asyncio.Semaphore(max(1, concurrency))
        self.calls_made = 0
        self.calls_failed = 0
        self.run_id = run_id
        self.set_name = set_name
        self._cases: dict[str, object] = {}
        self.case_records: dict[str, dict] = {}   # set -> case_id -> trace ids, times, result, reason (specs/007)

    def case(self, case):
        """Context manager: work inside it (AI calls included) is traced under this case's own trace."""
        from app import tracing
        if case.id not in self._cases:
            self._cases[case.id] = tracing.eval_case(self.set_name, case.id, self.run_id, case.expected_value)
        return self._cases[case.id].activate()

    def end_cases(self, result: "SetResult") -> None:
        failed, broken = {}, {}
        for f in result.failing:
            failed.setdefault(f["id"], f.get("reason", ""))
        for e in result.errors:
            broken.setdefault(e["id"], e.get("reason", ""))
        recs = self.case_records.setdefault(result.name, {})
        for cid in result.case_ids or list(self._cases):
            span = self._cases.get(cid)
            res = "could_not_run" if cid in broken else "failed" if cid in failed else "passed"
            if span is not None:
                span.end(res)
            recs[cid] = {"result": res, "reason": broken.get(cid) or failed.get(cid) or "",
                         "trace_id": getattr(span, "trace_id", ""), "span_id": getattr(span, "span_id", ""),
                         "start": getattr(span, "start", None), "end": getattr(span, "end_time", None)}
        self._cases = {}

    async def call(self, fn, *args, **kwargs):
        """Run one AI call (async or sync) under the concurrency limit; counts it."""
        async with self.sem:
            self.calls_made += 1
            try:
                if inspect.iscoroutinefunction(fn):
                    return await fn(*args, **kwargs)
                return await asyncio.to_thread(fn, *args, **kwargs)
            except Exception:
                self.calls_failed += 1
                raise

    async def each(self, items, fn):
        """Run `fn(item)` for every item concurrently; returns results in order (exceptions returned, not raised)."""
        return await asyncio.gather(*(fn(i) for i in items), return_exceptions=True)


# ---------------------------------------------------------------- registry

def load_set(name: str):
    """Return the set object exported as SET by evals.sets.<name>."""
    if name not in ds.SET_NAMES:
        raise ds.DatasetError(f"unknown evaluation set '{name}'")
    try:
        mod = importlib.import_module(f"evals.sets.{name}")
    except ModuleNotFoundError as e:
        if e.name == f"evals.sets.{name}":
            raise ds.DatasetError(f"evaluation set '{name}' is not implemented yet") from e
        raise
    return mod.SET


# ---------------------------------------------------------------- estimate

def step_model(step: str) -> str:
    if step == "llm_score":
        return os.getenv("ATS_LLM_MODEL", "claude-haiku-4-5-20251001")
    if step in ("review", "plausibility"):
        return os.getenv("ATS_GROQ_MODEL", "openai/gpt-oss-120b")
    if step == "judge":
        return os.getenv("EVAL_JUDGE_MODEL", "claude-haiku-4-5-20251001")
    return os.getenv(f"LLM_MODEL_{step.removeprefix('interview_').upper()}", "default")


def estimate_cost(calls_by_step: dict[str, int], prices: dict | None = None) -> float:
    prices = prices or json.loads(PRICES.read_text(encoding="utf-8"))
    total = 0.0
    for step, n in calls_by_step.items():
        tok = prices["tokens_per_call"].get(step, {"input": 2000, "output": 500})
        price = prices["models"].get(step_model(step), prices["models"]["default"])
        total += n * (tok["input"] * price["input"] + tok["output"] * price["output"]) / 1_000_000
    return round(total, 4)


def spend_limit() -> float:
    try:
        return float(os.getenv("EVAL_SPEND_LIMIT_USD", "5"))
    except ValueError:
        return 5.0


# ---------------------------------------------------------------- status

def apply_targets(result: SetResult, metrics_def: dict[str, ds.Metric]) -> None:
    from . import metrics as m
    for mr in result.metrics:
        md = metrics_def.get(mr.name)
        if md:
            mr.target, mr.direction, mr.tolerance = md.target, md.direction, md.tolerance
            mr.passed = md.passes(mr.value)
        if mr.successes is not None and mr.n:
            mr.ci = m.wilson_interval(mr.successes, mr.n)


def decide_status(result: SetResult) -> str:
    if result.cases_total and result.cases_failed_to_run / result.cases_total > INCOMPLETE_SHARE:
        return "incomplete"
    if any(mr.passed is False and not mr.unverified for mr in result.metrics):
        return "failed"
    return "passed"


# ---------------------------------------------------------------- run

def select_cases(evalset: ds.EvalSet, opts: Opts) -> list[ds.GoldenCase]:
    cases = evalset.active
    if opts.sample and opts.sample < len(cases):
        picked = random.Random(opts.seed).sample(cases, opts.sample)
        # Cases that only make sense together (e.g. a duplicate pair) share input["group"]: keep whole groups.
        groups = {c.input.get("group") for c in picked if isinstance(c.input, dict) and c.input.get("group")}
        keep = {c.id for c in picked}
        cases = [c for c in cases if c.id in keep or (isinstance(c.input, dict) and c.input.get("group") in groups)]
    return cases


async def _run_one(set_obj, evalset, cases, opts, ctx) -> SetResult:
    start = time.perf_counter()
    result = await set_obj.run(cases, opts, ctx)
    result.duration_s = round(time.perf_counter() - start, 1)
    result.cases_total = result.cases_total or len(cases)
    result.case_ids = [c.id for c in cases]
    apply_targets(result, evalset.metrics)
    result.status = decide_status(result)
    return result


def plan(set_names: list[str], opts: Opts, root: Path | None = None):
    """Load datasets and set objects, and estimate calls. Raises DatasetError on bad data."""
    planned = []
    calls: dict[str, int] = {}
    for name in set_names:
        evalset = ds.load(name, root)
        set_obj = load_set(name)
        cases = select_cases(evalset, opts)
        for step, n in set_obj.estimate_calls(cases, opts).items():
            calls[step] = calls.get(step, 0) + n
        planned.append((name, set_obj, evalset, cases))
    return planned, calls


def execute(planned, opts: Opts, run_id: str = "") -> tuple[list[SetResult], Context]:
    ctx = Context(int(os.getenv("EVAL_CONCURRENCY", "3") or 3), run_id=run_id)

    async def main():
        out = []
        for name, set_obj, evalset, cases in planned:
            ctx.set_name = name
            result = await _run_one(set_obj, evalset, cases, opts, ctx)
            ctx.end_cases(result)
            out.append(result)
        return out
    return asyncio.run(main()), ctx
