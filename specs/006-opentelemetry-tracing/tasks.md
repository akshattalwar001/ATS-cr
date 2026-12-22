# Tasks: OpenTelemetry Tracing

**Input**: Design documents from `specs/006-opentelemetry-tracing/`
**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/tracing-module.md](./contracts/tracing-module.md), [quickstart.md](./quickstart.md)

**Tests**: included; the constitution requires offline tests for new code (FR-012).

## Format: `[ID] [P?] [Story] Description`

---

## Phase 1: Setup

- [X] T001 Pin `opentelemetry-api`, `opentelemetry-sdk` and `opentelemetry-exporter-otlp-proto-http` at the installed 1.46.x versions in `requirements.txt` (research R2)
- [X] T002 [P] Document `ATS_TRACING_ENDPOINT`, `ATS_TRACING_CONTENT` (with the warning that it stores candidate-derived masked text in the viewer) and `ATS_TRACING_SERVICE` in `.env.example` (contracts/tracing-module.md Environment)

---

## Phase 2: Foundational (the tracing module)

**⚠️ Blocks every story**

- [X] T003 Create `app/tracing.py` per contracts/tracing-module.md: `GENAI_CONVENTIONS` constant, private `TracerProvider` (never global, research R3) with resource `service.name`, `setup(exporter=None, processor="batch")` reading the environment (off when `ATS_TRACING_ENDPOINT` unset; non-`http(s)://` turns off with one warning; non-local host logs one warning, spec Development-phase decisions), `BatchSpanProcessor(max_queue_size=2048, max_export_batch_size=256, export_timeout_millis=3000)`, `atexit` flush (1 s) and shutdown, `reset()`, `enabled()`, `content_enabled()` (false whenever tracing is off)
- [X] T004 Add `span(name, **attributes)` to `app/tracing.py`: child span context manager, records exceptions as ERROR with `error.type` and a 200-character message, re-raises unchanged; a no-op when off; never raises its own errors (FR-005, FR-011)
- [X] T005 Add `ai_span(step, provider, model, operation="chat", agent=None)` to `app/tracing.py` yielding a handle with `.usage(input_tokens, output_tokens, response_model)` and `.content(prompt, response)`; span name `"{operation} {model}"` and attributes per data-model.md AI call span attributes (`gen_ai.operation.name`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.response.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens` omitted when None, `gen_ai.agent.name`, `ats.ai.step`); content only when `content_enabled()`, as JSON `gen_ai.input.messages`/`gen_ai.output.messages` truncated to 8,000 characters
- [X] T006 Add `set_outcome(outcome)` to `app/tracing.py`: sets `ats.ai.outcome` on the current AI span; `failed`, `unreadable` and `rate_limited` set ERROR status and `error.type` (research R6)
- [X] T007 Call `tracing.set_outcome(outcome)` from `app/ai_calls.py` `record()` inside its existing try block, so the Quality page row and the span share one call site (FR-015)
- [X] T008 Call `tracing.setup()` once at startup in `app/main.py`, next to `ai_calls.prune`, inside try/except
- [X] T009 [P] Write `tests/test_tracing.py` foundation tests with an in-memory exporter and `processor="simple"`: off by default sends nothing; `span` nesting and ERROR status; `ai_span` attribute names and omitted tokens; content absent unless `ATS_TRACING_CONTENT=1` and absent when tracing off; `set_outcome` via `ai_calls.record`; an exporter that raises never propagates; a malformed endpoint turns tracing off; `reset()` restores off

**Checkpoint**: tracing can be turned on and off safely; nothing calls it yet besides `ai_calls`.

---

## Phase 3: User Story 1 - One application's journey as a timeline (P1) 🎯 MVP

**Independent Test**: with an in-memory exporter, processing one application yields one `ats.process_application` trace with every stage and check span nested (quickstart step 3 with a real viewer).

- [X] T010 [US1] In `app/pipeline.py`, open root span `ats.process_application` with `ats.application.id` in `process_application`, and child spans `ats.stage.read`, `ats.stage.scoring`, `ats.stage.decisions`, `ats.stage.review` around those blocks of `_process` (data-model.md span catalogue)
- [X] T011 [US1] In `app/screening/__init__.py` `collect_findings`, wrap each of the five checks in `tracing.span("ats.check.<key>")` and set `ats.check.flagged` to the finding count
- [X] T012 [P] [US1] In `app/llm.py`, open the AI span before the key check so a skipped call is still a span with outcome `skipped` (spec edge case); wrap the Anthropic call in `tracing.ai_span("llm_score", "anthropic", MODEL)`; record `msg.usage.input_tokens`/`output_tokens` and `msg.model`; content = masked prompt and reply text
- [X] T013 [P] [US1] In `app/review.py`, open the AI span before the key check (skips recorded, as in T012); wrap the Groq call in `tracing.ai_span("review", "groq", MODEL)`; record `usage.prompt_tokens`/`completion_tokens` and response `model`; content = masked prompt and reply text
- [X] T014 [P] [US1] In `app/screening/plausibility.py`, the same as T013 with step `plausibility`
- [X] T015 [US1] In `app/interview/engine.py`, open root spans `ats.interview.prepare`/`evaluate`/`summarize` with `ats.interview.id` and `ats.application.id`, and wrap each `_run_*` agent call in `tracing.ai_span(step, provider, model_for(agent), operation="invoke_agent", agent=agent)` using `_shared.provider()`; when content recording is on, record the agent's inputs (question, candidate answer, reference) and output as content (spec Development-phase decisions)
- [X] T016 [US1] Extend `tests/test_tracing.py`: a processed application yields the full span tree with correct parents; AI spans carry the step and outcome; a stubbed Groq response with usage records tokens; a default trace contains no candidate name, email, phone, resume text or prompt (SC-004); an interview step span carries the interview id

---

## Phase 4: User Story 2 - Tracing never gets in the way (P1)

**Independent Test**: tracing on with an unreachable endpoint; a batch of applications gets identical scores and decisions to tracing off.

- [X] T017 [US2] Add to `tests/test_tracing.py`: with the real batch processor pointed at an unreachable local port, processing applications returns identical `score`, `auto_status`, `status` and `decision_source` to tracing off and raises nothing; the full existing suite passes with tracing off (FR-010, FR-012, SC-003)
- [X] T018 [US2] Measure processing time for 50 synthetic applications with tracing off and with an unreachable endpoint (script under `specs/006-opentelemetry-tracing/` or a pytest marked slow and skipped by default) and record the result against the 5% limit in this task's notes (SC-003) — Result 2026-12-22: 50 applications, 9.84 s off vs 9.93 s with an unreachable endpoint (+0.9%); outcome digests identical.

---

## Phase 5: User Story 3 - From an evaluation result to its AI calls (P2)

**Independent Test**: a stub evaluation set run with the in-memory exporter yields one `ats.eval.case` trace per case with labels, result and nested AI spans.

- [X] T019 [US3] Add `eval_case(set_name, case_id, run_id, expected)` to `app/tracing.py` returning a handle with `.activate()` (context manager making it current) and `.end(result)` setting `ats.eval.result` (data-model.md span catalogue)
- [X] T020 [US3] In `evals/runner.py`, give `Context` a `run_id` and `case(case)` context manager backed by `tracing.eval_case`; after each set is scored, end every case span with `passed`, `failed` (id in `failing`) or `could_not_run` (id in `errors`)
- [X] T021 [US3] In `evals/__main__.py`, create the run id before execution, pass it to the runner, call `tracing.setup()` after `isolation.isolate()`, and flush at the end; in `evals/report.py` print the run id and, when tracing was on, a hint to filter `ats.eval.run_id` in the viewer (FR-017)
- [X] T022 [US3] Wrap each case's work in `ctx.case(c)` in every set under `evals/sets/` (interview_grader, interview_questions, interview_report, review, llm_score, fairness, screening)
- [X] T023 [US3] Add to `tests/test_tracing.py` (or `tests/test_evals_runner.py`): a stub set's cases each produce an `ats.eval.case` span with set, case id, run id, expected and result; AI spans made inside nest under it; with tracing off the run is unchanged (FR-018)

---

## Phase 6: User Story 4 - Change the viewer or the naming in one place (P2)

- [X] T024 [US4] Add a test in `tests/test_tracing.py` that greps the application and evals packages and asserts no module other than `app/tracing.py` imports `opentelemetry` (FR-013, SC-006)
- [X] T025 [US4] Run quickstart step 6 (Jaeger) or, if Docker is unavailable, point `ATS_TRACING_ENDPOINT` at a second local OTLP receiver and confirm traces arrive with no code change; record the outcome here (SC-005) — Result 2026-12-22: Jaeger all-in-one received the same 11-span trace with only ATS_TRACING_ENDPOINT changed.

---

## Phase 7: Polish

- [X] T026 [P] Update `CLAUDE.md`: tracing commands (start Phoenix, turn tracing on), `app/tracing.py` in Architecture, the settings, and an invariant that only `app/tracing.py` imports OpenTelemetry (FR-019)
- [X] T027 Run `pytest`; all tests pass offline
- [X] T028 Run quickstart steps 2–5 with a local Phoenix if available and record the outcome; otherwise record that only offline checks were run
- [X] T029 Mark `specs/006-opentelemetry-tracing/spec.md` Status as `Implemented` after converge finds no gaps

---

## Dependencies

- Phase 1 → Phase 2 → US1 → US2 (US2's tests exercise US1's spans).
- US3 needs Phase 2 and the AI spans from US1 (T012–T015) to have something to nest.
- US4 needs all instrumentation in place.

## Parallel examples

- Phase 2: T009 alongside T004–T006 once T003 exists.
- US1: T012, T013, T014 touch different files.

## Implementation strategy

MVP = Phases 1–4 (application traces that never get in the way). Then US3 (evaluation traces), US4, polish.
