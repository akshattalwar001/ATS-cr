"""Skill-history checks: claimed years with a tool against the tool's age and the dated roles."""
import re
from datetime import date

from ..parser import SKILL_ALIASES
from .base import Finding
from .timeline import merged_span_years, parse_roles
from .tool_years import EXTRA_ALIASES, TOOL_RELEASE_YEAR

TOTAL_RE = re.compile(
    r"(\d{1,2})(?:\.\d)?\s*\+?\s*(?:years?|yrs?)(?:\s+of)?\s+(?:(?:professional|total|industry|relevant|work|hands-on)\s+)*experience",
    re.I)


def _aliases(tool: str) -> list[str]:
    names = SKILL_ALIASES.get(tool) or EXTRA_ALIASES.get(tool) or [tool]
    return sorted({n for n in [tool, *names] if len(n) >= 3}, key=len, reverse=True)


def _claims(text: str, tool: str) -> list[int]:
    found = []
    for alias in _aliases(tool):
        a = re.escape(alias)
        before = rf"(\d{{1,2}})\s*\+?\s*(?:years?|yrs?)(?:\s+(?:of|with|in|using))?(?:\s+[\w-]+){{0,2}}?\s+{a}(?![\w+#])"
        after = rf"(?<![\w+#]){a}(?![\w+#])[^\n.]{{0,12}}?[(:,-]\s*(\d{{1,2}})\s*\+?\s*(?:years?|yrs?)"
        for pat in (before, after):
            for m in re.finditer(pat, text, re.I):
                found.append(int(m.group(1)))
    return found


def find_issues(text: str, today: date | None = None) -> list[Finding]:
    today = today or date.today()
    findings: list[Finding] = []
    for tool, released in TOOL_RELEASE_YEAR.items():
        claims = _claims(text, tool)
        if not claims:
            continue
        years = max(claims)
        age = today.year - released
        if years > age + 1:
            findings.append(Finding(
                kind="skill_history",
                summary=(f"Claims {years} years with {tool}, first released in {released} "
                         f"(about {age} years ago)")[:300],
                evidence={"type": "tool_age", "tool": tool, "claimed_years": years,
                          "release_year": released}))

    roles = parse_roles(text)
    span = merged_span_years(roles, today)
    stated = [int(m.group(1)) for m in TOTAL_RE.finditer(text)]
    if roles and span and stated and max(stated) > span + 2:
        findings.append(Finding(
            kind="skill_history",
            summary=(f"States {max(stated)} years of experience, while the dated roles cover "
                     f"about {span:g} years")[:300],
            evidence={"type": "total_years", "claimed_years": max(stated), "role_span_years": span}))
    return findings
