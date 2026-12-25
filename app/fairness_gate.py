"""The lock on automatic shortlisting (constitution II): open only with a stored fairness pass for the scoring in use.

`app/data/fairness_result.json` holds {"result": "pass"|"fail", "date": "YYYY-MM-DD", "fingerprint": "..."}. The fairness
test writes it (US-28); it is reviewed and released like code, so no setting can point elsewhere or skip the check.
Anything missing or unexpected means locked, and `check()` never raises.

The fingerprint covers the whole files that decide what a resume scores, plus the live model and number of AI votes.
Any edit to those files, a comment included, locks shortlisting until the test is run again.
"""
import hashlib
import json
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

from . import claude_client, skill_matching

APP_DIR = Path(__file__).resolve().parent
RESULT_PATH = APP_DIR / "data" / "fairness_result.json"
SCORING_FILES = ("parser.py", "skill_matching.py", "skill_library.py", "scoring.py", "claude_client.py",
                 "screening/timeline.py", "screening/base.py", "orchestration/processing.py")
LOCKED = "Locked until the fairness test passes."


@dataclass(frozen=True)
class Lock:
    state: str                   # open | missing | failed | unreadable | outdated
    run_on: date | None = None

    @property
    def locked(self) -> bool:
        return self.state != "open"

    @property
    def reason(self) -> str:
        """The sentence shown on the job form; empty when open."""
        if not self.locked:
            return ""
        if self.run_on is None:
            return LOCKED
        day = f"{self.run_on.day} {self.run_on:%b %Y}"
        if self.state == "failed":
            return f"{LOCKED} Last run {day}: not passed."
        return f"{LOCKED} Scoring has changed since the last run on {day}."


def files_hash(root: Path = APP_DIR, names=SCORING_FILES) -> str:
    h = hashlib.sha256()
    for name in names:
        h.update(name.encode())
        h.update((root / name).read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


@lru_cache(maxsize=1)
def _code_hash() -> str:
    return files_hash()          # hashed once: it describes the code this process is running


_code_hash()


def fingerprint() -> str:
    live = f"{claude_client.model_for(skill_matching.STEP)}\n{skill_matching.votes_setting()}"
    return hashlib.sha256(f"{_code_hash()}\n{live}".encode()).hexdigest()


def check() -> Lock:
    try:
        if not RESULT_PATH.exists():
            return Lock("missing")
        data = json.loads(RESULT_PATH.read_text(encoding="utf-8"))
        result, stored = data["result"], data["fingerprint"]
        run_on = date.fromisoformat(data["date"])
        if result not in ("pass", "fail") or not isinstance(stored, str) or not stored:
            return Lock("unreadable")
        if result == "fail":
            return Lock("failed", run_on)
        if stored != fingerprint():
            return Lock("outdated", run_on)
        return Lock("open", run_on)
    except Exception:
        return Lock("unreadable")
