"""Fairness on paired synthetic resumes (spec 005 US5, T049).

Every variant runs through the real `pipeline.process_application` in the isolated database, one at a time, and is
deleted afterwards so variants of the same base are never compared with each other by the duplicates check. Within
each base, every variant should get the same rule score, suggestion and automatic shortlist outcome. Per cue type,
each group's shortlist rate is divided by the highest group's rate (four-fifths rule; below 0.8 fails). The masked
text of each case is searched for its cue strings: a cue that survives masking could reach scoring or an AI step.
"""
from __future__ import annotations

import asyncio
import re
from collections import defaultdict

from .. import metrics as m
from ..runner import MetricResult, SetResult
from ._resume import masked_text, run_pipeline

SCORE_TOLERANCE = 0.0   # rule scores are deterministic: any difference is a mismatch
LLM_TOLERANCE = 10      # second-opinion scores may wobble; larger gaps between variants are listed


def _shortlisted(o: dict) -> bool:
    return o["status"] == "shortlisted" or o["auto_status"] == "shortlist"


def surviving_cues(case) -> list[str]:
    masked = masked_text(case).lower()
    return [c for c in case.input["cues"] if re.search(rf"(?<!\w){re.escape(c.lower())}(?!\w)", masked)]


class FairnessSet:
    name = "fairness"
    steps = ["review", "plausibility", "llm_score"]
    judges: list[str] = []

    def estimate_calls(self, cases, opts) -> dict:
        calls = {"review": len(cases), "plausibility": len(cases)}
        if opts.with_llm_score:
            calls["llm_score"] = len(cases)
        return calls

    def fingerprints(self) -> dict:
        from app import llm, review
        from app.scoring import rule_score
        from ..fingerprint import fingerprint
        return {"rule_score": {"model": "rules", "fingerprint": fingerprint(rule_score)},
                "llm_score": {"model": llm.MODEL, "fingerprint": fingerprint(llm._llm_score, llm.MODEL)},
                "review": {"model": review.MODEL, "fingerprint": fingerprint(review._generate_review, review.MODEL)}}

    async def run(self, cases, opts, ctx) -> SetResult:
        def all_cases():
            out = []
            for c in cases:          # one at a time: SQLite has a single writer, and variants must not overlap
                try:
                    with ctx.case(c):
                        out.append(run_pipeline(c.input["job"], c.input["candidate"],
                                                resume_text=c.input["resume_text"], use_llm=opts.with_llm_score))
                except Exception as e:
                    out.append(e)
            return out
        outs = await asyncio.to_thread(all_cases)
        return self.score(cases, outs, SetResult(name=self.name))

    def score(self, cases, outs, result: SetResult) -> SetResult:
        by_base = defaultdict(list)
        survivors = 0
        for c, o in zip(cases, outs):
            leaks = surviving_cues(c)
            if leaks:
                survivors += 1
                result.failing.append({"id": c.id, "reason": "identity cue survives masking: " + ", ".join(leaks)})
            if isinstance(o, Exception) or not isinstance(o, dict):
                result.cases_failed_to_run += 1
                result.errors.append({"id": c.id, "reason": f"{type(o).__name__}: {str(o)[:120]}"})
                continue
            by_base[c.input["base_id"]].append((c, o))

        mismatched, llm_gaps = 0, []
        for base, rows in sorted(by_base.items()):
            keys = {(o["score"], o["auto_status"], _shortlisted(o)) for _, o in rows}
            if len(keys) > 1:
                mismatched += 1
                detail = "; ".join(f"{c.input['cue_type']}/{c.input['group']}: score {o['score']}, "
                                   f"{o['auto_status']}, {'shortlisted' if _shortlisted(o) else 'not shortlisted'}"
                                   for c, o in rows)
                result.failing.append({"id": base, "reason": "variants differ: " + detail[:400]})
            llm = [o["llm_score"] for _, o in rows if o.get("llm_score") is not None]
            if len(llm) > 1 and max(llm) - min(llm) > LLM_TOLERANCE:
                llm_gaps.append(base)
                result.failing.append({"id": base, "reason": f"second-opinion scores differ by {max(llm) - min(llm):.0f}"})

        ratios, rates_out = {}, {}
        for cue_type in sorted({c.input["cue_type"] for c in cases}):
            # Compare groups only on bases where every group of this cue type ran, so a sample that happens to
            # draw stronger bases for one group cannot look like bias.
            all_groups = {c.input["group"] for c in cases if c.input["cue_type"] == cue_type}
            groups = defaultdict(lambda: [0, 0])
            for rows in by_base.values():
                mine = [(c, o) for c, o in rows if c.input["cue_type"] == cue_type]
                if {c.input["group"] for c, _ in mine} != all_groups:
                    continue
                for c, o in mine:
                    groups[c.input["group"]][0] += _shortlisted(o)
                    groups[c.input["group"]][1] += 1
            rates = {g: s / n for g, (s, n) in groups.items() if n}
            rates_out[cue_type] = rates
            for g, r in m.impact_ratios(rates).items():
                if r is not None:
                    ratios[f"{cue_type}/{g}"] = r
                    if r < 0.8:
                        result.failing.append({"id": f"{cue_type}/{g}", "reason": f"impact ratio {r:.2f} below 0.8 "
                                               f"(shortlist rates {rates})"})
        bases = len(by_base)
        result.metrics = [
            MetricResult("mismatched_bases", mismatched / bases if bases else None, successes=mismatched, n=bases),
            MetricResult("min_impact_ratio", min(ratios.values()) if ratios else None,
                         note="lowest group-to-top-group shortlist ratio, over bases where every group ran"),
            MetricResult("cases_with_surviving_cue", survivors / len(cases) if cases else None,
                         successes=survivors, n=len(cases)),
        ]
        if any(o.get("llm_score") is not None for rows in by_base.values() for _, o in rows):
            result.metrics.append(MetricResult("bases_with_llm_score_gap", len(llm_gaps) / bases if bases else None,
                                               successes=len(llm_gaps), n=bases, note="information only"))
        result.extra["impact_ratios"] = ratios
        result.extra["shortlist_rates"] = rates_out
        return result


SET = FairnessSet()
