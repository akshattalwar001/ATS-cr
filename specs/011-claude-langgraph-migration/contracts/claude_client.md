# Contract: `app/claude_client.py`

The only module that imports `anthropic`. Every AI step calls it; tests replace it (`fake_claude` in
`tests/conftest.py`).

```text
class ClaudeError(RuntimeError)            # any failure; .outcome is the Quality page outcome:
                                           # skipped (no key), rate_limited, unreadable (stop_reason other than
                                           # end_turn, schema not met twice), failed (anything else)

available() -> bool                        # ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN is set
tier(step: str) -> "fast" | "strong"       # strong: interview_preparation, interview_evaluation, interview_overall
model_for(step: str) -> str                # ATS_MODEL_<STEP> > legacy override (Claude names only) > tier default

text(step, prompt, *, system=None, max_tokens=4000, span=None, record_content=True) -> str
structured(step, prompt, schema, *, system=None, max_tokens=8000, span=None, record_content=True) -> BaseModel
async astructured(...same...) -> BaseModel # async client, used by the interview graph
```

Behaviour:
- Model from `model_for(step)`; `output_config.effort` `low` for the fast tier, `medium` for the strong tier;
  no `temperature` (rejected by these models; thinking is always on).
- SDK retries (`max_retries=2`, honours `retry-after`); timeout 60 s fast, 180 s strong.
- `structured` uses `messages.parse(output_format=schema)`; one retry when the answer is unreadable
  (`schema_enforcement_failed`, validation error). Strong-tier calls use the beta endpoint with
  server-side refusal fallback (`betas=["server-side-fallback-2026-07-01"]`, `fallbacks="default"`);
  verified live on 2026-12-23.
- **Spans are opened by the caller**, not here: each caller wraps the call in
  `tracing.ai_span(step, "anthropic", model_for(step))` (the interview engine uses its `invoke_agent`
  span) and passes it as `span=`. The client records token usage and response model on it, and the prompt
  and answer only when `record_content` is true (content itself is recorded only with
  `ATS_TRACING_CONTENT=1`). Job autofill passes `record_content=False`, so pasted text never goes on a
  trace (specs/008). This keeps one span per AI call.
- The client does not call `ai_calls.record`; callers record the outcome (`ClaudeError.outcome` on failure).
- Never logs prompts or outputs. Callers pass masked text only.

Callers and their fail-silent results (unchanged contracts):

| Caller | Step | Call | On `ClaudeError` |
|---|---|---|---|
| `llm.llm_score` | `llm_score` | `structured` | returns `None` |
| `review.generate_review` | `review` | `text` | returns `""` |
| `job_autofill.extract_job_fields` | `job_autofill` | `structured`, `record_content=False` | `AutofillResult` with that outcome |
| `screening.plausibility.plausibility_notes` | `plausibility` | `structured` | raises `PlausibilityUnavailable`; run `partial` |
| `interview.graph` nodes | `interview_*` | `astructured` | raises to the engine, which sets `status="error"` |
