"""The only module that talks to the Claude API (specs/011, contracts/claude_client.md).

Every AI step (review, job autofill, plausibility notes, AI score, interview agents) calls `text()`,
`structured()` or `astructured()` here. `span` (an AISpan from tracing.ai_span, opened by the caller) receives token usage and, unless
`record_content=False`, the prompt and answer (recorded only when ATS_TRACING_CONTENT=1). Callers pass
identity-masked text only and keep their own
fail-silent contracts: anything that goes wrong raises `ClaudeError`, whose `outcome` is one of the
Quality page outcomes (`skipped`, `rate_limited`, `unreadable`, `failed`).

Models: a fast tier (Claude Haiku) and a strong tier (Claude Sonnet), each overridable per step.
Thinking is always on for these models, so no temperature is sent (it is rejected) and `max_tokens`
leaves room for it. The SDK retries 429/5xx itself, honouring `retry-after`.

`anthropic` is imported lazily so importing the app never needs it; tests replace the public functions.
"""
import os
import threading

FAST_DEFAULT = "claude-haiku-5-5"
STRONG_DEFAULT = "claude-sonnet-5-6"
STRONG_STEPS = ("interview_preparation", "interview_evaluation", "interview_overall")
# Older per-step settings still honoured (only when they name a Claude model).
_LEGACY = {
    "llm_score": "ATS_LLM_MODEL",
    "interview_preparation": "LLM_MODEL_PREPARATION",
    "interview_followup": "LLM_MODEL_FOLLOWUP",
    "interview_evaluation": "LLM_MODEL_EVALUATION",
    "interview_overall": "LLM_MODEL_EVALUATION",
}
_TIMEOUT = {"fast": 60.0, "strong": 180.0}
_EFFORT = {"fast": "low", "strong": "medium"}
_FALLBACK_BETA = "server-side-fallback-2026-07-01"

_lock = threading.Lock()
_clients: dict = {}


class ClaudeError(RuntimeError):
    """Any failed Claude call. `outcome` is the Quality page outcome to record."""

    def __init__(self, message: str, outcome: str = "failed"):
        super().__init__(message)
        self.outcome = outcome


def available() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"))


def tier(step: str) -> str:
    return "strong" if step in STRONG_STEPS else "fast"


def model_for(step: str) -> str:
    explicit = os.getenv(f"ATS_MODEL_{step.upper()}")
    if explicit:
        return explicit
    legacy = os.getenv(_LEGACY.get(step, ""), "") if step in _LEGACY else ""
    if legacy.startswith("claude"):
        return legacy
    if tier(step) == "strong":
        return os.getenv("ATS_CLAUDE_STRONG_MODEL") or STRONG_DEFAULT
    return os.getenv("ATS_CLAUDE_FAST_MODEL") or FAST_DEFAULT


def _client(kind: str):
    with _lock:
        if kind not in _clients:
            import anthropic
            cls = anthropic.AsyncAnthropic if kind == "async" else anthropic.Anthropic
            _clients[kind] = cls(max_retries=2)
        return _clients[kind]


def _request(step: str, prompt: str, system: str | None, max_tokens: int) -> dict:
    t = tier(step)
    req = {
        "model": model_for(step),
        "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": prompt}],
        "output_config": {"effort": _EFFORT[t]},
    }
    if system:
        req["system"] = system
    return req


def _check_stop(msg) -> None:
    reason = getattr(msg, "stop_reason", None)
    if reason != "end_turn":
        raise ClaudeError(f"Claude stopped with {reason}", "unreadable")


def _usage(span, msg) -> None:
    if span is None:
        return
    usage = getattr(msg, "usage", None)
    span.usage(getattr(usage, "input_tokens", None), getattr(usage, "output_tokens", None),
               getattr(msg, "model", None))


def _translate(exc: Exception) -> ClaudeError:
    if isinstance(exc, ClaudeError):
        return exc
    try:
        import anthropic
        import pydantic
        if isinstance(exc, anthropic.RateLimitError):
            return ClaudeError(f"rate limited: {exc}", "rate_limited")
        if isinstance(exc, (pydantic.ValidationError, ValueError)):
            return ClaudeError(f"unreadable output: {exc}", "unreadable")
    except ImportError:
        pass
    return ClaudeError(f"{type(exc).__name__}: {exc}", "failed")


def _last_text(msg) -> str:
    for block in reversed(getattr(msg, "content", None) or []):
        if getattr(block, "type", None) == "text":
            return block.text.strip()
    return ""


def _parse_kwargs(step: str, req: dict, schema) -> tuple[object, dict]:
    """Strong-tier calls opt in to server-side refusal fallback (beta) when the SDK supports it."""
    kwargs = dict(req, output_format=schema)
    if tier(step) == "strong":
        kwargs.update(betas=[_FALLBACK_BETA], fallbacks="default")
        return "beta", kwargs
    return "plain", kwargs


def text(step: str, prompt: str, *, system: str | None = None, max_tokens: int = 4000, span=None,
         record_content: bool = True) -> str:
    """Plain-text answer. Raises ClaudeError."""
    if not available():
        raise ClaudeError("Anthropic credentials are not configured", "skipped")
    req = _request(step, prompt, system, max_tokens)
    try:
        client = _client("sync").with_options(timeout=_TIMEOUT[tier(step)])
        msg = client.messages.create(**req)
        _usage(span, msg)
        _check_stop(msg)
        out = _last_text(msg)
        if not out:
            raise ClaudeError("empty answer", "unreadable")
        if span is not None and record_content:
            span.content(prompt, out)
        return out
    except Exception as exc:
        raise _translate(exc) from exc


def structured(step: str, prompt: str, schema, *, system: str | None = None, max_tokens: int = 8000, span=None,
               record_content: bool = True):
    """Answer validated against a Pydantic model; one retry if the schema was not met. Raises ClaudeError."""
    if not available():
        raise ClaudeError("Anthropic credentials are not configured", "skipped")
    req = _request(step, prompt, system, max_tokens)
    kind, kwargs = _parse_kwargs(step, req, schema)
    client = _client("sync").with_options(timeout=_TIMEOUT[tier(step)])
    api = client.beta.messages if kind == "beta" else client.messages
    last: Exception | None = None
    for _ in range(2):
        try:
            msg = api.parse(**kwargs)
            _usage(span, msg)
            _check_stop(msg)
            out = msg.parsed_output
            if out is None:
                raise ClaudeError("no structured output", "unreadable")
            if span is not None and record_content:
                span.content(prompt, out.model_dump())
            return out
        except Exception as exc:
            last = _translate(exc)
            if last.outcome != "unreadable":
                break
    raise last


async def astructured(step: str, prompt: str, schema, *, system: str | None = None, max_tokens: int = 8000,
                      span=None, record_content: bool = True):
    """Async `structured`, for the interview graph."""
    if not available():
        raise ClaudeError("Anthropic credentials are not configured", "skipped")
    req = _request(step, prompt, system, max_tokens)
    kind, kwargs = _parse_kwargs(step, req, schema)
    client = _client("async").with_options(timeout=_TIMEOUT[tier(step)])
    api = client.beta.messages if kind == "beta" else client.messages
    last: Exception | None = None
    for _ in range(2):
        try:
            msg = await api.parse(**kwargs)
            _usage(span, msg)
            _check_stop(msg)
            out = msg.parsed_output
            if out is None:
                raise ClaudeError("no structured output", "unreadable")
            if span is not None and record_content:
                span.content(prompt, out.model_dump())
            return out
        except Exception as exc:
            last = _translate(exc)
            if last.outcome != "unreadable":
                break
    raise last
