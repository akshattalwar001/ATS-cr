import pytest


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    """The suite must run offline. app/db.py loads .env, so a developer's real keys would otherwise
    reach the AI providers during tests. Tests that need a key set it themselves."""
    # Graph settings too: without them no token can be fetched, so an unstubbed mailbox call fails
    # instead of reading the real hiring mailbox.
    for name in ("GROQ_API_KEY", "ANTHROPIC_API_KEY", "GRAPH_TENANT_ID", "GRAPH_CLIENT_ID", "GRAPH_CLIENT_SECRET",
                 "INTAKE_MAILBOX"):
        monkeypatch.delenv(name, raising=False)
