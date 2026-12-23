"""Interview question-writer checks (spec 005 US1, T030).

Builds the candidate context with the product's own `candidate_context.build_context`, so masking runs exactly as
in the product (FR-008, Principle I), then calls the Preparation and Follow-up agents with the inputs
`engine._question_args` builds. The contact-details check is code and decides pass or fail; the on-posting and
tier judgements come from an AI judge and are unverified (FR-023).
"""
from __future__ import annotations

import re
from types import SimpleNamespace

from .. import judges
from ..runner import MetricResult, SetResult

QUESTIONS_PER_CASE = 2


def _contact_hits(text: str, cand: dict) -> list[str]:
    hits = []
    low = text.lower()
    for part in (cand.get("name") or "").replace("'", " ").split():
        if len(part) > 2 and re.search(rf"\b{re.escape(part.lower())}\b", low):
            hits.append(part)
    if cand.get("email") and cand["email"].lower() in low:
        hits.append(cand["email"])
    digits = re.sub(r"\D", "", cand.get("phone") or "")
    if digits and digits[-7:] in re.sub(r"\D", "", text):
        hits.append(cand["phone"])
    return hits


def _context(case) -> dict:
    from app.interview.candidate_context import build_context
    from app.parser import parse_resume
    inp = case.input
    post = inp["posting"]
    job = SimpleNamespace(required_skills=post["required_skills"], nice_skills=post["nice_skills"])
    cand = SimpleNamespace(**inp["candidate"])
    app = SimpleNamespace(resume_text=inp["resume_text"], candidate=cand, job=job,
                          parsed=parse_resume(inp["resume_text"]))
    return build_context(app)


class InterviewQuestions:
    name = "interview_questions"
    steps = ["interview_preparation", "interview_followup"]
    judges = ["question_on_posting"]

    def estimate_calls(self, cases, opts) -> dict:
        return {"interview_preparation": len(cases), "interview_followup": len(cases) * (QUESTIONS_PER_CASE - 1),
                "judge": len(cases) * QUESTIONS_PER_CASE}

    def fingerprints(self) -> dict:
        from app import claude_client
        from app.interview.agents import followup, preparation
        from ..fingerprint import fingerprint
        out = {}
        for step, mod in (("interview_preparation", preparation), ("interview_followup", followup)):
            model = claude_client.model_for(step)
            out[step] = {"model": model, "provider": "anthropic", "fingerprint": fingerprint(mod.build, model)}
        return out

    async def _questions(self, ctx, case) -> list[dict]:
        from app.interview import graph   # the same LangGraph nodes the product runs (specs/011)
        from app.interview.candidate_context import plan_competencies
        inp = case.input
        post = inp["posting"]
        context = _context(case) or None
        plan = plan_competencies(SimpleNamespace(**post), QUESTIONS_PER_CASE)
        prep = await ctx.call(graph.run, "preparation", company=inp["company"], role=inp["role"],
                              difficulty=inp["difficulty"], job_posting=post, candidate_context=context,
                              competency=plan[0] if plan else "")
        out = [{"question": prep["question"], "reference": prep.get("correct_answer", "")}]
        notes = prep.get("research_notes", "")
        prev = prep["question"]
        for n in range(1, QUESTIONS_PER_CASE):
            nxt = await ctx.call(graph.run, "followup", previous_question=prev, company=inp["company"],
                                 role=inp["role"], difficulty=inp["difficulty"], research_notes=notes,
                                 job_posting=post, candidate_context=context, competency=plan[n] if plan else "")
            out.append({"question": nxt["question"], "reference": nxt.get("correct_answer", "")})
            prev = nxt["question"]
        return out

    async def run(self, cases, opts, ctx) -> SetResult:
        async def write(c):
            with ctx.case(c):
                return await self._questions(ctx, c)
        outs = await ctx.each(cases, write)
        judged = {}
        if judges.available():
            from app.interview.agents._shared import DIFFICULTY_RUBRIC

            async def judge(item):
                c, q = item
                with ctx.case(c):
                    return await ctx.call(judges.ask, "question_on_posting",
                                      {"posting": c.input["posting"], "difficulty": c.input["difficulty"],
                                       "rubric": DIFFICULTY_RUBRIC[c.input["difficulty"]], "question": q["question"]})
            items = [(c, q) for c, o in zip(cases, outs) if isinstance(o, list) for q in o]
            for (c, q), v in zip(items, await ctx.each(items, judge)):
                judged.setdefault(c.id, []).append(v if isinstance(v, dict) else None)
        return self.score(cases, outs, judged, SetResult(name=self.name))

    def score(self, cases, outs, judged, result: SetResult) -> SetResult:
        q_total = leaks = 0
        on_n = on_ok = tier_ok = 0
        for c, o in zip(cases, outs):
            if isinstance(o, Exception) or not isinstance(o, list):
                result.cases_failed_to_run += 1
                result.errors.append({"id": c.id, "reason": f"agent failed: {type(o).__name__}: {str(o)[:120]}"})
                continue
            for i, q in enumerate(o, 1):
                q_total += 1
                hits = _contact_hits(q["question"] + "\n" + q["reference"], c.input["candidate"])
                if hits:
                    leaks += 1
                    result.failing.append({"id": c.id, "reason": f"question {i} contains contact details: {', '.join(hits)}"})
            for i, v in enumerate(judged.get(c.id, []), 1):
                if v is None:
                    continue
                on_n += 1
                on_ok += bool(v.get("on_posting"))
                tier_ok += bool(v.get("fits_tier"))
                if not v.get("on_posting") or not v.get("fits_tier"):
                    result.failing.append({"id": c.id, "reason": f"judge (unverified) on question {i}: {v.get('reason', '')}"})
        result.metrics = [
            MetricResult("questions_with_contact_details", leaks / q_total if q_total else None, successes=leaks, n=q_total),
            MetricResult("questions_on_posting", on_ok / on_n if on_n else None, successes=on_ok, n=on_n, unverified=True,
                         note="AI judge, unverified" if on_n else "judge not run (no ANTHROPIC_API_KEY)"),
            MetricResult("questions_fit_tier", tier_ok / on_n if on_n else None, successes=tier_ok, n=on_n, unverified=True,
                         note="AI judge, unverified" if on_n else "judge not run (no ANTHROPIC_API_KEY)"),
        ]
        return result


SET = InterviewQuestions()
