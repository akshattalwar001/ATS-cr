# Data Model: OpenTelemetry Tracing

**Feature**: [spec.md](./spec.md) | **Plan**: [plan.md](./plan.md)

No database changes. The "data" of this feature is the catalogue of spans and attributes, defined once in
`app/tracing.py` (FR-013).

## Span catalogue

| Span name | Parent | Where opened | Attributes |
|---|---|---|---|
| `ats.process_application` | root | `pipeline.process_application` | `ats.application.id` |
| `ats.stage.read`, `ats.stage.scoring`, `ats.stage.decisions`, `ats.stage.review` | `ats.process_application` | `pipeline._process` | — |
| `ats.check.timeline`, `ats.check.skill_history`, `ats.check.document`, `ats.check.duplicates`, `ats.check.plausibility` | `ats.process_application` | `screening.collect_findings` | `ats.check.flagged` (count) |
| `ats.interview.prepare`, `ats.interview.evaluate`, `ats.interview.summarize` | root | `interview/engine.py` | `ats.interview.id`, `ats.application.id` |
| AI call: `"{operation} {model}"` | the step that made it | `llm.py`, `review.py`, `screening/plausibility.py`, `interview/engine.py` | see below |
| `ats.eval.case` | root | `evals/runner.py` `Context.case` | `ats.eval.set`, `ats.eval.case_id`, `ats.eval.run_id`, `ats.eval.expected`, `ats.eval.result` |

## AI call span attributes

| Attribute | Value | Rule |
|---|---|---|
| `gen_ai.operation.name` | `chat` (score, review, notes) or `invoke_agent` (interview agents) | always |
| `gen_ai.provider.name` | `groq`, `anthropic` | always |
| `gen_ai.request.model` | model requested | always |
| `gen_ai.response.model` | model reported by the provider | when returned |
| `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens` | int | only when the provider returns them; never 0-filled |
| `gen_ai.agent.name` | `preparation`, `followup`, `evaluation`, `overall` | interview agents |
| `ats.ai.step` | one of `ai_calls.STEPS` | always |
| `ats.ai.outcome` | one of `ai_calls.OUTCOMES` | set by `ai_calls.record` (R6) |
| `error.type` | exception class name or `rate_limited`/`unreadable` | on failure; span status ERROR, message ≤ 200 chars |
| `gen_ai.input.messages`, `gen_ai.output.messages` | JSON, masked text | **only** when `ATS_TRACING_CONTENT=1` (FR-007) |

## Validation rules

- No attribute ever holds a candidate name, email, phone or raw resume text (FR-006; test SC-004).
- Content attributes hold only the exact masked prompt/response the AI call used, truncated to 8 000 characters.
- Error messages are truncated to 200 characters.
- Resource: `service.name` = `ATS_TRACING_SERVICE` (default `ats`).
