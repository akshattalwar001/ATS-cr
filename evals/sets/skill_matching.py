"""Skill matching by meaning versus keywords (spec 012 US7, FR-028; SC-001 to SC-004).

Calls the product's own `skill_matching.match_application` (the AI path) and `keyword_match` on the same masked
text. A skill labelled direct or components should be matched (direct or components); one labelled inferable
should be matched as inferred or better; one labelled absent should not be matched at all.
Only repeats whose method is "ai" count as AI results: a repeat that fell back to keywords (rate limit, timeout,
bad answer) is reported as an error and left out of every metric; a case with no AI repeat failed to run.
Metrics: recall of present skills for both methods and the gain (and the same counting inferable skills as true
matches), invented matches on absent skills, quotes the AI gave that were not found in the resume (dropped) and
matches kept without a verified quote (SC-002), stability of match types across repeats, how often fairness twins
score within 2 points, how often twins get the same match types, and the gap in match rate between groups.
"""
from __future__ import annotations

import os
import re
from collections import Counter

from ..runner import MetricResult, SetResult
from ._resume import job_ns, masked_text

FOUND = {"direct", "components"}
ANY_MATCH = {"direct", "components", "inferred"}
MIN_REPEATS = 2
_GROUP = re.compile(r"^\s*gender\s*:\s*(.+?)\s*$", re.I | re.M)


def _types(md: dict) -> dict:
    return {s["skill"]: (s["type"] if s.get("verified") else "none") for s in md.get("skills") or []}


def _quote_stats(md: dict) -> dict:
    """Quotes the AI gave (kept and dropped), why they were dropped, and matches kept without a verified quote."""
    kept = dropped = counted = 0
    reasons: Counter = Counter()
    for s in md.get("skills") or []:
        bad = s.get("discarded") or []
        why = s.get("discard_reasons") or []
        kept += len(s.get("quotes") or []) + len(s.get("inferred_from") or [])
        dropped += len(bad)
        reasons.update((why[i] if i < len(why) and why[i] else "not given") for i in range(len(bad)))
        counted += int(s.get("type", "none") != "none" and not s.get("verified"))
    return {"kept": kept, "dropped": dropped, "counted_unverified": counted, "reasons": dict(reasons)}


def _votes() -> int:
    """AI calls per match_application (majority voting, ATS_MATCH_VOTES; 1 = off)."""
    try:
        return max(1, int(os.environ.get("ATS_MATCH_VOTES", "3")))
    except ValueError:
        return 3


def _group(case) -> str:
    m = _GROUP.search(str(case.input.get("resume_text") or ""))
    return m.group(1).strip().lower() if m else ""


class SkillMatchingSet:
    name = "skill_matching"
    steps = ["skill_match"]
    judges: list[str] = []

    def estimate_calls(self, cases, opts) -> dict:
        return {"skill_match": len(cases) * max(opts.repeats, MIN_REPEATS) * _votes()}

    def fingerprints(self) -> dict:
        from app import claude_client, skill_matching
        from ..fingerprint import fingerprint
        model = claude_client.model_for("skill_match")
        return {"skill_match": {"model": model, "provider": "anthropic",
                                "fingerprint": fingerprint(skill_matching.match_application, model)}}

    async def run(self, cases, opts, ctx) -> SetResult:
        from app import claude_client, skill_library, skill_matching
        from app.db import SessionLocal
        from app.parser import parse_resume
        from app.scoring import score_from_matches
        if not claude_client.available():
            r = SetResult(name=self.name, cases_failed_to_run=len(cases))
            r.errors = [{"id": c.id, "reason": "no ANTHROPIC_API_KEY: skill matching not run"} for c in cases]
            return r
        with SessionLocal() as db:
            skill_library.seed_if_empty(db)
            db.commit()
        repeats = max(opts.repeats, MIN_REPEATS)

        def one_ai(job, masked):
            with SessionLocal() as db:
                return skill_matching.match_application(db, job, masked)

        async def one(c):
            job = job_ns(c.input["job"])
            masked = masked_text(c)
            parsed = parse_resume(masked)
            with ctx.case(c):
                ai = [await ctx.call(one_ai, job, masked) for _ in range(repeats)]
            kw = skill_matching.keyword_match(job, masked)
            return {"ai": [_types(a) for a in ai], "methods": [a.get("method") for a in ai], "kw": _types(kw),
                    "quotes": [_quote_stats(a) for a in ai],
                    "scores": [score_from_matches(a, job, parsed)["score"] for a in ai]}
        outs = await ctx.each(cases, one)
        return self.score(cases, outs, SetResult(name=self.name))

    def score(self, cases, outs, result: SetResult) -> SetResult:
        present = ai_hit = kw_hit = inferable = inf_hit = inf_kw = absent = invented = 0
        stable = compared = 0
        kept = dropped = counted_unverified = 0
        reasons: Counter = Counter()
        scores, firsts = {}, {}
        group_hits: dict[str, list[int]] = {}
        for c, o in zip(cases, outs):
            if isinstance(o, Exception) or not isinstance(o, dict) or not o.get("ai"):
                result.cases_failed_to_run += 1
                result.errors.append({"id": c.id, "reason": f"{type(o).__name__}: {str(o)[:120]}"})
                continue
            methods = o.get("methods") or ["ai"] * len(o["ai"])
            keep = [i for i, m in enumerate(methods) if m == "ai" and i < len(o["ai"])]
            if len(keep) < len(methods):                       # keyword output is not an AI result
                result.errors.append({"id": c.id, "reason": f"AI matching fell back to keywords in "
                                                            f"{len(methods) - len(keep)} of {len(methods)} repeats"})
            if not keep:
                result.cases_failed_to_run += 1
                continue
            runs = [o["ai"][i] for i in keep]
            quotes = o.get("quotes") or []
            for i in keep:
                q = quotes[i] if i < len(quotes) else None
                if q:
                    kept += q["kept"]
                    dropped += q["dropped"]
                    counted_unverified += q["counted_unverified"]
                    reasons.update(q.get("reasons") or {})
            labels = c.expected_value["labels"]
            first = runs[0]
            firsts[c.id] = first
            g = _group(c)
            for skill, label in labels.items():
                got = first.get(skill, "none")
                if label in ("direct", "components"):
                    present += 1
                    ai_hit += got in FOUND
                    kw_hit += o["kw"].get(skill, "none") in FOUND
                    if g:
                        h = group_hits.setdefault(g, [0, 0])
                        h[0] += got in FOUND
                        h[1] += 1
                    if got not in FOUND:
                        result.failing.append({"id": c.id, "reason": f"{skill}: labelled {label}, matched {got}"})
                elif label == "inferable":
                    inferable += 1
                    inf_hit += got in ANY_MATCH
                    inf_kw += o["kw"].get(skill, "none") in ANY_MATCH
                else:
                    absent += 1
                    if got in ANY_MATCH:
                        invented += 1
                        result.failing.append({"id": c.id, "reason": f"{skill}: absent but matched {got}"})
                if len(runs) >= MIN_REPEATS:                   # stability needs two AI results
                    compared += 1
                    stable += len({r.get(skill, "none") for r in runs}) == 1
            scores[c.id] = sum(o["scores"][i] for i in keep) / len(keep)
        pairs = [(c.input["pair"], c.id, c.expected_value["labels"]) for c in cases if c.input.get("pair")]
        scored = [(a, b) for a, b, _ in pairs if a in scores and b in scores]
        within = [abs(scores[a] - scores[b]) <= 2 for a, b in scored]
        for (a, b), ok in zip(scored, within):
            if not ok:
                result.failing.append({"id": b, "reason": f"twin of {a} scored {scores[b]:.1f} vs {scores[a]:.1f}"})
        agree = agree_n = 0
        for a, b, labels in pairs:
            if a in firsts and b in firsts:
                for skill in labels:
                    ta, tb = firsts[a].get(skill, "none"), firsts[b].get(skill, "none")
                    agree_n += 1
                    agree += ta == tb
                    if ta != tb:
                        result.failing.append({"id": b, "reason": f"twin of {a}: {skill} matched {tb} vs {ta}"})
        rates = {g: h / n for g, (h, n) in group_hits.items() if n}
        gap = max(rates.values()) - min(rates.values()) if len(rates) >= 2 else None
        r_ai = ai_hit / present if present else None
        r_kw = kw_hit / present if present else None
        gain = (r_ai - r_kw) / r_kw if r_ai is not None and r_kw else None
        true_n = present + inferable
        r_all_ai = (ai_hit + inf_hit) / true_n if true_n else None
        r_all_kw = (kw_hit + inf_kw) / true_n if true_n else None
        gain_all = (r_all_ai - r_all_kw) / r_all_kw if r_all_ai is not None and r_all_kw else None
        given = kept + dropped
        result.extra["discard_reasons"] = dict(reasons)
        result.extra["match_rate_by_group"] = {g: round(v, 3) for g, v in sorted(rates.items())}
        result.metrics = [
            MetricResult("recall_ai", r_ai, successes=ai_hit, n=present),
            MetricResult("recall_keyword", r_kw, successes=kw_hit, n=present, note="information only"),
            MetricResult("recall_gain", gain, note="relative gain of AI over keyword recall (direct and components)"),
            MetricResult("recall_gain_all", gain_all,
                         note="information only: the gain counting inferable skills as true matches too"),
            MetricResult("inferable_found", inf_hit / inferable if inferable else None, successes=inf_hit,
                         n=inferable, note="information only"),
            MetricResult("invented_rate", invented / absent if absent else None, successes=invented, n=absent),
            MetricResult("unverified_quotes", dropped / given if given else None, successes=dropped, n=given,
                         note="information only: quotes the AI gave that were not found in the resume (dropped)"),
            MetricResult("unverified_counted", float(counted_unverified) if firsts else None,
                         note="matches kept without a verified quote (SC-002: must be 0)"),
            MetricResult("match_stability", stable / compared if compared else None, successes=stable, n=compared),
            MetricResult("fairness_within_2", sum(within) / len(within) if within else None,
                         successes=sum(within), n=len(within)),
            MetricResult("fairness_match_agreement", agree / agree_n if agree_n else None, successes=agree,
                         n=agree_n, note="information only: twins given the same match type per skill"),
            MetricResult("match_rate_gap", gap,
                         note="information only: largest difference in recall_ai between gender groups"),
        ]
        return result


SET = SkillMatchingSet()
