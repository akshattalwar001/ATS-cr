"""app/claude_client.py (specs/011): model choice, request shape, stop reasons, retries. No network."""
from types import SimpleNamespace

import pytest
from pydantic import BaseModel

from app import ai_calls, claude_client
from app.claude_client import ClaudeError


class Out(BaseModel):
    score: int


def _msg(stop="end_turn", text="hello", parsed=None):
    return SimpleNamespace(stop_reason=stop, model="m", usage=SimpleNamespace(input_tokens=3, output_tokens=4),
                           content=[SimpleNamespace(type="text", text=text)], parsed_output=parsed)


class _Api:
    def __init__(self, replies):
        self.replies, self.requests = list(replies), []

    def _next(self, kw):
        self.requests.append(kw)
        r = self.replies.pop(0)
        if isinstance(r, BaseException):
            raise r
        return r

    def create(self, **kw):
        return self._next(kw)

    def parse(self, **kw):
        return self._next(kw)


class _Client:
    def __init__(self, replies):
        self.messages = _Api(replies)
        self.beta = SimpleNamespace(messages=self.messages)

    def with_options(self, **kw):
        self.options = kw
        return self


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")

    def install(*replies):
        c = _Client(replies)
        monkeypatch.setattr(claude_client, "_clients", {"sync": c})
        return c
    return install


def test_default_models_and_tiers(monkeypatch):
    for v in ("ATS_CLAUDE_FAST_MODEL", "ATS_CLAUDE_STRONG_MODEL", "ATS_LLM_MODEL", "LLM_MODEL_EVALUATION"):
        monkeypatch.delenv(v, raising=False)
    strong = {"interview_preparation", "interview_evaluation", "interview_overall"}
    for step in ai_calls.STEPS:
        expected = "claude-sonnet-5-6" if step in strong else "claude-haiku-5-5"
        assert claude_client.model_for(step) == expected, step
        assert claude_client.tier(step) == ("strong" if step in strong else "fast")


def test_model_override_order(monkeypatch):
    monkeypatch.setenv("ATS_CLAUDE_FAST_MODEL", "claude-fast-x")
    assert claude_client.model_for("review") == "claude-fast-x"
    monkeypatch.setenv("ATS_LLM_MODEL", "claude-legacy")
    assert claude_client.model_for("llm_score") == "claude-legacy"
    monkeypatch.setenv("ATS_MODEL_LLM_SCORE", "claude-explicit")
    assert claude_client.model_for("llm_score") == "claude-explicit"
    # An old Groq model name in a legacy setting is ignored.
    monkeypatch.setenv("LLM_MODEL_FOLLOWUP", "groq/openai/gpt-oss-20b")
    assert claude_client.model_for("interview_followup") == "claude-fast-x"


def test_missing_key_is_skipped():
    with pytest.raises(ClaudeError) as e:
        claude_client.text("review", "p")
    assert e.value.outcome == "skipped"


def test_text_request_shape(client):
    c = client(_msg(text=" fine "))
    assert claude_client.text("review", "prompt", system="sys") == "fine"
    req = c.messages.requests[0]
    assert req["model"] == claude_client.model_for("review")
    assert req["output_config"] == {"effort": "low"}
    assert req["system"] == "sys"
    assert "temperature" not in req
    assert c.options["timeout"] == 60.0


def test_non_end_turn_is_unreadable(client):
    client(_msg(stop="max_tokens"))
    with pytest.raises(ClaudeError) as e:
        claude_client.text("review", "p")
    assert e.value.outcome == "unreadable"


def test_structured_retries_once_on_schema_failure(client):
    c = client(_msg(stop="schema_enforcement_failed"), _msg(parsed=Out(score=7)))
    assert claude_client.structured("llm_score", "p", Out).score == 7
    assert len(c.messages.requests) == 2
    assert c.messages.requests[0]["output_format"] is Out


def test_structured_gives_up_after_second_schema_failure(client):
    client(_msg(stop="schema_enforcement_failed"), _msg(stop="schema_enforcement_failed"))
    with pytest.raises(ClaudeError) as e:
        claude_client.structured("llm_score", "p", Out)
    assert e.value.outcome == "unreadable"


def test_strong_tier_uses_refusal_fallback_and_medium_effort(client):
    c = client(_msg(parsed=Out(score=1)))
    claude_client.structured("interview_evaluation", "p", Out)
    req = c.messages.requests[0]
    assert req["fallbacks"] == "default" and req["betas"] == ["server-side-fallback-2026-07-01"]
    assert req["output_config"] == {"effort": "medium"}


def test_rate_limit_outcome(client):
    import anthropic
    import httpx2
    resp = httpx2.Response(429, request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))
    client(anthropic.RateLimitError("slow down", response=resp, body=None))
    with pytest.raises(ClaudeError) as e:
        claude_client.text("review", "p")
    assert e.value.outcome == "rate_limited"


def test_usage_and_content_go_to_span(client):
    client(_msg(text="ok"))
    seen = {}

    class Span:
        def usage(self, i, o, m):
            seen["usage"] = (i, o, m)

        def content(self, p, r):
            seen["content"] = (p, r)

    claude_client.text("review", "the prompt", span=Span())
    assert seen["usage"] == (3, 4, "m")
    assert seen["content"] == ("the prompt", "ok")
