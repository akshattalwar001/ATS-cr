# Research: OpenTelemetry Tracing

**Feature**: [spec.md](./spec.md) | **Plan**: [plan.md](./plan.md) | **Date**: 2026-12-22

## R1. Standard and naming

- **Decision**: OpenTelemetry traces with the official GenAI semantic conventions (owner decision). AI call spans
  use `gen_ai.operation.name`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.response.model`,
  `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.agent.name` (interview agents) and `error.type`;
  span names follow the convention `"{operation} {model}"`. Opt-in content uses `gen_ai.input.messages` and
  `gen_ai.output.messages`. Application-specific attributes use an `ats.` prefix (`ats.application.id`,
  `ats.interview.id`, `ats.ai.step`, `ats.ai.outcome`, `ats.eval.*`).
- **Version pinned in code**: the module records the conventions it follows as a constant
  (`GENAI_CONVENTIONS = "OpenTelemetry semantic conventions, GenAI (Development), as of v1.41 / 2026-12"`).
- **Rationale**: vendor-neutral; the GenAI conventions are still in Development status, so all names live in one
  module (FR-013, FR-014).
- **Alternatives**: OpenInference (Phoenix's native scheme; rejected by the owner as viewer-specific); OpenLLMetry
  auto-instrumentation (patches SDKs; we call Groq through raw httpx and CrewAI, and want explicit control).
- **Sources**: [GenAI spans](https://opentelemetry.io/docs/specs/semconv/gen-ai/gen-ai-spans/),
  [GenAI attribute registry](https://opentelemetry.io/docs/specs/semconv/attributes-registry/gen-ai/).

## R2. Libraries

- **Decision**: use the already-installed `opentelemetry-api`/`-sdk` 1.46.1 and
  `opentelemetry-exporter-otlp-proto-http` (pulled in by CrewAI). Pin them explicitly in `requirements.txt` so the
  app does not depend on CrewAI's transitive choice.
- **Rationale**: no new download; the HTTP exporter needs no gRPC build on Windows.
- **Alternatives**: gRPC exporter (heavier dependency, no gain locally).

## R3. Provider isolation

- **Decision**: the module builds its **own** `TracerProvider` and never calls `trace.set_tracer_provider`.
- **Rationale**: CrewAI creates a private provider for its own telemetry (checked: it does not set the global one).
  Keeping ours private means no library's spans mix into ATS traces and no global `OTEL_*` variable unexpectedly
  turns ATS tracing on. Out of scope per spec: tracing third-party internals.
- **Consequence**: tracing is configured with app-specific variables (R4), not the standard `OTEL_EXPORTER_*` ones.

## R4. Configuration

- **Decision**: `ATS_TRACING_ENDPOINT` (full OTLP/HTTP traces URL, e.g. `http://localhost:6006/v1/traces`) turns
  tracing on; unset means off (FR-008). `ATS_TRACING_CONTENT=1` turns on masked prompt/response recording
  (FR-007, off by default). `ATS_TRACING_SERVICE` names the service (default `ats`).
- **Validation**: an endpoint that is not an `http(s)://` URL turns tracing off with one log warning (spec edge case).
- **Swapping viewers** (FR-009): any OTLP/HTTP receiver works by changing the URL: Phoenix
  `http://localhost:6006/v1/traces`, Jaeger `http://localhost:4318/v1/traces`, Langfuse
  `http://localhost:3000/api/public/otel/v1/traces` (with auth header, out of scope now).

## R5. Never blocking (Principle IV)

- **Decision**: `BatchSpanProcessor` (background thread, queue 2048, batch 256, export timeout 3 s). Exporter errors
  are swallowed by the SDK and logged once; every public function of the module wraps its own body in
  try/except and degrades to a no-op. On process exit, `atexit` calls `force_flush(1000 ms)` then `shutdown`.
- **Rationale**: the pipeline thread only enqueues spans; a down viewer costs dropped spans, not time (SC-003).
- **Alternatives**: `SimpleSpanProcessor` (synchronous export: blocks on a down viewer; rejected).

## R6. Feeding traces and the Quality page from one place (FR-015)

- **Decision**: AI modules wrap each call in `tracing.ai_span(step, provider, model, operation)`. The existing
  `ai_calls.record(step, outcome, ...)` additionally calls `tracing.set_outcome(outcome)`, which writes
  `ats.ai.outcome` (and error status for `failed`/`unreadable`/`rate_limited`) onto the current AI span. One call
  site therefore feeds both the `AICall` row and the span, so they cannot disagree.
- **Token counts**: Groq (OpenAI-compatible) responses carry `usage.prompt_tokens`/`completion_tokens`; Anthropic
  responses carry `usage.input_tokens`/`output_tokens`; they are mapped to `gen_ai.usage.*`. CrewAI agent results do
  not expose usage reliably; their spans omit tokens (spec edge case).

## R7. Pipeline and interview spans

- **Decision**: `pipeline.process_application` opens the root span `ats.process_application`
  (`ats.application.id`). Stages are child spans named after `progress.STAGES` (`ats.stage.read`, ...). Each
  screening check is wrapped where `collect_findings` calls it. Interview engine steps `prepare`, `evaluate`,
  `summarize` open root spans `ats.interview.<step>` with `ats.interview.id`; agent calls are `invoke_agent` GenAI
  spans with `gen_ai.agent.name`.
- **Concurrency**: OpenTelemetry context is per thread/async task, so concurrent applications never share spans.

## R8. Evaluation bench (FR-016–FR-018)

- **Decision**: the runner's `Context` gains `case(case)`, a context manager that opens (or re-enters) one span
  `ats.eval.case` per case, labelled `ats.eval.set`, `ats.eval.case_id`, `ats.eval.run_id`, `ats.eval.expected`.
  Sets wrap each case's work in it, so all AI spans for that case nest under it. After scoring, the runner sets
  `ats.eval.result` (`passed`, `failed`, `could_not_run`) from the set's failing and error lists and ends the spans.
  The report prints the run id and a viewer hint when tracing was on.
- **Rationale**: labelled traces only (clarification 2026-12-22); works in any viewer.

## R9. Testing offline (FR-012)

- **Decision**: `tracing.setup(exporter=InMemorySpanExporter(), processor="simple")` for tests; a `tracing.reset()`
  helper restores the off state. Tests assert span names, nesting, attributes, the absence of content by default
  (SC-004), and that a failing exporter never raises.

## R10. Phoenix locally

- **Decision**: Phoenix is a developer tool, not an app dependency (spec assumption). Documented options:
  `docker run -p 6006:6006 arizephoenix/phoenix:latest`, or `pip install arize-phoenix` in a separate virtual
  environment and `phoenix serve`. Requires Phoenix ≥ 15.10.0 for automatic GenAI→OpenInference display.
- **Source**: [Phoenix release note, OTel GenAI conversion](https://arize.com/docs/phoenix/release-notes/05-2026/05-15-2026-otel-semconv-conversion).
