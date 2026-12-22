"""Lay a resume's extracted text out in the standard sections a recruiter expects.

Pure Python, no AI, nothing is added, removed or reworded: every non-blank source line appears exactly once in
the output, unchanged. Only the order and the grouping change. Lines that cannot be placed go to "Other" and the
result says it could not be fully organised. See specs/003-ats-v1-product-scope (FR-004 to FR-008).

The formatter is for the recruiter's own screen. Scoring and every AI call keep seeing only masked text.
"""
import re
from dataclasses import dataclass, field

from .screening.timeline import RANGE_RE, _parse_tok

MIN_WORDS = 30  # same floor the pipeline uses for "almost nothing was extracted"

SECTION_ORDER = ("header", "summary", "experience", "education", "skills", "certifications", "projects", "other")
SECTION_LABELS = {
    "header": "Contact", "summary": "Summary", "experience": "Work experience", "education": "Education",
    "skills": "Skills", "certifications": "Certifications", "projects": "Projects", "other": "Other",
}

# Headings the formatter recognises (whole line, case-insensitive). The value is the section they start.
_HEADINGS: dict[str, str] = {}
for _key, _names in {
    "summary": ["summary", "professional summary", "executive summary", "profile", "professional profile",
                "about me", "about", "objective", "career objective", "personal statement"],
    "experience": ["experience", "work experience", "professional experience", "employment",
                   "employment history", "work history", "career history", "relevant experience",
                   "professional background"],
    "education": ["education", "academic background", "education and training", "qualifications",
                  "academic qualifications"],
    "skills": ["skills", "technical skills", "key skills", "core competencies", "skills and tools",
               "technologies", "tools", "competencies", "core skills"],
    "certifications": ["certifications", "certificates", "licenses", "licences", "certifications and licenses",
                       "training", "courses"],
    "projects": ["projects", "personal projects", "selected projects", "key projects"],
    # Recognised headings that have no section of their own: their content is placed in Other on purpose.
    "other": ["interests", "hobbies", "languages", "references", "awards", "achievements", "publications",
              "volunteer", "volunteering", "volunteer experience", "activities", "additional information"],
}.items():
    for _n in _names:
        _HEADINGS[_n] = _key

_BULLET_RE = re.compile(r"^\s*[-•*–·▪●◦]\s+")
ENTRY_SECTIONS = ("experience", "education", "projects")
_PRESENT = ("present", "current", "now", "ongoing", "till date")


def _norm(line: str) -> str:
    return re.sub(r"\s+", " ", line).strip()


def _heading_key(line: str) -> str | None:
    s = _norm(line).strip(":").strip().lower()
    if not s or len(s.split()) > 4 or len(s) > 40:
        return None
    return _HEADINGS.get(s)


@dataclass
class Entry:
    lines: list[str]
    dates: str = ""          # a display label read from one of the lines; the line itself stays whole
    sort_key: tuple = (0, 0)  # (end, start) as year*12+month; present sorts first


@dataclass
class Section:
    key: str
    label: str
    titles: list[str] = field(default_factory=list)   # the heading line(s) as written in the resume
    lines: list[str] = field(default_factory=list)    # plain content (summary, skills, ...)
    entries: list[Entry] = field(default_factory=list)  # grouped content (experience, education, projects)


@dataclass
class FormattedResume:
    sections: list[Section]
    complete: bool
    note: str = ""


def _ym(tok) -> int | None:
    if tok is None:
        return None
    y, m = tok
    return y * 12 + (m or 1)


def _date_info(line: str):
    """(label, (end, start)) for the first date range in a line, or None."""
    m = RANGE_RE.search(line)
    if not m:
        return None
    start = _ym(_parse_tok(m.group(1)))
    end_raw = m.group(2).strip().lower()
    end = 9999 * 12 if end_raw in _PRESENT else _ym(_parse_tok(m.group(2)))
    if start is None or end is None:
        return None
    return _norm(m.group(0)), (end, start)


def _group_entries(lines: list[str]) -> list[Entry]:
    """Group a section's lines into entries. A date-range line starts a new entry unless the entry so far has no
    date and is only one or two heading lines (employer, title) that the date line belongs to."""
    entries: list[Entry] = []
    cur: Entry | None = None
    for i, ln in enumerate(lines):
        info = _date_info(ln)
        is_bullet = bool(_BULLET_RE.match(ln))
        # A plain line after an entry's bullets that is followed by a date line is the next entry's heading.
        starts_next = (cur is not None and cur.dates and not info and not is_bullet
                       and any(_BULLET_RE.match(x) for x in cur.lines)
                       and any(_date_info(lines[j]) for j in (i + 1, i + 2) if j < len(lines)))
        if cur is None:
            cur = Entry(lines=[ln])
        elif starts_next:
            entries.append(cur)
            cur = Entry(lines=[ln])
        else:
            heading_only = (not cur.dates) and len(cur.lines) <= 2 and not any(_BULLET_RE.match(x) for x in cur.lines)
            if info and cur.dates and not is_bullet:
                entries.append(cur)
                cur = Entry(lines=[ln])
            elif info and not cur.dates and not heading_only:
                entries.append(cur)
                cur = Entry(lines=[ln])
            else:
                cur.lines.append(ln)
        if info and not cur.dates:
            cur.dates, cur.sort_key = info
    if cur is not None:
        entries.append(cur)
    return entries


def format_resume(text: str) -> FormattedResume:
    src = [_norm(x) for x in (text or "").splitlines()]
    src = [x for x in src if x]
    words = sum(len(x.split()) for x in src)

    sections: dict[str, Section] = {}
    unplaced: list[str] = []   # lines that belong to no recognised place
    current: str | None = None
    leading: list[str] = []

    def sec(key: str) -> Section:
        if key not in sections:
            sections[key] = Section(key=key, label=SECTION_LABELS[key])
        return sections[key]

    seen_heading = False
    for ln in src:
        key = _heading_key(ln)
        if key:
            seen_heading = True
            current = key
            sec(key).titles.append(ln)
            continue
        if not seen_heading:
            leading.append(ln)
        else:
            sec(current).lines.append(ln)

    # Lines before the first heading: a short contact block at the top, anything longer is unplaced.
    head: list[str] = []
    for ln in leading:
        if len(head) < 4 and len(ln.split()) <= 12 and not unplaced:
            head.append(ln)
        else:
            unplaced.append(ln)
    if head:
        sec("header").lines.extend(head)
    if unplaced:
        sec("other").lines.extend(unplaced)

    for key in ENTRY_SECTIONS:
        if key in sections and sections[key].lines:
            entries = _group_entries(sections[key].lines)
            dated = sorted((e for e in entries if e.dates), key=lambda e: e.sort_key, reverse=True)
            sections[key].entries = dated + [e for e in entries if not e.dates]
            sections[key].lines = []

    ordered = [sections[k] for k in SECTION_ORDER if k in sections]
    notes = []
    if words < MIN_WORDS:
        notes.append("Very little text could be read from this file, so the layout below may be incomplete.")
    if not seen_heading and src:
        notes.append("No section headings were found, so nothing could be organised.")
    elif unplaced:
        notes.append("Some lines could not be placed in a section and are shown under Other.")
    return FormattedResume(sections=ordered, complete=not notes, note=" ".join(notes))


def output_lines(fr: FormattedResume) -> list[str]:
    """Every line the formatted view holds, for checking nothing was lost, added or changed."""
    out: list[str] = []
    for s in fr.sections:
        out.extend(s.titles)
        out.extend(s.lines)
        for e in s.entries:
            out.extend(e.lines)
    return out
