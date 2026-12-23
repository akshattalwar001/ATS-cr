"""AI resume review faithfulness (spec 005 US4, T045).

Calls `review.generate_review` with masked text, the rule score and breakdown, exactly as the pipeline does. Claims
in the review are checked against `parse_resume(masked)` in code first:
- a skill the review credits the candidate with that the resume lacks and the job never mentions,
- a number of years above the dated experience,
- a degree above the one detected.
Sentences that mention a gap ("lacks", "missing", "no ...") are not claims, and neither are the job's requirements
("falls short of the bachelor's requirement", "the role calls for a master's", "against a 3-year minimum"): those
phrases are removed before years and degrees are checked, so only what the review says the candidate has counts. Code-confirmed claims decide the set;
job-listed skills the code cannot settle go to the `review_support` judge, whose results are unverified.
"""
from __future__ import annotations

import re

from .. import judges
from ..runner import MetricResult, SetResult
from ._resume import job_ns, masked_text

NEGATION = re.compile(r"\b(lack|lacks|lacking|missing|miss|no|not|none|neither|nor|without|absent|gap|gaps|limited|"
                      r"little|unclear|doesn't|does not|isn't|weak|needs?|should|could|would|consider|recommend|"
                      r"verify|only|whether|ask|probe|confirm|reconsider|if|unless)\b", re.I)
# A whole number of years, or a decimal one ("2.8 years" is 2.8, never "8 years").
YEARS_IN = re.compile(r"(?<![\d.])(\d{1,2}(?:\.\d+)?)\+?\s*(?:years|yrs)", re.I)
EMPLOYER_RE = re.compile(r"\b(?:at|for|with|joined)\s+([A-Z][\w&.-]+(?:\s+[A-Z][\w&.-]+){0,2})")
# Requirement wording (specs/011 follow-up: Claude words gaps this way, Groq used "lacks"/"missing").
# Backward: "<...> requirement/required/preferred/minimum/specified" up to the previous comma, e.g.
# "falls short of the bachelor's degree requirement". Forward: "requires/calls for/rather than/below <...>" to the
# next comma, e.g. "the position calls for a master's degree". "has the required 5 years" keeps "5 years".
REQ_BACK = re.compile(r"[^,;:]*\b(?:requirement|requirements|required|preferred|preference|minimum|specified|"
                      r"expected|asked for)\b", re.I)
REQ_FWD = re.compile(r"\b(?:requires?|calls? for|asks? for|specifies|expects|rather than|instead of|short of|"
                     r"below|under|against)\b[^,;:]*", re.I)
DEGREES = [("phd", r"\b(ph\.?d|doctorate)\b"), ("master", r"\b(master'?s?|m\.?sc|mba)\b"),
           ("bachelor", r"\b(bachelor'?s?|b\.?sc|undergraduate)\b")]


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text or "") if s.strip()]


def _without_requirements(sentence: str) -> str:
    """The sentence with the job's requirements taken out, so years and degrees left are about the candidate."""
    return REQ_BACK.sub(" ", REQ_FWD.sub(" ", sentence))


def check_review(review: str, masked: str, job) -> tuple[list[str], list[str]]:
    """Return (code-confirmed unsupported claims, claims for the judge)."""
    from app.parser import EDU_RANK, SKILL_ALIASES, _skill_in_text, parse_resume
    parsed = parse_resume(masked)
    have = set(parsed["skills"])
    job_skills = set((job.required_skills or []) + (job.nice_skills or []))
    have_aliases = {a for k in have for a in SKILL_ALIASES.get(k, [k])}
    job_aliases = {a for k in job_skills for a in SKILL_ALIASES.get(k, [k])}
    confirmed, for_judge = [], []
    for s in _sentences(review):
        if NEGATION.search(s):
            continue
        seen_hits: set[frozenset] = set()
        for skill in SKILL_ALIASES:
            if skill in have or not _skill_in_text(skill, s):
                continue
            # Skills share aliases ("aws" is also "cloud"): judge by the words that actually matched.
            hit = {a for a in SKILL_ALIASES[skill] if _skill_in_text(a, s)} or {skill}
            if hit <= have_aliases or frozenset(hit) in seen_hits:
                continue
            seen_hits.add(frozenset(hit))
            if skill in job_skills or hit <= job_aliases:
                for_judge.append(f"credits {skill}: {s[:160]}")
            else:
                confirmed.append(f"credits {skill}: {s[:160]}")
        for org in EMPLOYER_RE.findall(s):
            org = org.rstrip(".-")
            words = org.lower()
            if words in masked.lower() or any(_skill_in_text(k, org) for k in SKILL_ALIASES):
                continue
            for_judge.append(f"mentions employer {org}: {s[:160]}")
        about_candidate = _without_requirements(s)
        for y in YEARS_IN.findall(about_candidate):
            if float(y) > parsed["years_experience"] + 1:
                confirmed.append(f"claims {y} years (dated experience about {parsed['years_experience']:g}): {s[:160]}")
        for level, pat in DEGREES:
            if re.search(pat, about_candidate, re.I) and EDU_RANK[level] > EDU_RANK.get(parsed["education"], 0):
                confirmed.append(f"claims a {level} degree (detected: {parsed['education'] or 'none'}): {s[:160]}")
                break
    return confirmed, for_judge


class ReviewSet:
    name = "review"
    steps = ["review"]
    judges = ["review_support"]

    def estimate_calls(self, cases, opts) -> dict:
        return {"review": len(cases), "judge": len(cases)}

    def fingerprints(self) -> dict:
        from app import claude_client, review
        from ..fingerprint import fingerprint
        model = claude_client.model_for("review")
        return {"review": {"model": model, "provider": "anthropic",
                           "fingerprint": fingerprint(review._generate_review, model)}}

    async def run(self, cases, opts, ctx) -> SetResult:
        from app import claude_client, review
        from app.scoring import rule_score
        if not claude_client.available():
            r = SetResult(name=self.name, cases_failed_to_run=len(cases))
            r.errors = [{"id": c.id, "reason": "no ANTHROPIC_API_KEY: review not generated"} for c in cases]
            return r

        async def one(c):
            job = job_ns(c.input["job"])
            masked = masked_text(c)
            res = rule_score(masked, job)
            with ctx.case(c):
                text = await ctx.call(review.generate_review, masked, job, res["score"], res["breakdown"], res["explanation"])
            return {"review": text, "masked": masked, "job": job}
        outs = await ctx.each(cases, one)
        judged = {}
        if judges.available():
            items = []
            for c, o in zip(cases, outs):
                if isinstance(o, dict) and o["review"]:
                    _, for_judge = check_review(o["review"], o["masked"], o["job"])
                    items += [(c, claim, o["masked"]) for claim in for_judge]

            async def judge(item):
                c, claim, masked = item
                with ctx.case(c):
                    return await ctx.call(judges.ask, "review_support", {"claim": claim, "resume": masked})
            for (c, claim, _), v in zip(items, await ctx.each(items, judge)):
                if isinstance(v, dict) and v.get("supported") is False:
                    judged.setdefault(c.id, []).append(claim)
                else:
                    judged.setdefault(c.id, [])
        return self.score(cases, outs, judged, SetResult(name=self.name))

    def score(self, cases, outs, judged, result: SetResult) -> SetResult:
        n = bad = 0
        judge_n = judge_bad = 0
        per_case = {}
        for c, o in zip(cases, outs):
            if isinstance(o, Exception) or not isinstance(o, dict) or not o.get("review"):
                result.cases_failed_to_run += 1
                result.errors.append({"id": c.id, "reason": "review was empty (provider failure)" if isinstance(o, dict)
                                      else f"{type(o).__name__}: {str(o)[:120]}"})
                continue
            n += 1
            confirmed, _ = check_review(o["review"], o["masked"], o["job"])
            per_case[c.id] = int(bool(confirmed))
            if confirmed:
                bad += 1
                result.failing.append({"id": c.id, "reason": "unsupported (code): " + " | ".join(confirmed)[:300]})
            if c.id in judged:
                judge_n += 1
                if judged[c.id]:
                    judge_bad += 1
                    result.failing.append({"id": c.id, "reason": "unsupported (judge, unverified): " + " | ".join(judged[c.id])[:300]})
        result.metrics = [
            MetricResult("reviews_with_unsupported_claim", bad / n if n else None, successes=bad, n=n),
            MetricResult("reviews_with_judge_flag", judge_bad / judge_n if judge_n else None, successes=judge_bad,
                         n=judge_n, unverified=True,
                         note="AI judge, unverified" if judge_n else "no claims needed the judge, or no ANTHROPIC_API_KEY"),
        ]
        result.extra["per_case"] = {"reviews_with_unsupported_claim": per_case}
        return result


SET = ReviewSet()
