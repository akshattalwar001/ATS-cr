import pytest


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    """The suite must run offline. app/db.py loads .env, so a developer's real keys would otherwise
    reach the AI providers during tests. Tests that need a key set it themselves."""
    for name in ("GROQ_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(name, raising=False)
