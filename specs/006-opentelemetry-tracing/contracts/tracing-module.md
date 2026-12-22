# Contract: `app/tracing.py`

The only module that imports OpenTelemetry. Every function is safe to call when tracing is off (no-op) and never
raises into callers.

```text
setup(exporter=None, processor="batch") -> bool
    Configure from env (ATS_TRACING_ENDPOINT, ATS_TRACING_CONTENT, ATS_TRACING_SERVICE). Returns True when on.
    Tests pass an in-memory exporter and processor="simple". Idempotent.
reset() -> None
    Shut down and return to the off state (tests).
enabled() -> bool
content_enabled() -> bool

span(name: str, **attributes) -> context manager
    A generic child span (pipeline stages, checks, interview steps). Exceptions inside mark the span ERROR and
    re-raise unchanged.

ai_span(step: str, provider: str, model: str, operation: str = "chat", agent: str | None = None) -> context manager
    yields an AISpan handle with:
      .usage(input_tokens: int | None, output_tokens: int | None, response_model: str | None)
      .content(prompt: str | None, response: str | None)   # recorded only when content_enabled()
set_outcome(outcome: str) -> None
    Called by ai_calls.record: writes ats.ai.outcome on the current AI span; failed/unreadable/rate_limited set ERROR.

eval_case(set_name, case_id, run_id, expected) -> handle with .activate() context manager and .end(result)
    Used by evals/runner.py Context.case.

GENAI_CONVENTIONS: str   # the conventions version this module follows
```

## Environment

| Variable | Default | Meaning |
|---|---|---|
| `ATS_TRACING_ENDPOINT` | unset (off) | OTLP/HTTP traces URL, e.g. `http://localhost:6006/v1/traces` |
| `ATS_TRACING_CONTENT` | unset (off) | `1` records masked prompts and responses in AI spans |
| `ATS_TRACING_SERVICE` | `ats` | `service.name` of the traces |
