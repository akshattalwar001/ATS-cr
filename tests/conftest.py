import json
import os
import tempfile
from pathlib import Path

import pytest

# Before any test module imports the app: the database and uploads are always throwaway. Without this, a test file
# that imports the app without setting its own would open the developer's real ats.db.
_tmp = tempfile.mkdtemp()
# tools/test_postgres.py points the whole suite at a throwaway PostgreSQL through this.
os.environ["DATABASE_URL"] = os.getenv("ATS_TEST_DATABASE_URL") or f"sqlite:///{_tmp}/t.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/up"
os.environ["SECRET_KEY"] = "test-suite-session-key-0123456789abcdef"   # never writes .session_key into the repo

from app.db_update import run_steps  # noqa: E402

run_steps(os.environ["DATABASE_URL"])        # the app refuses to start on a database that is not up to date


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    """The suite must run offline. app/db.py loads .env, so a developer's real keys would otherwise
    reach the AI providers during tests. Tests that need a key set it themselves."""
    # Graph settings too: without them no token can be fetched, so an unstubbed mailbox call fails
    # instead of reading the real hiring mailbox.
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "GRAPH_TENANT_ID", "GRAPH_CLIENT_ID",
                 "GRAPH_CLIENT_SECRET", "INTAKE_MAILBOX", "INVITE_SEND"):
        monkeypatch.delenv(name, raising=False)
    # Dry-run emails go to a throwaway folder, never the developer's outbox/.
    monkeypatch.setenv("OUTBOX_DIR", f"{_tmp}/outbox")
    # Unfinished processing runs are never resumed by tests starting the app (specs/011).
    monkeypatch.setenv("ATS_RESUME_ON_STARTUP", "0")
    # Nor does the one-time skill-matching go-live re-score run when tests start the app (specs/012).
    monkeypatch.setenv("ATS_MATCHING_ROLLOUT", "0")
    monkeypatch.setenv("ATS_FAIRNESS_RESCORE", "0")
    # A committed fairness result never changes what tests see: automatic shortlisting is locked unless a test opens it.
    from app import fairness_gate
    monkeypatch.setattr(fairness_gate, "RESULT_PATH", Path(_tmp) / "no-fairness-result.json")


@pytest.fixture
def open_lock(monkeypatch, tmp_path):
    """A stored fairness pass for the scoring in use. Stubbed or keyword matches also count as AI matches, so a test
    of automatic shortlisting keeps the scores it had."""
    from app import fairness_gate, shortlisting
    path = tmp_path / "fairness_result.json"
    path.write_text(json.dumps({"result": "pass", "date": "2026-12-25", "fingerprint": fairness_gate.fingerprint()}))
    monkeypatch.setattr(fairness_gate, "RESULT_PATH", path)
    monkeypatch.setattr(shortlisting, "matched_by_ai", lambda app: True)
    return path


class FakeClaude:
    """Stand-in for app.claude_client: canned answers per step, every call recorded.

    `answers[step]` is a string (text), a dict (structured: validated into the schema), a callable
    taking (prompt, schema) or an exception instance to raise. With no answer for a step the call
    raises ClaudeError("skipped"), as with no key.
    """

    def __init__(self):
        self.answers: dict = {}
        self.calls: list[dict] = []

    def _answer(self, step, prompt, schema, system):
        from app.claude_client import ClaudeError
        self.calls.append({"step": step, "prompt": prompt, "system": system, "schema": schema})
        if step not in self.answers:
            raise ClaudeError("no fake answer", "skipped")
        a = self.answers[step]
        if callable(a) and not isinstance(a, type):
            a = a(prompt, schema)
        if isinstance(a, BaseException):
            raise a
        if schema is None:
            return a
        return a if isinstance(a, schema) else schema.model_validate(a)

    def text(self, step, prompt, *, system=None, max_tokens=4000, span=None, record_content=True):
        return self._answer(step, prompt, None, system)

    def structured(self, step, prompt, schema, *, system=None, max_tokens=8000, span=None, record_content=True):
        return self._answer(step, prompt, schema, system)

    async def astructured(self, step, prompt, schema, *, system=None, max_tokens=8000, span=None, record_content=True):
        return self._answer(step, prompt, schema, system)


@pytest.fixture
def fake_claude(monkeypatch):
    """Replace every Claude call with FakeClaude and report the key as configured."""
    from app import claude_client
    fake = FakeClaude()
    monkeypatch.setattr(claude_client, "text", fake.text)
    monkeypatch.setattr(claude_client, "structured", fake.structured)
    monkeypatch.setattr(claude_client, "astructured", fake.astructured)
    monkeypatch.setattr(claude_client, "available", lambda: True)
    return fake
