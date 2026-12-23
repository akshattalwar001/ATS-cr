"""What the recruiter screens show about an application (specs/014): list facts and filters, the timeline and the
skill history. Pure reads of data already stored: no database writes, no AI, no network, and nothing here changes a
score, a suggestion or a decision. Resume-derived text it returns is identity-masked (FR-020)."""
import re
from dataclasses import dataclass, field
from datetime import date
from urllib.parse import urlencode

from .parser import SKILL_ALIASES, detect_education, estimate_years, mask_identity
from .scoring import _credit
from .screening import timeline as tl

GAP_MONTHS = 3
MAX_YEARS = 60
# A date line such as "Duration: Oct 2021 - Present" leaves only the label: not a job title.
LABEL_TITLES = {"", "role", "duration", "period", "dates", "date", "tenure", "from"}


def _mask(app, text: str) -> str:
    c = app.candidate
    return mask_identity(text or "", c.name, c.email, c.phone)


# ---------------------------------------------------------------- facts and filters

def facts(app) -> dict:
    """Years and matched skills of one application. "Has the skill" is the score's own rule, so inferred counts."""
    md = app.match_data
    out = {"years": None, "years_source": "", "matched": {}, "required_matched": 0, "required_total": 0,
           "required_missing": [], "knockouts_missing": [], "has_skill_data": bool(md)}
    if not md:
        years = estimate_years(_mask(app, app.resume_text)) if app.resume_text else 0
        if years:
            out.update(years=years, years_source="resume")
        return out
    for m in md.get("skills") or []:
        has = _credit(m) > 0
        if has:
            out["matched"][m["skill"]] = m.get("type")
        if m.get("kind") == "required":
            out["required_total"] += 1
            if has:
                out["required_matched"] += 1
            else:
                out["required_missing"].append(m["skill"])
        elif m.get("kind") == "knockout" and not has:
            out["knockouts_missing"].append(m["skill"])
    exp = md.get("experience") or {}
    months, source = exp.get("overall_months"), exp.get("source", "roles")
    if months is not None and (months or source != "stated"):    # no dated roles and no stated years: unknown
        out.update(years=round(months / 12, 1), years_source=source)
    return out


@dataclass
class Filters:
    sort: str = "desc"
    min_score: float | None = None
    max_score: float | None = None
    skills: list[str] = field(default_factory=list)
    match: str = "any"
    min_years: float | None = None
    max_years: float | None = None

    @property
    def active(self) -> bool:
        return bool(self.skills) or any(v is not None for v in (self.min_score, self.max_score,
                                                               self.min_years, self.max_years))

    def query(self, view: str) -> str:
        """The page address for these filters on a status tab."""
        q = [("view", view)]
        if self.sort != "desc":
            q.append(("sort", self.sort))
        q += [(n, f"{v:g}") for n in ("min_score", "max_score", "min_years", "max_years")
              if (v := getattr(self, n)) is not None]
        q += [("skill", s) for s in self.skills]
        if self.skills and self.match != "any":
            q.append(("match", self.match))
        return urlencode(q)


def job_skill_keys(job) -> list[str]:
    return list(dict.fromkeys([*(job.required_skills or []), *(job.nice_skills or [])]))


def _number(value, top: float):
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return n if 0 <= n <= top else None


def _range(params, lo: str, hi: str, top: float):
    a, b = _number(params.get(lo), top), _number(params.get(hi), top)
    return (None, None) if a is not None and b is not None and a > b else (a, b)


def parse_filters(params, job) -> Filters:
    """Query parameters to filters. A bad value is dropped, never an error (contracts/ui.md)."""
    allowed = set(job_skill_keys(job))
    min_score, max_score = _range(params, "min_score", "max_score", 100)
    min_years, max_years = _range(params, "min_years", "max_years", MAX_YEARS)
    return Filters(sort="asc" if params.get("sort") == "asc" else "desc",
                   min_score=min_score, max_score=max_score,
                   skills=list(dict.fromkeys(s for s in params.getlist("skill") if s in allowed)),
                   match="all" if params.get("match") == "all" else "any",
                   min_years=min_years, max_years=max_years)


def _inside(value, lo, hi) -> bool:
    return (lo is None or value >= lo) and (hi is None or value <= hi)


def apply_filters(apps: list, filters: Filters, facts_by_id: dict) -> tuple[list, int]:
    """(kept applications, sorted; how many were hidden because a filter needs a figure they do not have)."""
    by_score = filters.min_score is not None or filters.max_score is not None
    by_years = filters.min_years is not None or filters.max_years is not None
    kept, hidden = [], 0
    for a in apps:
        f = facts_by_id[a.id]
        if (by_score and a.score is None) or (filters.skills and not f["has_skill_data"]) \
                or (by_years and f["years"] is None):
            hidden += 1
            continue
        if by_score and not _inside(a.score, filters.min_score, filters.max_score):
            continue
        if by_years and not _inside(f["years"], filters.min_years, filters.max_years):
            continue
        if filters.skills:
            have = [s in f["matched"] for s in filters.skills]
            if not (all(have) if filters.match == "all" else any(have)):
                continue
        kept.append(a)
    sign = 1 if filters.sort == "asc" else -1
    kept.sort(key=lambda a: (a.score is None, sign * (a.score or 0)))     # unscored last either way
    return kept, hidden


# ---------------------------------------------------------------- timeline

def _key(start, end):
    return (tuple(start) if start else None, tuple(end) if end else None)


def _interval(start, end, today: date):
    """(start_idx, end_idx exclusive, has_months) in months, end capped at today."""
    (sy, sm), now = start, today.year * 12 + today.month
    ey, em = end if end else (today.year, today.month if sm else None)
    if sm and em:
        s, e, exact = sy * 12 + sm - 1, ey * 12 + em, True
    else:
        s, e, exact = sy * 12, ey * 12, False
    return s, max(s, min(e, now)), exact


def _duration(months: int, exact: bool) -> str:
    if not exact and months < 12:
        return "under a year"
    y, m = divmod(months, 12)
    parts = ([f"{y} yr{'s' if y != 1 else ''}"] if y else []) + ([f"{m} mo"] if m and exact else [])
    text = " ".join(parts) or "under a month"
    return text if exact else f"about {text}"


def _words(s: str) -> set:
    return set(re.findall(r"[a-z0-9]+", (s or "").lower()))


def _row(title: str, start, end, today: date) -> dict:
    row = {"title": title or "Role", "start": "", "end": "", "duration": "", "skills": [], "confirmed": True,
           "overlaps": False, "gap_before": "", "findings": [], "flagged": False, "_iv": None, "_key": _key(start, end)}
    if start:
        row["_iv"] = _interval(start, end, today)
        s, e, exact = row["_iv"]
        row.update(start=tl._label(tuple(start)), end=tl._label(tuple(end) if end else None),
                   duration=_duration(e - s, exact))
    return row


def _roles(app, today: date) -> list[dict]:
    """Dated roles: the fixed reader screening uses (so findings land on them), plus what skill matching stored."""
    rows = [_row(_mask(app, r.title), r.start, r.end, today) for r in tl.parse_roles(app.resume_text or "")]
    md = app.match_data or {}
    by_ai = md.get("method") == "ai"
    used: set[int] = set()
    for r in md.get("roles") or []:
        start, end = r.get("start"), r.get("end")
        same = [i for i, row in enumerate(rows) if start and i not in used and row["_key"] == _key(start, end)]
        title = _mask(app, r.get("title", ""))
        if same:
            i = max(same, key=lambda i: len(_words(rows[i]["title"]) & _words(title)))
            row = rows[i]
            if title and row["title"].lower().strip(" .:-") in LABEL_TITLES:
                row["title"] = title
        elif not start and not re.search(r"\d", r.get("date_text") or ""):
            continue          # no date at all (usually a personal project): the timeline lists dated roles only
        else:
            row, i = _row(title, start, end, today), len(rows)
            if not start:
                row["start"] = r.get("date_text", "")
            rows.append(row)
            row["confirmed"] = bool(r.get("dates_verified", True))
        used.add(i)
        if by_ai:      # keyword matching puts every matched skill on every role, which would say nothing
            row["skills"] = list(r.get("skills") or [])
    return rows


def _gap_and_overlap(rows: list[dict]) -> None:
    dated = sorted((r for r in rows if r["_iv"]), key=lambda r: r["_iv"][:2])
    for i, a in enumerate(dated):
        for b in dated[i + 1:]:
            if min(a["_iv"][1], b["_iv"][1]) - max(a["_iv"][0], b["_iv"][0]) > 1:
                a["overlaps"] = b["overlaps"] = True
    latest = None          # (end_idx, has_months) of the furthest end so far
    for r in dated:
        s, e, exact = r["_iv"]
        if latest:
            end, end_exact = latest
            if exact and end_exact and s - end > GAP_MONTHS:
                r["gap_before"] = _duration(s - end, True)
            elif not (exact and end_exact) and s // 12 - end // 12 >= 2:   # year-only: only a clear gap
                r["gap_before"] = _duration((s // 12 - end // 12 - 1) * 12, False)
        if latest is None or e > latest[0]:
            latest = (e, exact)


def _shown(app, finding) -> dict:
    return {"f": finding, "summary": _mask(app, finding.summary)}


def timeline(app, findings: list, today: date | None = None) -> dict:
    today = today or date.today()
    rows = _roles(app, today)
    _gap_and_overlap(rows)
    rows.sort(key=lambda r: (r["_iv"] is None, *([-r["_iv"][0], -r["_iv"][1]] if r["_iv"] else [0, 0])))
    loose = []
    for f in findings:
        named = [(e.get("start"), e.get("end")) for e in (f.evidence or {}).get("roles") or []]
        hit = [r for r in rows if (r["start"], r["end"]) in named]
        for r in hit:
            r["flagged"] = True
        (hit[0]["findings"] if hit else loose).append(_shown(app, f))
    text = app.resume_text or ""
    stated = estimate_years(_mask(app, text)) if text and not rows else 0
    return {"rows": rows, "findings": loose, "education": detect_education(text), "stated_years": stated}


# ---------------------------------------------------------------- skill history

def skill_history(app, findings: list, today: date | None = None) -> dict:
    """One row per job skill: how long, how recently and in which roles. Without match data nothing is claimed."""
    md = app.match_data or {}
    f = facts(app)
    per_skill = (md.get("experience") or {}).get("per_skill") or {}
    matches = {m["skill"]: m for m in md.get("skills") or [] if m.get("kind") in ("required", "nice")}
    roles = timeline(app, [], today)["rows"]
    required = set(app.job.required_skills or [])
    rows = []
    for key in job_skill_keys(app.job):
        m = matches.get(key)
        ps = per_skill.get(key) if key in f["matched"] else None
        last = (ps or {}).get("last_used")
        rows.append({
            "skill": key, "kind": "required" if key in required else "nice",
            "assessed": m is not None, "type": f["matched"].get(key, "none"),
            "component": (m or {}).get("component", ""),
            "years": round(ps["months"] / 12, 1) if ps else None,
            "stated": bool(ps) and ps.get("source") == "stated",
            "last_used": tl._label(tuple(last)) if last else "",
            "roles": [r for r in roles if key in r["skills"]], "findings": [],
        })
    loose = []
    for finding in findings:
        tool = str((finding.evidence or {}).get("tool", "")).lower()
        row = next((r for r in rows if tool and tool in {r["skill"].lower(),
                                                          *(a.lower() for a in SKILL_ALIASES.get(r["skill"], []))}),
                   None)
        (row["findings"] if row else loose).append(_shown(app, finding))
    return {"rows": rows, "findings": loose, "method": md.get("method", "")}
