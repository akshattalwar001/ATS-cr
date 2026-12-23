# Research: Move AI to the Claude API and LangGraph

All decisions below resolve the plan's Technical Context. Model and API facts come from the Claude API
reference (cached 2026-12-10); package versions from the package index on 2026-12-23.

## R1. How every AI step calls Claude

- **Decision**: One thin module, `app/claude_client.py`, is the only code that imports `anthropic`. It offers
  two calls: `text(step, prompt, system=None, max_tokens=...)` returning a string, and
  `structured(step, prompt, schema, system=None, max_tokens=...)` returning a validated Pydantic object via
  `client.messages.parse(..., output_format=Schema)`. Both raise `ClaudeError` on any failure; the callers
  (`review.py`, `job_autofill.py`, `screening/plausibility.py`, `llm.py`, the interview nodes) keep their
  existing fail-silent contracts (`""`, `None`, no notes, interview step error).
- **Rationale**: Today four modules each hand-roll an HTTP call to Groq with their own retry loop. One
  module gives one place for the key, models, retries, tracing attributes and the stub used by tests.
  Structured outputs replace the JSON-mode prompts and CrewAI's `output_pydantic`.
- **Alternatives**: `langchain-anthropic` (`ChatAnthropic.with_structured_output`): adds a second wrapper
  over the same API, lags new model IDs (the Claude API reference warns frameworks can 400 on new IDs) and
  is not needed because LangGraph nodes are plain Python functions. Raw HTTP: rejected, the SDK is the
  supported path.

## R2. Models, thinking, effort and sampling

- **Decision**: Defaults `claude-haiku-5-5` (fast tier: review, autofill, plausibility, AI score,
  interview follow-up) and `claude-sonnet-5-6` (strong tier: interview preparation, evaluation, overall).
  Settings: `ATS_CLAUDE_FAST_MODEL`, `ATS_CLAUDE_STRONG_MODEL`, and a per-step override
  `ATS_MODEL_<STEP>` (e.g. `ATS_MODEL_REVIEW`). The existing `ATS_LLM_MODEL` and
  `LLM_MODEL_PREPARATION/_FOLLOWUP/_EVALUATION` keep working as per-step overrides.
  Effort: `output_config={"effort": "low"}` for fast-tier steps, `"medium"` (the explicit default) for
  the interview. No `temperature` is sent anywhere.
- **Rationale**: Chosen by the owner in Clarify (Q1). On Sonnet 5.6 and Haiku 5.5 thinking is always on
  and cannot be disabled; a non-default `temperature` returns 400, so today's temperature values
  (0 for autofill, 0.3 for questions) are dropped. Determinism of autofill now rests on the schema and
  prompt; its `clean_fields()` already normalises output. `max_tokens` must leave room for thinking:
  `llm_score` rises from 200 to 2,000; other steps use 4,000-16,000 (non-streaming stays under timeouts).
- **Alternatives**: Opus for grading (higher cost, owner chose Sonnet); keeping Haiku 4.5 for the AI score
  (older generation; one model family is simpler).

## R3. Retries, rate limits and refusals

- **Decision**: Use the SDK's built-in retries (`max_retries=2`, honours `retry-after` on 429/529/5xx)
  with a per-call timeout (60 s fast tier, 180 s strong tier). Remove the hand-written Groq retry loops
  and `kickoff()`'s Groq tool-call retry. Check `stop_reason`: anything other than `end_turn`
  (`max_tokens`, `refusal`, `schema_enforcement_failed`) is a `ClaudeError`; a `schema_enforcement_failed`
  response is retried once, as the API reference advises. Sonnet calls opt in to server-side refusal
  fallback (`betas=["server-side-fallback-2026-07-01"]`, `fallbacks="default"`) when the installed SDK
  exposes it on `parse`; if it does not, the call runs without it and this is noted in the docs.
- **Rationale**: The SDK already does what the hand-written loops did. Refusal fallback is the API
  reference's default for Sonnet 5.6 code.
- **Alternatives**: Keeping a custom retry loop (duplicates the SDK; constitution IV only needs
  fail-silent, not a specific retry policy).

## R4. LangGraph for application processing, with checkpoints

- **Decision**: `app/orchestration/processing.py` builds a `StateGraph` with nodes
  `read -> scoring -> screening -> decisions -> review -> finish`, the same stages and order as today's
  `pipeline._process`. `pipeline.process_application(app_id)` stays the only entry point (constitution
  III) and invokes the compiled graph with `thread_id = "application-<id>"`. Each node opens its own DB
  session, loads the application, does exactly what that stage does today (same progress marks, same
  savepoints, same audit rows), and commits. Graph state holds only `app_id`, the masked text and the
  score/breakdown/explanation handed between nodes; the raw text is read from `Application.resume_text`
  inside the node that needs it (screening), never put in state (FR-021).
- **Checkpointer**: LangGraph's maintained savers on the app's own database, chosen by `DATABASE_URL`:
  `langgraph-checkpoint-sqlite` (`SqliteSaver`, own connection to the same file with a 30 s busy
  timeout) or `langgraph-checkpoint-postgres` (`PostgresSaver`). Tests use `InMemorySaver`.
  `saver.delete_thread(thread_id)` runs in the `finish` node and when an application or candidate is
  deleted.
- **Unfinished-run tracking**: new column `Application.processing_state` (`""` | `running` | `done`),
  set to `running` when a run starts and `done` in `finish`. At startup, every `running` application is
  resumed in a background thread (FR-018). The candidate page shows **Resume processing** for a
  `running` application that has no active run in this process (FR-019).
- **One run at a time**: an in-process registry of active application ids guarded by a lock (the app runs
  as a single uvicorn worker, as `app/runs.py` already assumes). A second request is refused (FR-020).
- **Resume semantics**: invoking the graph with `None` input and the same `thread_id` continues from the
  first unfinished node. A checkpoint that fails to load (graph changed between versions) is deleted and
  the run restarts from `read`, audited as `processing_restarted` (FR-022). A re-score always deletes any
  existing checkpoint and starts fresh, as today.
- **Rationale**: Owner chose resumable checkpoints, auto-resume plus a button, and deletion on finish
  (Clarify Q2-Q4). The maintained savers handle checkpoint serialization and versioning; the stages
  already commit their results, so a resumed node sees the same DB state an uninterrupted run would.
- **Alternatives**: A custom SQLAlchemy `BaseCheckpointSaver` (one connection pool, but ~200 lines of
  checkpoint protocol to maintain); a separate checkpoint file (another file of personal data to keep
  out of git); no checkpointer (rejected by the owner).

## R5. LangGraph for the AI interview

- **Decision**: `app/interview/graph.py` builds one `StateGraph` with nodes `preparation`, `followup`,
  `evaluation`, `overall`, entered through a router on `state["agent"]`. Each node renders the same
  prompt the CrewAI agent and task rendered (role, goal, backstory become the system prompt; description
  and expected output become the user prompt) and calls `claude_client.structured` with the existing
  output models (`PreparationOutput`, etc.). `engine._run_preparation/_followup/_evaluation/_overall` keep
  their signatures and now invoke the graph, so `engine.py`'s step logic, `status="error"` with
  `error_step`, `/retry` and the tests' stubs are unchanged. No checkpointer: the interview's state is
  already persisted per step in `InterviewSession`/`InterviewTurn`.
- **Rationale**: The interview already runs one step per HTTP request with DB-persisted state and
  per-step retry (constitution IV). A long-running graph paused with `interrupt()` for each answer would
  duplicate that state and change the retry behaviour for no user-visible gain.
- **Alternatives**: Full interview graph with `interrupt()` and a checkpointer (duplicates DB state,
  larger change); calling `claude_client` directly from the engine without LangGraph (does not meet the
  owner's request to orchestrate on LangGraph).

## R6. Removing CrewAI and Groq

- **Decision**: Delete the CrewAI imports, `kickoff`, `unwrap`, `build_llm`, the CrewAI telemetry and
  cache-marker workarounds and `provider()` from `agents/_shared.py`, keeping the prompt fragments
  (`DIFFICULTY_RUBRIC`, `STYLE_GUIDE`, `job_posting_block`, `personalisation_block`). Remove `crewai` and
  `litellm` from `requirements.txt` (only CrewAI used `litellm`); the OpenTelemetry pins stay and become
  the only source of those packages. Remove `GROQ_URL`, `groq_available()` and the Groq HTTP code; the
  `*_available()` helpers now check the Anthropic credentials. `GROQ_API_KEY`, `ATS_GROQ_MODEL` and
  `INTERVIEW_LLM_PROVIDER` are ignored; if set, startup logs once that they are no longer used.
- **Rationale**: FR-003, FR-006, SC-007.

## R7. Tracing and the Quality page

- **Decision**: `tracing.ai_span(step, "anthropic", model)` wraps every `claude_client` call (provider is
  now always `anthropic`); `ai_calls.record` is unchanged. The processing graph's nodes open the same
  stage spans as today inside the existing `application_span` root. `app/tracing.py` stays the only
  OpenTelemetry importer; LangGraph is not given an OpenTelemetry callback.
- **Rationale**: FR-015 and the tracing invariant.

## R8. Evaluation bench

- **Decision**: `evals/runner.py`'s model lookup, `evals/sets/review.py` and `evals/sets/screening.py`
  read the Claude model settings instead of `ATS_GROQ_MODEL`. Cost estimates use Claude prices. The
  owner runs `--estimate-only`, then the review, screening and interview sets within
  `EVAL_SPEND_LIMIT_USD`, compares with the current baseline and accepts the new run (SC-005).
- **Rationale**: User Story 4. Runs cost money, so they are a manual step in the quickstart, not part of
  `pytest`.
