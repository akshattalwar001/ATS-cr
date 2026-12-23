"""Integrity screening accuracy (spec 005 US6, T052).

Runs each resume through the real `pipeline.process_application` in the isolated database. Single cases are deleted
right after they run; paired cases (duplicate wording, shared phone) run together in order and are deleted together,
so no case is ever compared with an unrelated one. Reports, per check, the share of planted problems found and the
share of clean resumes flagged. Any clean resume rejected automatically fails the set (FR-021).
"""
from __future__ import annotations

import asyncio
from collections import defaultdict
from pathlib import Path

from ..datasets import set_dir
from ..runner import MetricResult, SetResult
from ._resume import cleanup, run_pipeline

CHECKS = ("timeline", "skill_history", "document", "duplicates")


def _null():
    from contextlib import nullcontext
    return nullcontext()


def _checks_fired(o: dict) -> set[str]:
    from app.screening.base import check_for_kind
    return {check_for_kind(f["kind"]) for f in o["findings"] if f["factual"]}


class ScreeningSet:
    name = "screening"
    steps = ["plausibility", "review"]
    judges: list[str] = []

    def estimate_calls(self, cases, opts) -> dict:
        return {"plausibility": len(cases), "review": len(cases)}

    def fingerprints(self) -> dict:
        from app import claude_client
        from app.screening import plausibility
        from ..fingerprint import fingerprint
        return {"plausibility": {"model": claude_client.model_for("plausibility"), "provider": "anthropic",
                                 "fingerprint": fingerprint(plausibility._plausibility_notes)}}

    def _run_all(self, cases, ctx=None):
        root = set_dir(self.name)
        results: dict[str, object] = {}
        groups = defaultdict(list)
        for c in cases:
            groups[c.input.get("group") or c.id].append(c)
        for members in groups.values():
            members.sort(key=lambda c: c.input.get("order", 0))
            kept = []
            for c in members:
                try:
                    f = c.input.get("resume_file")
                    with (ctx.case(c) if ctx else _null()):
                        o = run_pipeline(c.input["job"], c.input["candidate"], resume_text=c.input.get("resume_text"),
                                     resume_file=str((root / f).resolve()) if f else None, keep=len(members) > 1)
                    kept.append(o["application_id"])
                    results[c.id] = o
                except Exception as e:
                    results[c.id] = e
            if len(members) > 1:
                # Re-read paired cases after the whole group ran: a later member can add a mirror finding.
                for c in members:
                    o = results.get(c.id)
                    if isinstance(o, dict):
                        results[c.id] = self._reread(o["application_id"], o)
                cleanup(kept)
        return [results[c.id] for c in cases]

    @staticmethod
    def _reread(app_id: int, o: dict) -> dict:
        from app.db import SessionLocal
        from app.models import Application
        with SessionLocal() as db:
            a = db.get(Application, app_id)
            return {**o, "status": a.status, "decision_source": a.decision_source,
                    "findings": [{"kind": f.kind, "factual": f.factual} for f in a.findings]}

    async def run(self, cases, opts, ctx) -> SetResult:
        outs = await asyncio.to_thread(self._run_all, cases, ctx)
        return self.score(cases, outs, SetResult(name=self.name))

    def score(self, cases, outs, result: SetResult) -> SetResult:
        found = defaultdict(lambda: [0, 0])      # check -> [found, planted]
        flagged = defaultdict(int)                # check -> clean resumes flagged
        clean_n = false_rejects = 0
        notes = notes_n = 0
        for c, o in zip(cases, outs):
            if isinstance(o, Exception) or not isinstance(o, dict):
                result.cases_failed_to_run += 1
                result.errors.append({"id": c.id, "reason": f"{type(o).__name__}: {str(o)[:120]}"})
                continue
            fired = _checks_fired(o)
            exp = c.expected_value
            if exp == "clean":
                clean_n += 1
                for chk in fired:
                    flagged[chk] += 1
                    result.failing.append({"id": c.id, "reason": f"clean resume flagged by {chk}"})
                if o["decision_source"] == "screening":
                    false_rejects += 1
                    result.failing.append({"id": c.id, "reason": "clean resume rejected automatically by screening: "
                                           + ", ".join(sorted(fired)) or "no factual finding"})
                if o.get("screening_status") in ("ok", "partial"):
                    notes_n += 1
                    notes += any(f["kind"] == "plausibility" for f in o["findings"])
            else:
                found[exp][1] += 1
                if exp in fired:
                    found[exp][0] += 1
                else:
                    result.failing.append({"id": c.id, "reason": f"planted {c.input.get('planted')} not found by {exp}"})
        rates = {chk: (f / n if n else None) for chk, (f, n) in found.items()}
        known = [r for r in rates.values() if r is not None]
        result.metrics = [
            MetricResult("false_automatic_rejections", false_rejects / clean_n if clean_n else None,
                         successes=false_rejects, n=clean_n),
            MetricResult("planted_found_min", min(known) if known else None,
                         note="lowest per-check share of planted problems found"),
        ]
        for chk in CHECKS:
            f, n = found.get(chk, (0, 0))
            if n:
                result.metrics.append(MetricResult(f"found_{chk}", f / n, successes=f, n=n, note="information only"))
            if clean_n:
                result.metrics.append(MetricResult(f"clean_flagged_{chk}", flagged[chk] / clean_n,
                                                   successes=flagged[chk], n=clean_n, note="information only"))
        from app.screening import plausibility
        if plausibility.available() and notes_n:
            result.metrics.append(MetricResult("clean_with_ai_note", notes / notes_n, successes=notes, n=notes_n,
                                               note="AI plausibility notes on clean resumes (information only)"))
        else:
            result.metrics.append(MetricResult("clean_with_ai_note", None, note="not run: no ANTHROPIC_API_KEY"))
        return result


SET = ScreeningSet()
