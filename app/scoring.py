import re

from .parser import _skill_in_text, parse_resume, EDU_RANK

W_REQUIRED, W_NICE, W_EXP, W_EDU = 55, 15, 20, 10


def rule_score(masked_text: str, job) -> dict:
    """Deterministic, explainable score from 0-100. No external calls."""
    parsed = parse_resume(masked_text)
    req = job.required_skills or []
    nice = job.nice_skills or []

    req_hit = [s for s in req if _skill_in_text(s, masked_text)]
    req_miss = [s for s in req if s not in req_hit]
    nice_hit = [s for s in nice if _skill_in_text(s, masked_text)]

    req_pts = W_REQUIRED * (len(req_hit) / len(req)) if req else W_REQUIRED
    nice_pts = W_NICE * (len(nice_hit) / len(nice)) if nice else W_NICE

    years = parsed["years_experience"]
    exp_pts = W_EXP * min(1.0, years / job.min_years) if job.min_years else W_EXP

    need = EDU_RANK.get(job.education_level or "", 0)
    have = EDU_RANK.get(parsed["education"], 0)
    edu_pts = W_EDU if have >= need else W_EDU * (have / need if need else 1)

    knock_miss = [k for k in (job.knockouts or []) if not _skill_in_text(k, masked_text)]

    score = round(req_pts + nice_pts + exp_pts + edu_pts, 1)
    parts = [
        f"Required skills: {len(req_hit)}/{len(req)} matched"
        + (f" (missing: {', '.join(req_miss)})" if req_miss else ""),
        f"Nice-to-have: {len(nice_hit)}/{len(nice)} matched",
        f"Experience: ~{years:g} yrs vs {job.min_years:g} required",
        f"Education: {parsed['education'] or 'not detected'} vs {job.education_level or 'any'}",
    ]
    if knock_miss:
        parts.append("Knockout not found: " + ", ".join(knock_miss))
    return {
        "score": score,
        "knocked_out": bool(knock_miss),
        "parsed": parsed,
        "breakdown": {
            "required": round(req_pts, 1), "nice": round(nice_pts, 1),
            "experience": round(exp_pts, 1), "education": round(edu_pts, 1),
            "required_missing": req_miss, "knockouts_missing": knock_miss,
        },
        "explanation": "; ".join(parts),
    }


def decide(score: float, knocked_out: bool, job) -> str:
    """Machine suggestion only. Every non-shortlist outcome still needs human confirmation."""
    if knocked_out:
        # A missing must-have keyword is often a false negative (the resume simply
        # doesn't phrase it the expected way), so surface it for a person to confirm
        # rather than silently rejecting an otherwise strong candidate.
        return "review"
    if score >= job.shortlist_threshold:
        return "shortlist"
    if score < job.reject_threshold:
        return "reject"
    return "review"


# ---------------------------------------------------------------- specs/012: score from stored matches
# Constitution 3.3.0, Principle III: computed by fixed rules from stored, quote-verified matches, so the same
# stored matches always give the same score. Weights: required 50, nice-to-have 10, relevant experience 20,
# education 10, outcomes 10, minus up to 10 for stuffing or incoherence.
M_REQUIRED, M_NICE, M_EXP, M_EDU, M_OUTCOMES, M_DEDUCT = 50, 10, 20, 10, 10, 10
CREDIT = {"direct": 1.0, "components": 1.0, "inferred": 0.5, "none": 0.0}
OUTCOME_POINTS, MAX_SIGNAL_POINTS = 5, 5
KEYWORD_ASSESSED = M_REQUIRED + M_NICE + M_EXP + M_EDU          # 90: the parts keyword fallback can assess
TYPE_LABEL = {"direct": "direct", "components": "through components", "inferred": "inferred (half credit)",
              "none": "not found"}


def recency_weight(years_since_last_use: float) -> float:
    """Full weight up to 2 years since last use, then 10% less per year, never below 50% (spec 012 FR-015)."""
    if years_since_last_use <= 2:
        return 1.0
    return round(max(0.5, 1.0 - 0.1 * (years_since_last_use - 2)), 2)


def _credit(m: dict) -> float:
    return CREDIT.get(m.get("type"), 0.0) if m.get("verified") or m.get("type") == "none" else 0.0


def _outcome_key(o: dict, i: int):
    q = " ".join(re.sub(r"[^\w+#/ ]", " ", (o.get("quote") or "").lower()).split())
    return q or ("#", i)


def score_from_matches(match_data: dict, job, parsed: dict) -> dict:
    """Same return shape as rule_score. Every part is explained, and the shown parts add up exactly to the score
    (FR-022, SC-005). `match_data["llm"]` (an optional stored second opinion) is ignored here."""
    skills = match_data.get("skills") or []
    by_kind = {k: [m for m in skills if m.get("kind") == k] for k in ("required", "nice", "knockout")}
    keyword = match_data.get("method") == "keyword"

    def mean_credit(items):
        return sum(_credit(m) for m in items) / len(items) if items else 1.0

    req_pts = M_REQUIRED * mean_credit(by_kind["required"])
    nice_pts = M_NICE * mean_credit(by_kind["nice"])

    exp = match_data.get("experience") or {}
    per_skill = exp.get("per_skill") or {}
    min_years = job.min_years or 0
    if not min_years:
        exp_ratio = 1.0
    elif by_kind["required"]:
        ratios = []
        for m in by_kind["required"]:
            # Only a skill this application matched earns relevant years (FR-017).
            ps = (per_skill.get(m["skill"]) or {}) if _credit(m) > 0 else {}
            years = (ps.get("months", 0) / 12) * ps.get("recency", 1.0)
            ratios.append(min(1.0, years / min_years))
        exp_ratio = sum(ratios) / len(ratios)
    else:
        exp_ratio = min(1.0, (exp.get("overall_months", 0) / 12) / min_years)
    exp_pts = M_EXP * exp_ratio

    need = EDU_RANK.get(job.education_level or "", 0)
    have = EDU_RANK.get(parsed.get("education", ""), 0)
    edu_pts = M_EDU if have >= need else M_EDU * (have / need if need else 1)

    not_assessed = ["outcomes", "signals"] if keyword else []
    unique, seen = [], set()
    for i, o in enumerate(match_data.get("outcomes") or []):
        k = _outcome_key(o, i)
        if o.get("verified") and k not in seen:
            seen.add(k)
            unique.append(o)
    credited = [] if keyword else unique[:M_OUTCOMES // OUTCOME_POINTS]
    out_pts = float(OUTCOME_POINTS * len(credited))
    deduction = 0.0
    if not keyword:
        signals = [s for s in match_data.get("signals") or [] if s.get("verified")]
        for kind in ("stuffing", "incoherence"):
            sev = max([min(MAX_SIGNAL_POINTS, max(0, int(s.get("severity", 0)))) for s in signals
                       if s.get("kind") == kind] or [0])
            deduction += sev
    deduction = min(M_DEDUCT, deduction)

    maxima = {"required": M_REQUIRED, "nice": M_NICE, "experience": M_EXP, "education": M_EDU,
              "outcomes": M_OUTCOMES}
    raw = {"required": req_pts, "nice": nice_pts, "experience": exp_pts, "education": edu_pts, "outcomes": out_pts}
    if keyword:
        # Outcomes and signals are not assessed without the AI: the 90 assessed points are rescaled to 100, and the
        # parts are stored rescaled so they still add up to the score.
        scale = 100 / KEYWORD_ASSESSED
        raw = {k: (0.0 if k == "outcomes" else v * scale) for k, v in raw.items()}
        maxima = {k: (0 if k == "outcomes" else round(v * scale, 1)) for k, v in maxima.items()}
    parts_shown = {k: round(v, 1) for k, v in raw.items()}
    positive = round(sum(parts_shown.values()), 1)
    deduction = round(min(deduction, positive), 1)       # never below 0, so no hidden clamp
    score = round(positive - deduction, 1)

    req_miss = [m["skill"] for m in by_kind["required"] if _credit(m) == 0]
    knock_miss = [m["skill"] for m in by_kind["knockout"] if _credit(m) == 0]
    overall_years = exp.get("overall_months", 0) / 12
    parts = [
        f"Required skills: {sum(1 for m in by_kind['required'] if _credit(m) > 0)}/{len(by_kind['required'])} matched"
        + (f" (missing: {', '.join(req_miss)})" if req_miss else ""),
        f"Nice-to-have: {sum(1 for m in by_kind['nice'] if _credit(m) > 0)}/{len(by_kind['nice'])} matched",
        f"Relevant experience: ~{overall_years:.1f} yrs vs {min_years:g} required",
        f"Education: {parsed.get('education') or 'not detected'} vs {job.education_level or 'any'}",
    ]
    if keyword:
        parts.append("Matched by keywords (AI matching unavailable); outcomes and profile signals not assessed, "
                     "parts scaled x100/90")
    else:
        parts.append(f"Outcomes: {len(credited)} credited")
        if deduction:
            parts.append(f"Profile signals: -{deduction:g}")
    if knock_miss:
        parts.append("Knockout not found: " + ", ".join(knock_miss))
    return {
        "score": score,
        "knocked_out": bool(knock_miss),
        "parsed": parsed,
        "breakdown": {
            **parts_shown, "deduction": deduction,
            "max": maxima, "not_assessed": not_assessed,
            "outcomes_credited": [o.get("quote", "") for o in credited],
            "method": match_data.get("method", "ai"),
            "required_missing": req_miss, "knockouts_missing": knock_miss,
        },
        "explanation": "; ".join(parts),
    }
