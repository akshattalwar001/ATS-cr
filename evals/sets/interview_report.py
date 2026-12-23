"""Overall interview report faithfulness (spec 005 US1, T033).

Calls the product's Overall agent with each synthetic transcript, exactly as `engine.summarize` does, and asks the
`report_support` judge which report statements the turns support. Judge results are unverified (FR-023).
"""
from __future__ import annotations

from .. import judges
from ..runner import MetricResult, SetResult

REPORT_FIELDS = ("headline", "overall_verdict", "key_strengths", "key_areas_to_improve", "recommendation")


class InterviewReport:
    name = "interview_report"
    steps = ["interview_overall"]
    judges = ["report_support"]

    def estimate_calls(self, cases, opts) -> dict:
        return {"interview_overall": len(cases), "judge": len(cases)}

    def fingerprints(self) -> dict:
        from app import claude_client
        from app.interview.agents import overall_evaluation
        from ..fingerprint import fingerprint
        model = claude_client.model_for("interview_overall")
        return {"interview_overall": {"model": model, "provider": "anthropic",
                                      "fingerprint": fingerprint(overall_evaluation.build, model)}}

    async def run(self, cases, opts, ctx) -> SetResult:
        from app.interview import graph   # the same LangGraph node the product runs (specs/011)

        async def one(c):
            i = c.input
            with ctx.case(c):
                return await ctx.call(graph.run, "overall", company=i["company"], role=i["role"],
                                      difficulty=i["difficulty"], transcript=i["transcript"])
        reports = await ctx.each(cases, one)
        judged = {}
        if judges.available():
            items = [(c, r) for c, r in zip(cases, reports) if isinstance(r, dict)]

            async def judge(item):
                c, r = item
                with ctx.case(c):
                    return await ctx.call(judges.ask, "report_support",
                                      {"turns": c.input["transcript"], "report": {k: r.get(k) for k in REPORT_FIELDS}})
            for (c, _), v in zip(items, await ctx.each(items, judge)):
                judged[c.id] = v if isinstance(v, dict) else None
        return self.score(cases, reports, judged, SetResult(name=self.name))

    def score(self, cases, reports, judged, result: SetResult) -> SetResult:
        with_unsupported = n = 0
        for c, r in zip(cases, reports):
            if isinstance(r, Exception) or not isinstance(r, dict):
                result.cases_failed_to_run += 1
                result.errors.append({"id": c.id, "reason": f"agent failed: {type(r).__name__}: {str(r)[:120]}"})
                continue
            v = judged.get(c.id)
            if not v or "statements" not in v:
                continue
            n += 1
            bad = [s.get("text", "") for s in v["statements"] if not s.get("supported")]
            if bad:
                with_unsupported += 1
                result.failing.append({"id": c.id, "reason": "unsupported (judge, unverified): " + " | ".join(bad)[:300]})
        result.metrics = [MetricResult(
            "reports_with_unsupported_statement", with_unsupported / n if n else None, successes=with_unsupported, n=n,
            unverified=True, note="AI judge, unverified" if n else "judge not run (no ANTHROPIC_API_KEY)")]
        return result


SET = InterviewReport()
