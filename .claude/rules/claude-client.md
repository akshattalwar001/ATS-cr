---
paths:
  - "app/claude_client.py"
  - "app/llm.py"
  - "app/review.py"
  - "app/job_autofill.py"
  - "app/skill_matching.py"
  - "app/skill_library.py"
---

# Claude client (`app/claude_client.py`, specs/011)

- The only module that imports `anthropic`. `text()`, `structured()` (`messages.parse` with a Pydantic model, one retry when the schema is not met) and `astructured()`. Any failure raises `ClaudeError` with a Quality page outcome (`skipped`, `rate_limited`, `unreadable`, `failed`); callers keep their fail-silent results.
- Fast tier (Haiku) with effort `low`, strong tier (Sonnet) with effort `medium` and server-side refusal fallback. No `temperature` (rejected; thinking is always on). The SDK retries 429/5xx.
- Callers open the `ai_span` and pass it as `span=`; usage and model go on it, content only with `ATS_TRACING_CONTENT=1` and never for autofill. Tests use the `fake_claude` fixture (`tests/conftest.py`).
