"""Match an email subject to an open job title (specs/009).

Pure rules, no database and no network, so the same subject and titles always give the same job. Two kinds of word:

* **exact**: a subject word that is also a title word, after dropping generic words (the original rule).
* **close**: a title word the subject reaches only through a short form ("ML Engg" for "Machine Learning Engineer"),
  a joined or split spelling ("fullstack" / "full stack"), or one small typo in a word of 5+ letters.

Jobs are ranked by how many title terms the subject covers (a phrase and its short form are one term), then terms
covered exactly, then the lowest id. The subject never leaves this process.
"""
import re
from dataclasses import dataclass

WORD_RE = re.compile(r"[a-z0-9#+]+")

STOPWORDS = {"the", "a", "an", "and", "or", "of", "for", "to", "in", "at", "on",
             "job", "role", "position", "application", "apply", "resume", "cv",
             "senior", "junior", "lead", "staff", "i", "ii", "iii",
             "sr", "jr", "snr", "jnr"}

# Word forms that name the same role, folded to one even for exact matching (unchanged from before spec 009).
SAME_WORD = {"internship": "intern", "internships": "intern", "interns": "intern"}

# Two-word phrases folded to one word, so "machine learning" meets "ML" and "full stack" meets "fullstack".
PHRASES = {
    ("machine", "learning"): "ml", ("artificial", "intelligence"): "ai",
    ("full", "stack"): "fullstack", ("front", "end"): "frontend", ("back", "end"): "backend",
    ("dev", "ops"): "devops", ("quality", "assurance"): "qa", ("user", "experience"): "ux",
    ("user", "interface"): "ui", ("human", "resources"): "hr", ("data", "base"): "database",
}

# Short or variant forms mapped to one canonical word (or several). Extend here.
SHORT_FORMS = {
    "dev": "developer", "devs": "developer", "developers": "developer", "develop": "developer",
    "eng": "engineer", "engg": "engineer", "engr": "engineer", "engineers": "engineer", "engineering": "engineer",
    "mgr": "manager", "mngr": "manager", "managers": "manager", "mgmt": "management",
    "admin": "administrator", "admins": "administrator",
    "analysts": "analyst", "scientists": "scientist",
    "swe": ["software", "engineer"], "sde": ["software", "developer"],
    "fe": "frontend", "be": "backend", "db": "database", "dba": ["database", "administrator"],
    "ds": ["data", "scientist"], "pm": ["product", "manager"],
}

MIN_TYPO_LEN = 5


@dataclass(frozen=True)
class MatchResult:
    job: object
    kind: str  # "exact" or "close"
    exact: int
    close: int


def _raw(text: str) -> list[str]:
    return [SAME_WORD.get(w, w) for w in WORD_RE.findall((text or "").lower())]


def exact_words(text: str) -> set[str]:
    """The words the original rule compared: lowercased, generic words dropped."""
    return {w for w in _raw(text) if w not in STOPWORDS}


def _canonical(text: str) -> list[tuple[str, frozenset]]:
    """(canonical word, raw words it came from) pairs, with phrases folded and short forms expanded."""
    raw = _raw(text)
    out: list[tuple[str, frozenset]] = []
    i = 0
    while i < len(raw):
        pair = tuple(raw[i:i + 2])
        if len(pair) == 2 and pair in PHRASES:
            out.append((PHRASES[pair], frozenset(pair)))
            i += 2
            continue
        w = raw[i]
        i += 1
        if w in STOPWORDS:
            continue
        mapped = SHORT_FORMS.get(w, w)
        for m in (mapped if isinstance(mapped, list) else [mapped]):
            out.append((m, frozenset([w])))
    return out


def one_edit(a: str, b: str) -> bool:
    """True when a and b differ by one substitution, insertion, deletion or swap of neighbours."""
    if a == b:
        return False
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if la == lb:
        diff = [k for k in range(la) if a[k] != b[k]]
        if len(diff) == 1:
            return True
        return (len(diff) == 2 and diff[1] == diff[0] + 1
                and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]])
    if la > lb:
        a, b = b, a
    for k in range(len(b)):
        if a == b[:k] + b[k + 1:]:
            return True
    return False


def _close_to(s: str, t: str) -> bool:
    return s == t or (len(s) >= MIN_TYPO_LEN and len(t) >= MIN_TYPO_LEN and one_edit(s, t))


def score(subject: str, title: str) -> tuple[int, int, int]:
    """(terms covered, terms covered exactly, terms covered closely) of one job title by a subject.

    A title term is covered when a subject term equals it or is a one-letter typo of it (5+ letters). It is covered
    exactly when one of its raw title words is also a raw subject word ("machine learning" in both), otherwise closely
    ("ML" for "machine learning", "engg" for "engineer", "scientst" for "scientist"). Each title term counts once.
    """
    shared = exact_words(subject) & exact_words(title)
    s_canon = [c for c, _ in _canonical(subject)]
    exact = close = 0
    seen = set()
    for canon, raws in _canonical(title):
        if canon in seen:
            continue
        if raws & shared:
            exact += 1
        elif any(_close_to(s, canon) for s in s_canon):
            close += 1
        else:
            continue
        seen.add(canon)
    return exact + close, exact, close


def match(subject: str, jobs) -> MatchResult | None:
    """Best job for the subject, or None when no job title term is covered.

    Ranked by terms covered, then terms covered exactly, then the lowest job id (specs/009 FR-004b). The match is
    "exact" when every covered term of the winner was covered exactly, otherwise "close".
    """
    ranked = []
    for job in jobs:
        terms, e, c = score(subject, job.title)
        if terms > 0:
            ranked.append((terms, e, c, job))
    if not ranked:
        return None
    ranked.sort(key=lambda r: (-r[0], -r[1], r[3].id))
    _, e, c, job = ranked[0]
    return MatchResult(job=job, kind="close" if c else "exact", exact=e, close=c)
