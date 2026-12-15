"""Types shared by every screening check."""
import hashlib
import json
from dataclasses import dataclass, field

FACTUAL_KINDS = ("timeline", "skill_history", "hidden_text", "duplicate", "shared_contact")
KIND_LABELS = {
    "timeline": "Timeline",
    "skill_history": "Skill history",
    "hidden_text": "Hidden text",
    "duplicate": "Similar to another application",
    "shared_contact": "Shared contact detail",
    "plausibility": "Plausibility (AI note)",
}
_VOLATILE = ("similarity", "shared_shingles", "months")


@dataclass
class Finding:
    kind: str
    summary: str
    evidence: dict = field(default_factory=dict)
    related_application_id: int | None = None
    factual: bool = True  # False only for kind="plausibility"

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
