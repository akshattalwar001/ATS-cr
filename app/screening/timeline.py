"""Timeline checks on the visible resume text: overlapping full-time roles and title changes.

Everything here is fixed date arithmetic, no AI. Because one finding can reject an application,
the rules are deliberately cautious: only month-level dates count for overlaps, part-time,
contract and similar roles are skipped, and education, project and certification lines are not
treated as jobs.
"""
import re
from dataclasses import dataclass
from datetime import date

from .base import Finding

MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
_MON = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_TOK = rf"(?:{_MON}\s*,?\s*(?:19|20)\d{{2}}|\d{{1,2}}\s*/\s*(?:19|20)\d{{2}}|(?:19|20)\d{{2}})"
RANGE_RE = re.compile(rf"({_TOK})\s*(?:-|–|—|to|until)\s*({_TOK}|present|current|now|ongoing|till date)", re.I)

PART_TIME_RE = re.compile(
    r"part[\s-]?time|contract|freelanc|consultan|intern\b|internship|volunteer|teaching assistant|"
    r"adjunct|self[\s-]?employed|temporary|seasonal", re.I)
EDU_RE = re.compile(
    r"bachelor|master|b\.?\s?tech|m\.?\s?tech|b\.?\s?sc|m\.?\s?sc|\bb\.?e\b|\bmba\b|ph\.?d|degree|"
    r"universit|college|institute|school|diploma|gpa|cgpa|certificat|course|bootcamp|expected", re.I)
SECTION_RE = re.compile(r"^\s*([A-Za-z &/]{3,40}?)\s*:?\s*$")
EXPERIENCE_SECTIONS = ("experience", "employment", "work history", "professional", "career")
OTHER_SECTIONS = ("education", "project", "certification", "course", "award", "publication",
                  "volunteer", "skill", "summary", "objective", "training", "achievement", "activities")

RANKS = [  # (pattern, rank); the highest matching rank wins, except intern
    (r"\bvp\b|vice president|\bchief\b|\bcto\b|\bceo\b|\bcio\b|\bcfo\b", 7),
    (r"\bhead\b|director", 6),
    (r"principal|manager|architect", 5),
    (r"\blead\b|\bstaff\b", 4),
    (r"\bsenior\b|\bsr\b\.?", 3),
    (r"engineer|developer|analyst|designer|consultant|specialist|scientist|executive|programmer|"
     r"administrator|accountant|recruiter|officer|coordinator", 2),
    (r"junior|\bjr\b\.?|associate|trainee|entry", 1),
]


@dataclass
class Role:
    title: str
    start: tuple      # (year, month or None)
    end: tuple | None  # None = present
    part_time: bool
    line: str

    def months(self, today: date):
        """(start_index, end_index) in months, or None when either side has no month."""
        if self.start[1] is None:
            return None
        s = self.start[0] * 12 + self.start[1]
        if self.end is None:
            e = today.year * 12 + today.month
        elif self.end[1] is None:
            return None
        else:
            e = self.end[0] * 12 + self.end[1]
        return (s, e) if e >= s else None

    def years_span(self, today: date):
        s = self.start[0]
        e = today.year if self.end is None else self.end[0]
        return (s, e) if e >= s else None


def _parse_tok(tok: str):
    tok = tok.strip().lower()
    m = re.match(rf"({_MON})\s*,?\s*((?:19|20)\d{{2}})", tok)
    if m:
        return int(m.group(2)), MONTHS[m.group(1)[:3]]
    m = re.match(r"(\d{1,2})\s*/\s*((?:19|20)\d{2})", tok)
    if m and 1 <= int(m.group(1)) <= 12:
        return int(m.group(2)), int(m.group(1))
    m = re.match(r"((?:19|20)\d{2})$", tok)
    if m:
        return int(m.group(1)), None
    return None


def _label(t, today: date | None = None):
    if t is None:
        return "Present"
    y, m = t
    return f"{y}" if m is None else f"{list(MONTHS)[m - 1].title()} {y}"


def _clean_title(s: str) -> str:
    s = re.sub(r"[|•·@,;:()\[\]]", " ", s)
    s = re.sub(r"\s+-\s+|\s+[–—]\s+", " ", s)
    return re.sub(r"\s+", " ", s).strip(" -–—")[:80]


def _section_kind(line: str):
    m = SECTION_RE.match(line)
    if not m:
        return None
    low = m.group(1).lower()
    if any(k in low for k in EXPERIENCE_SECTIONS):
        return "experience"
    if any(k in low for k in OTHER_SECTIONS):
        return "other"
    return None


def parse_roles(text: str) -> list[Role]:
    """Date-range lines that look like jobs. Education, projects and similar are skipped."""
    roles: list[Role] = []
    lines = [ln.strip() for ln in text.splitlines()]
    section = None
    prev = ""
    for ln in lines:
        if not ln:
            continue
        sec = _section_kind(ln)
        if sec:
            section = sec
            prev = ""
            continue
        m = RANGE_RE.search(ln)
        if m:
            if section == "other" or EDU_RE.search(ln) or EDU_RE.search(prev):
                prev = ln
                continue
            start = _parse_tok(m.group(1))
            end_raw = m.group(2).strip().lower()
            end = None if end_raw in ("present", "current", "now", "ongoing", "till date") else _parse_tok(end_raw)
            if start and (end or end_raw in ("present", "current", "now", "ongoing", "till date")):
                rest = _clean_title(RANGE_RE.sub(" ", ln))
                title = rest or _clean_title(prev)
                roles.append(Role(title=title, start=start, end=end,
                                  part_time=bool(PART_TIME_RE.search(ln) or PART_TIME_RE.search(prev)),
                                  line=ln))
        prev = ln
    return roles


def title_rank(title: str):
    low = title.lower()
    if re.search(r"\bintern\b|internship", low):
        return 0
    best = None
    for pat, rank in RANKS:
        if re.search(pat, low):
            best = rank if best is None else max(best, rank)
    return best


def merged_span_years(roles: list[Role], today: date) -> float:
    spans = sorted(s for s in (r.years_span(today) for r in roles) if s)
    total, last_end = 0, None
    for s, e in spans:
        if last_end is None or s > last_end:
            total += e - s
            last_end = e
        elif e > last_end:
            total += e - last_end
            last_end = e
    return float(total)


def _fmt_role(r: Role) -> dict:
    return {"title": r.title, "start": _label(r.start), "end": _label(r.end)}


def find_issues(text: str, today: date | None = None) -> list[Finding]:
    today = today or date.today()
    roles = parse_roles(text)
    findings: list[Finding] = []

    # Overlapping full-time roles (month-level dates only, more than one month).
    full = [r for r in roles if not r.part_time and r.months(today)]
    seen = set()
    for i, a in enumerate(full):
        for b in full[i + 1:]:
            (s1, e1), (s2, e2) = a.months(today), b.months(today)
            overlap = min(e1, e2) - max(s1, s2) + 1
            key = tuple(sorted([(a.title, a.start, a.end), (b.title, b.start, b.end)], key=str))
            if overlap > 1 and key not in seen:
                seen.add(key)
                ra, rb = _fmt_role(a), _fmt_role(b)
                findings.append(Finding(
                    kind="timeline",
                    summary=(f"Two full-time roles overlap by {overlap} months: "
                             f"{ra['title'] or 'role'} ({ra['start']} – {ra['end']}) and "
                             f"{rb['title'] or 'role'} ({rb['start']} – {rb['end']})")[:300],
                    evidence={"type": "overlap", "roles": [ra, rb], "months": overlap}))

    # Title changes between consecutive full-time roles.
    ordered = sorted((r for r in full if title_rank(r.title) is not None), key=lambda r: r.months(today)[0])
    for a, b in zip(ordered, ordered[1:]):
        ra, rb = title_rank(a.title), title_rank(b.title)
        gap = b.months(today)[0] - a.months(today)[0]
        if ra - rb >= 2:
            kind_ = "regression"
            text_ = f"Title level drops from '{a.title}' ({_label(a.start)}) to '{b.title}' ({_label(b.start)})"
        elif rb - ra >= 3 and gap < 12:
            kind_ = "jump"
            text_ = (f"Title level rises sharply from '{a.title}' ({_label(a.start)}) to "
                     f"'{b.title}' ({_label(b.start)}) within {gap} months")
        else:
            continue
        findings.append(Finding(kind="timeline", summary=text_[:300],
                                evidence={"type": kind_, "roles": [_fmt_role(a), _fmt_role(b)]}))
    return findings
