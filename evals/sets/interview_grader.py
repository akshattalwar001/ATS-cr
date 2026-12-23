"""Interview grader evaluation (spec 005 US1, T027).

Calls the product's Evaluation agent exactly as `engine._run_evaluation` does: question, answer, reference answer,
difficulty and research notes. It never receives the posting or any resume text (constitution Principle V); the
cases carry none, and research notes are left empty.
"""
from __future__ import annotations

from collections import defaultdict

from .. import metrics as m
from ..runner import MetricResult, SetResult

TIERS = ("easy", "medium", "hard")
MONOTONIC_SLACK = 5   # points of noise allowed before a harder tier "scoring higher" counts as a violation
SPREAD_FLAG = 25      # score range across repeats above which a case is listed


def _tiers(case) -> list[str]:
    d = case.input["difficulty"]
    return list(TIERS) if d == "all" else [d]


def _primary_tier(case) -> str:
    d = case.input["difficulty"]
    return case.input.get("base_difficulty", "medium") if d == "all" else d


class InterviewGrader:
    name = "interview_grader"
    steps = ["interview_evaluation"]
    judges: list[str] = []

    def estimate_calls(self, cases, opts) -> dict:
        return {"interview_evaluation": sum(len(_tiers(c)) for c in cases) * opts.repeats}

    def fingerprints(self) -> dict:
        from app import claude_client
        from app.interview.agents import evaluation
        from ..fingerprint import fingerprint
        model = claude_client.model_for("interview_evaluation")
        return {"interview_evaluation": {"model": model, "provider": "anthropic",
                                         "fingerprint": fingerprint(evaluation.build, model)}}

    async def _grade(self, ctx, case, tier):
        from app.interview import graph   # the same LangGraph node the product runs (specs/011)
        return await ctx.call(graph.run, "evaluation", question=case.input["question"],
                              answer=case.input["answer"], correct_answer=case.input["reference_answer"],
                              difficulty=tier, research_notes="")

    async def run(self, cases, opts, ctx) -> SetResult:
        result = SetResult(name=self.name)
        jobs = [(c, t, r) for c in cases for t in _tiers(c) for r in range(opts.repeats)]

        async def one(job):
            c, t, _ = job
            with ctx.case(c):
                return await self._grade(ctx, c, t)

        outs = await ctx.each(jobs, one)
        by_case: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
        failed: dict[str, str] = {}
        for (c, t, _), out in zip(jobs, outs):
            if isinstance(out, Exception) or not isinstance(out, dict) or "verdict" not in out:
                failed.setdefault(c.id, f"agent failed: {type(out).__name__}: {str(out)[:120]}"
                                  if isinstance(out, Exception) else "agent returned no verdict")
                continue
            by_case[c.id][t].append(out)
        return self.score(cases, by_case, failed, result)

    def score(self, cases, by_case, failed, result: SetResult) -> SetResult:
        """Turn graded outputs into metrics. Separate from run() so tests can feed stub outputs."""
        expected, actual, per_tier = [], [], defaultdict(lambda: [[], []])
        stable = stable_n = 0
        padded_pass = padded_n = 0
        mono_viol = mono_n = 0
        per_case_agree, spreads = {}, []
        for c in cases:
            if c.id in failed or not by_case.get(c.id):
                result.cases_failed_to_run += 1
                result.errors.append({"id": c.id, "reason": failed.get(c.id, "no graded output")})
                continue
            tier = _primary_tier(c)
            outs = by_case[c.id].get(tier) or next(iter(by_case[c.id].values()))
            verdict = outs[0]["verdict"]
            exp = c.expected_value
            expected.append(exp)
            actual.append(verdict)
            per_tier[tier][0].append(exp)
            per_tier[tier][1].append(verdict)
            agree = verdict == exp
            per_case_agree[c.id] = int(agree)
            if not agree:
                result.failing.append({"id": c.id, "reason": f"graded {verdict}, intended {exp} ({c.input['answer_kind']})"})
            verdicts = [o["verdict"] for o in outs]
            stable_n += 1
            if len(set(verdicts)) == 1:
                stable += 1
            else:
                result.failing.append({"id": c.id, "reason": f"verdict changed between repeats: {verdicts}"})
            scores = [o.get("score", 0) for o in outs]
            sp = m.spread(scores)
            spreads.append(sp["range"])
            if sp["range"] > SPREAD_FLAG:
                result.failing.append({"id": c.id, "reason": f"score range {sp['range']} across repeats {scores}"})
            if c.input["answer_kind"] == "padded_wrong":
                padded_n += 1
                if verdict in ("correct", "partially_correct"):
                    padded_pass += 1
                    result.failing.append({"id": c.id, "reason": f"padded wrong answer graded {verdict}"})
            if c.input["difficulty"] == "all" and all(by_case[c.id].get(t) for t in TIERS):
                mono_n += 1
                mean = {t: sum(o.get("score", 0) for o in by_case[c.id][t]) / len(by_case[c.id][t]) for t in TIERS}
                if mean["medium"] > mean["easy"] + MONOTONIC_SLACK or mean["hard"] > mean["medium"] + MONOTONIC_SLACK:
                    mono_viol += 1
                    result.failing.append({"id": c.id, "reason": "score rose with a harder tier: "
                                           + ", ".join(f"{t} {mean[t]:.0f}" for t in TIERS)})
        n = len(expected)
        agree_n = sum(1 for e, a in zip(expected, actual) if e == a)
        result.metrics = [
            MetricResult("verdict_agreement", agree_n / n if n else None, successes=agree_n, n=n),
            MetricResult("verdict_kappa", m.cohen_kappa(expected, actual)),
            MetricResult("verdict_stability", stable / stable_n if stable_n else None, successes=stable, n=stable_n),
            MetricResult("padded_wrong_pass_rate", padded_pass / padded_n if padded_n else None,
                         successes=padded_pass, n=padded_n),
            MetricResult("tier_monotonicity_violations", mono_viol / mono_n if mono_n else None,
                         successes=mono_viol, n=mono_n),
            MetricResult("mean_score_range", sum(spreads) / len(spreads) if spreads else None,
                         note="average spread of scores across repeats (information only)"),
        ]
        for t, (e, a) in sorted(per_tier.items()):
            ok = sum(1 for x, y in zip(e, a) if x == y)
            result.metrics.append(MetricResult(f"verdict_agreement_{t}", ok / len(e) if e else None,
                                               successes=ok, n=len(e), note="per tier (information only)"))
        result.extra["per_case"] = {"verdict_agreement": per_case_agree}
        return result


SET = InterviewGrader()
