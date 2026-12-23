"""Types shared by every screening check."""
import hashlib
import json
from dataclasses import dataclass, field

FACTUAL_KINDS = ("timeline", "skill_history", "hidden_text", "duplicate", "shared_contact")


def is_serious(kind: str, evidence: dict | None) -> bool:
    """Whether a finding may reject an application (specs/016 FR-001, FR-002). Read from what the finding stores, so
    it also holds for findings made before this rule. Anything not listed, including unknown kinds, is a note to check
    that never rejects: ordinary careers and shared family phones must reach a person."""
    ev = evidence or {}
    if kind in ("hidden_text", "duplicate"):
        return True
    if kind == "shared_contact":
        return ev.get("field") == "email"
    if kind == "skill_history":
        return ev.get("type") == "tool_age"
    return False


KIND_LABELS = {
    "timeline": "Timeline",
    "skill_history": "Skill history",
    "hidden_text": "Hidden text",
    "duplicate": "Similar to another application",
    "shared_contact": "Shared contact detail",
    "plausibility": "Plausibility (AI note)",
}
# The five checks a recruiter sees, in display order. `kinds` are the finding kinds each one covers.
CHECKS = {
    "timeline": {
        "label": "Timeline", "factual": True, "kinds": ("timeline",),
        "explain": "Looks at the dates of each job for job titles that go "
                   "backwards and titles that jump further than is usual. Overlapping jobs are normal and are not flagged. "
                   "Anything found here is a note to check and never rejects.",
    },
    "skill_history": {
        "label": "Skill history", "factual": True, "kinds": ("skill_history",),
        "explain": "Compares the years claimed with a tool against how long the tool has existed, and "
                   "the total years claimed against the dated work history. Only a claim longer than the "
                   "tool has existed is serious.",
    },
    "document": {
        "label": "Document", "factual": True, "kinds": ("hidden_text",),
        "explain": "Looks inside a PDF or Word file for hidden text: white text, tiny text, or text "
                   "placed off the page. Hidden text is serious.",
    },
    "duplicates": {
        "label": "Duplicates", "factual": True, "kinds": ("duplicate", "shared_contact"),
        "explain": "Compares the wording with other people's applications, and checks whether a phone "
                   "number or email is shared by different people. A near-copy, or one email under "
                   "different names, is serious; a shared phone is a note to check.",
    },
    "plausibility": {
        "label": "AI notes", "factual": False, "kinds": ("plausibility",),
        "explain": "An AI reads the masked resume and points at statements a person may want to check. "
                   "These are prompts for a person, not facts, and they never cause a rejection.",
    },
}
CHECK_ORDER = tuple(CHECKS)
CHECK_STATUS_LABELS = {
    "passed": "Passed", "flagged": "Flagged", "not_run": "Not run", "failed": "Could not run",
    "pending": "Pending", "not_recorded": "Not recorded",
}


def check_for_kind(kind: str) -> str:
    """The check key that owns a finding kind."""
    for key, c in CHECKS.items():
        if kind in c["kinds"]:
            return key
    return kind


_VOLATILE = ("similarity", "shared_shingles", "months")


@dataclass
class Finding:
    kind: str
    summary: str
    evidence: dict = field(default_factory=dict)
    related_application_id: int | None = None
    factual: bool = True  # False only for kind="plausibility"

    @property
    def serious(self) -> bool:
        return is_serious(self.kind, self.evidence)

    def fingerprint(self) -> str:
        """Stable id for "the same finding", so recruiter notes survive a rescore."""
        stable = {k: v for k, v in self.evidence.items() if k not in _VOLATILE}
        raw = json.dumps([self.kind, self.related_application_id, stable], sort_keys=True, default=str)
        return hashlib.sha256(raw.encode()).hexdigest()


@dataclass
class ScreeningResult:
    findings: list
    rejected: bool
    status: str  # ok, partial, skipped, error
