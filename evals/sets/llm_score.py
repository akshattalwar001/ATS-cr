"""Optional second-opinion score (spec 005 US4, T046).

Calls `llm.llm_score(masked, job)` --repeats times per synthetic resume. Each resume was built for a fit tier whose
rule score lands in the tier's band, so a sound second opinion should usually land in the same band. Outcomes of
each call come from the product's own `ai_call` records in the temporary database, which separate an unreadable
answer from a provider failure without changing what `llm_score` returns.
"""
from __future__ import annotations

from .. import metrics as m
from ..runner import MetricResult, SetResult
from ._resume import job_ns, masked_text

SPREAD_TOLERANCE = 15


def _outcome_counts() -> dict:
    try:
        from sqlalchemy import func, select
        from app.db import SessionLocal
        from app.models import AICall
        with SessionLocal() as db:
            rows = db.execute(select(AICall.outcome, func.count()).where(AICall.step == "llm_score")
                              .group_by(AICall.outcome)).all()
        return {o: n for o, n in rows}
    except Exception:
        return {}


class LlmScoreSet:
    name = "llm_score"
    steps = ["llm_score"]
    judges: list[str] = []

    def estimate_calls(self, cases, opts) -> dict:
        return {"llm_score": len(cases) * opts.repeats}

    def fingerprints(self) -> dict:
        from app import llm
        from ..fingerprint import fingerprint
        return {"llm_score": {"model": llm.MODEL, "fingerprint": fingerprint(llm._llm_score, llm.MODEL)}}

    async def run(self, cases, opts, ctx) -> SetResult:
        from app import llm
        from app.scoring import rule_score
        if not llm.llm_available():
            r = SetResult(name=self.name, cases_failed_to_run=len(cases))
            r.errors = [{"id": c.id, "reason": "no ANTHROPIC_API_KEY: second-opinion score not run"} for c in cases]
            return r
        before = _outcome_counts()

        async def one(c):
            job = job_ns(c.input["job"])
            masked = masked_text(c)
            with ctx.case(c):
                scores = [await ctx.call(llm.llm_score, masked, job) for _ in range(opts.repeats)]
            return {"scores": [s["score"] for s in scores if s], "rule": rule_score(masked, job)["score"]}
        outs = await ctx.each(cases, one)
        after = _outcome_counts()
        delta = {k: after.get(k, 0) - before.get(k, 0) for k in set(after) | set(before)}
        return self.score(cases, outs, delta, SetResult(name=self.name))

    def score(self, cases, outs, outcomes, result: SetResult) -> SetResult:
        in_band = n = 0
        diffs, per_case = [], {}
        for c, o in zip(cases, outs):
            if isinstance(o, Exception) or not isinstance(o, dict) or not o["scores"]:
                result.cases_failed_to_run += 1
                result.errors.append({"id": c.id, "reason": "no usable score" if isinstance(o, dict)
                                      else f"{type(o).__name__}: {str(o)[:120]}"})
                continue
            n += 1
            band = c.expected_value
            mean = sum(o["scores"]) / len(o["scores"])
            ok = band["low"] <= mean <= band["high"]
            in_band += ok
            per_case[c.id] = int(ok)
            diffs.append(abs(mean - o["rule"]))
            if not ok:
                result.failing.append({"id": c.id, "reason": f"mean score {mean:.0f} outside intended band "
                                       f"{band['low']}-{band['high']} ({c.input['tier']})"})
            sp = m.spread(o["scores"])
            if sp["range"] > SPREAD_TOLERANCE:
                result.failing.append({"id": c.id, "reason": f"scores varied by {sp['range']:.0f} across repeats: {o['scores']}"})
        total = sum(outcomes.values())
        unreadable = outcomes.get("unreadable", 0)
        result.metrics = [
            MetricResult("share_in_band", in_band / n if n else None, successes=in_band, n=n),
            MetricResult("mean_abs_diff_from_rule", sum(diffs) / len(diffs) if diffs else None,
                         note="information only"),
            MetricResult("unreadable_rate", unreadable / total if total else None, successes=unreadable, n=total),
        ]
        result.extra["per_case"] = {"share_in_band": per_case}
        result.extra["outcomes"] = outcomes
        return result


SET = LlmScoreSet()
