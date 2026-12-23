# Tasks: Move AI to the Claude API and LangGraph

**Input**: Design documents from `specs/011-claude-langgraph-migration/`
**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/](./contracts/), [quickstart.md](./quickstart.md)

**Tests**: Included. The spec requires the offline suite to pass (SC-003), identical outcomes (SC-002) and resume equivalence (SC-008); the quickstart names the new test files.

**Format**: `[ID] [P?] [Story] Description`. `[P]` = different files, no dependency on an unfinished task.

## Phase 1: Setup

- [X] T001 Update `requirements.txt`: add `langgraph>=1.3,<2`, `langgraph-checkpoint-sqlite>=3.2,<4`, `langgraph-checkpoint-postgres>=3.3,<4`; remove `crewai>=1.15.0` and `litellm`; keep the OpenTelemetry pins and change their comment so they no longer say "installed with CrewAI" (research R6)
- [X] T002 Install into `.venv` (`pip install -r requirements.txt`, then `pip uninstall -y crewai litellm`) and confirm `import langgraph, langgraph.checkpoint.sqlite, langgraph.checkpoint.postgres` works

---

## Phase 2: Foundational (blocks every story)

- [X] T003 Create `app/claude_client.py` per [contracts/claude_client.md](./contracts/claude_client.md): `ClaudeError`, `available()`, `tier()`, `model_for()` (order `ATS_MODEL_<STEP>` > legacy `ATS_LLM_MODEL` / `LLM_MODEL_<AGENT>` > `ATS_CLAUDE_FAST_MODEL` default `claude-haiku-5-5` / `ATS_CLAUDE_STRONG_MODEL` default `claude-sonnet-5-6`, see data-model.md Settings), `text()`, `structured()` with `messages.parse(output_format=...)` and one retry on `schema_enforcement_failed`, `astructured()` on `AsyncAnthropic`; effort `low`/`medium` by tier; no temperature; SDK `max_retries=2`, timeout 60 s/180 s; non-`end_turn` stop reasons raise; refusal fallback on strong-tier calls only if the installed SDK's `parse` accepts `betas`/`fallbacks` (research R3); every call inside `tracing.ai_span(step, "anthropic", model)` with usage; lazy `import anthropic`
- [X] T004 Add an autouse stub in `tests/conftest.py`: remove `GROQ_API_KEY` from the env list (keep the others), and add a `fake_claude` fixture that replaces `claude_client.text/structured/astructured` with canned callables and records calls; with no fixture used, any real call raises `ClaudeError` (no key)
- [X] T005 [P] Write `tests/test_claude_client.py`: model resolution order and defaults, tier mapping for every step in `ai_calls.STEPS`, no `temperature` sent, effort per tier, `stop_reason` other than `end_turn` raises, `schema_enforcement_failed` retried once, missing key raises `ClaudeError`, span opened with provider `anthropic` (fake `anthropic` client injected; no network)
- [X] T006 Add `Application.processing_state` (String(16), default `""`) in `app/models.py` per data-model.md `Application.processing_state`, and its `ALTER TABLE applications ADD COLUMN processing_state VARCHAR(16) DEFAULT ''` line in `_ensure_schema` in `app/main.py`

**Checkpoint**: claude_client works offline under test; schema has the new column.

---

## Phase 3: User Story 1 - Every AI step runs on Claude (P1) MVP

**Goal**: Review, autofill, plausibility notes and the AI score use Claude; Groq code gone from these modules.
**Independent test**: With only the Anthropic key (stubbed in tests), a processed resume gets a review, autofill fills empty fields, a plausibility note is written, and failures stay silent.

- [X] T007 [P] [US1] Rewrite `app/review.py`: remove `GROQ_URL`, `MODEL`, `groq_available()` and the httpx retry loop; `generate_review` builds the same prompt and calls `claude_client.text("review", ...)`; returns `""` on `ClaudeError`; keeps `ai_calls` recording and span content (masked text only)
- [X] T008 [P] [US1] Rewrite `app/job_autofill.py`: drop the import from `review`; `available()` uses `claude_client.available()`; `_extract` calls `claude_client.structured("job_autofill", prompt, AutofillFields)` with a Pydantic model of today's fields, then the existing `clean_fields()`/`merge()`; same outcomes, audit and "fewer than 30 words / 20,000 chars" rules
- [X] T009 [P] [US1] Rewrite `app/screening/plausibility.py`: remove `GROQ_URL` and httpx code; `plausibility_notes` calls `claude_client.structured("plausibility", prompt, NotesModel)`; notes stay `factual=False`; on `ClaudeError` no notes and the run is `partial` (as today)
- [X] T010 [P] [US1] Rewrite `app/llm.py` on `claude_client.structured("llm_score", ...)` with a `{score, reason}` model and `max_tokens` 2000; `llm_available()` uses `claude_client.available()`; returns `None` on any failure
- [X] T011 [P] [US1] Update `app/models.py` comment on `ai_review` ("Groq" -> "Claude") and `app/screening/CLAUDE.md` plausibility line (Groq -> Claude)
- [X] T012 [US1] Update `tests/test_job_autofill.py` (replace the `httpx.post` stubs with `fake_claude`: success, refusal/garbage -> failed, `ClaudeError` -> failed, no call under 30 words), and the Groq stubs in `tests/test_screening_flow.py`, `tests/test_ai_calls.py`, `tests/test_tracing.py`, `tests/test_quality_view.py`, `tests/test_evals_review_sets.py`, `tests/test_screening_checks.py` so they stub `claude_client` instead; assertions on outcomes unchanged
- [X] T013 [US1] Run `pytest`; all pass offline

**Checkpoint**: US1 complete; no Groq call left in `app/` outside the interview agents.

---

## Phase 4: User Story 2 - AI interview as a LangGraph flow on Claude (P1)

**Goal**: The four interview agents run as nodes of one LangGraph graph on Claude; CrewAI removed.
**Independent test**: With `fake_claude`, a full interview (prepare, answers, follow-ups, summary) completes; a failing node sets `status="error"` with `error_step` and Retry re-runs only that step; grading prompts contain no posting or resume text.

- [X] T014 [US2] Rewrite `app/interview/agents/_shared.py`: delete the CrewAI imports, telemetry env defaults, `_decline_first_run_trace_prompt`, cache-marker patch, `_DEFAULT_MODELS`, `_API_KEY_ENV`, `provider()`, `build_llm`, `kickoff`, `unwrap`, `_TRANSIENT_TOOL_ERRORS`, `_RETRY_AFTER`; keep `DIFFICULTY_RUBRIC`, `STYLE_GUIDE`, `job_posting_block`, `personalisation_block`; rewrite the module docstring
- [X] T015 [P] [US2] Convert `app/interview/agents/preparation.py` into a prompt builder: `build(company, role, difficulty, job_posting, candidate_context, competency) -> (system, prompt)` reproducing the agent role/goal/backstory as system and the task description + expected output as prompt; keep `PreparationOutput` and a `postprocess(output) -> dict` that joins `research_summary` into `research_notes`
- [X] T016 [P] [US2] Same conversion for `app/interview/agents/followup.py` (keep its output model and result shape)
- [X] T017 [P] [US2] Same conversion for `app/interview/agents/evaluation.py` (inputs: question, answer, reference, difficulty, notes only; keep output model; any score/verdict post-processing stays in Python)
- [X] T018 [P] [US2] Same conversion for `app/interview/agents/overall_evaluation.py` (input: company, role, difficulty, transcript only; keep output model and post-processing)
- [X] T019 [US2] Create `app/interview/graph.py` per [contracts/interview_graph.md](./contracts/interview_graph.md): `StateGraph` with router on `agent` and nodes `preparation` (strong), `followup` (fast), `evaluation` (strong), `overall` (strong), each calling the agent's `build()` then `claude_client.astructured(step, ...)` then `postprocess`; compiled once lazily; `async run(agent, **inputs) -> dict`; no checkpointer
- [X] T020 [US2] Update `app/interview/engine.py`: `_run_preparation/_followup/_evaluation/_overall` call `graph.run(...)` with unchanged signatures, spans and `ai_calls.timed`; `_agent_span` gets the model from `claude_client.model_for(step)` and provider `anthropic`; module docstring no longer mentions CrewAI; when `claude_client.available()` is false, interview set-up (in `app/interview/routes.py`) shows "AI interviews need the Anthropic key" instead of creating an interview that would fail
- [X] T021 [P] [US2] Write `tests/test_interview_graph.py`: each node calls `astructured` with the right step and tier model; evaluation and overall prompts contain no job posting block and no candidate background; preparation output has `research_notes`; a `ClaudeError` in a node surfaces to `engine` as `status="error"` with the right `error_step`, and `/retry` re-runs only that step (using `fake_claude`); an interview with turns stored before the migration continues through evaluate and summarize; the missing-key set-up message
- [X] T022 [US2] Update `tests/test_interview.py` and `tests/test_candidate_context.py` if they reference CrewAI or `provider()`; existing `_run_*` stubs stay; run `pytest`
- [X] T023 [US2] Update `app/interview/CLAUDE.md` agents paragraph: LangGraph graph on Claude, no CrewAI, model settings

**Checkpoint**: US1 + US2 complete; no Groq or CrewAI import anywhere in `app/`.

---

## Phase 5: User Story 3 - Resumable LangGraph processing (P2)

**Goal**: `process_application` runs a checkpointed graph with identical outcomes; interrupted runs resume at startup or by button; checkpoints deleted when done.
**Independent test**: `tests/test_processing_graph.py` passes: identical fields and audit rows versus today, resume from every node, checkpoint deleted, one run at a time, unreadable-checkpoint restart, orphan sweep, recruiter decision during a stop left alone.

- [X] T024 [US3] Write the equivalence fixture first: in `tests/test_processing_graph.py`, add a helper that seeds jobs and applications (reuse `seed.py` data builders or the existing test factories) and records, with AI stubbed, today's per-application fields (score, breakdown, auto_status, status, decision_source, rejection_state, shortlist_state, findings, pipeline states, ai_review) and audit actions from the current `pipeline._process`; save to `tests/data/processing_baseline.json` (generated once, committed). The baseline is taken with AI stubbed, before `pipeline.py` changes, so it isolates the orchestration change (SC-002)
- [X] T025 [P] [US3] Create `app/orchestration/checkpoints.py`: `saver()` returns a cached `SqliteSaver` (own sqlite3 connection, `check_same_thread=False`, `timeout=30`) or `PostgresSaver` by `DATABASE_URL`, or the `InMemorySaver` tests install via `use_memory()`; `setup()`; `delete(app_id)` = `delete_thread("application-<id>")`, never raises; `thread_ids()` for the orphan sweep
- [X] T026 [P] [US3] Create `app/orchestration/__init__.py`: active-run registry (`start(app_id) -> bool`, `finish(app_id)`, `is_active(app_id)`) guarded by a `threading.Lock`; lazy accessors so importing `app` does not import LangGraph
- [X] T027 [US3] Create `app/orchestration/processing.py` per [contracts/processing_graph.md](./contracts/processing_graph.md): state `{app_id, masked, score, breakdown, explanation, knocked_out}`; nodes `read`, `scoring`, `screening`, `decisions`, `review`, `finish` moved verbatim from `pipeline._process` (each opens a `SessionLocal`, reloads the application, does the stage's progress marks/savepoints/audit rows, commits; `read` failure routes to `finish`); `finish` sets `processing_state="done"` (data-model.md `Application.processing_state`) and deletes the checkpoint; compile with `checkpoints.saver()`
- [X] T028 [US3] Rewrite `app/pipeline.py`: `process_application(app_id)` keeps its signature and wrappers, refuses if a run is active, deletes any old checkpoint, sets `processing_state="running"` and the trace ids, invokes the graph from the start with `thread_id="application-<id>"`; `resume_application(app_id, actor) -> bool` continues with `None` input, audits `processing_resumed` (`auto` or `recruiter` plus the next node), on an unreadable checkpoint deletes it, audits `processing_restarted` and starts fresh; `resume_unfinished()` deletes orphan checkpoints then resumes `running` rows oldest first, one at a time; the resume path never calls `progress.init()` (finished stages keep their state; only the nodes it re-runs re-mark theirs); `_record_crash` unchanged (FR-017 to FR-022, FR-024, FR-026 to FR-028)
- [X] T029 [US3] In `app/main.py`, inside a FastAPI startup (lifespan) hook, never at module import, so a plain `TestClient(app)` does not trigger it: call `checkpoints.setup()`, log once if `GROQ_API_KEY`/`ATS_GROQ_MODEL`/`INTERVIEW_LLM_PROVIDER` are set, and, unless `ATS_RESUME_ON_STARTUP=0`, start a daemon thread running `pipeline.resume_unfinished()` (errors logged, never raised); `tests/conftest.py` sets `ATS_RESUME_ON_STARTUP=0`; in `delete_candidate`, delete each application's checkpoint
- [X] T030 [US3] Add `POST /recruiter/applications/{id}/resume-processing` in `app/main.py` per [contracts/routes.md](./contracts/routes.md) (404, `not_needed`, `already_running`, `started` redirects; background task; audit); pass `processing_unfinished` (state `running` and not active) to the candidate page context
- [X] T031 [US3] Update `app/templates/application.html`: when `processing_unfinished`, a note "Processing stopped before it finished" and a **Resume processing** form button near the pipeline strip; flash text for the three `resume=` values; if `app/static/style.css` changes, bump `?v=` in `app/templates/_head.html`
- [X] T032 [US3] Complete `tests/test_processing_graph.py` (with `InMemorySaver` and `fake_claude`): equivalence against `tests/data/processing_baseline.json` (0 differences, SC-002); for each node, simulate a crash after it, resume, and assert the same final fields and exactly one copy of each audit row (SC-008, FR-026); recruiter decision made during the stop is kept (FR-027); checkpoint gone after finish, re-score and candidate delete (FR-021); second resume refused (FR-020); unreadable checkpoint restarts with `processing_restarted` (FR-022); orphan sweep (FR-028); resume route responses; trace ids updated on resume (FR-024)
- [X] T033 [US3] Run the existing pipeline-related tests (`tests/test_shortlisting.py`, `tests/test_screening_flow.py`, email intake, bulk upload, app routes) and `pytest` overall; all pass

**Checkpoint**: US1-US3 complete.

---

## Phase 6: User Story 4 - Evaluation bench on Claude (P3)

**Goal**: Eval sets that used Groq run on Claude; results compared with the baseline in reports and Phoenix.
**Independent test**: `python -m evals cases check` and `--estimate-only` work offline; eval unit tests pass.

- [X] T034 [P] [US4] Update `evals/runner.py` model lookup (line with `ATS_GROQ_MODEL`) to `claude_client.model_for(step)` and Claude prices for estimates
- [X] T035 [P] [US4] Update `evals/sets/review.py` and `evals/sets/screening.py` to call the Claude-backed steps and label the provider `anthropic`; keep Phoenix dataset/experiment creation and case trace links (FR-025)
- [X] T036 [US4] Run `python -m evals cases check` and `python -m evals run review --estimate-only`, and `pytest tests/test_evals_*`; record the estimate for the owner

---

## Phase 7: Polish & cross-cutting

- [X] T037 [P] Update `.env.example`: add `ATS_CLAUDE_FAST_MODEL`, `ATS_CLAUDE_STRONG_MODEL`, `ATS_MODEL_<STEP>`; mark `ANTHROPIC_API_KEY` required for all AI; remove `GROQ_API_KEY`, `ATS_GROQ_MODEL`, `INTERVIEW_LLM_PROVIDER` (data-model.md Settings)
- [X] T038 Run `git grep -n -i -E "groq|crewai|litellm" -- app tests evals requirements.txt .env.example` and remove every remaining reference (SC-007)
- [X] T039 Measure processing time per application with AI stubbed before (baseline commit) and after on the demo data; record in the spec folder; must be within 20% (SC-006)
- [X] T040 Live checks from [quickstart.md](./quickstart.md) sections 4, 4b and 5 (app, Phoenix, interview), with the owner's key; note anything not verified
  - 2026-12-23, partly done: four live Claude calls through `claude_client` passed (Haiku 5.5 text and structured; Sonnet 5.6 structured with the refusal-fallback beta, sync and async). In the running app (throwaway seeded DB): the candidate page shows "Processing stopped before it finished" with **Resume processing**; clicking it restarted the run (no checkpoint), the live pipeline strip showed progress, audit shows `processing_restarted` then `processing_resumed` (recruiter) then one `scored`; no server errors. **Not yet verified live**: Phoenix (quickstart 4b, needs the Phoenix container), a full candidate-side interview (5), a careers-site application and autofill with the real key, and a kill-and-restart auto-resume (covered offline by tests).
  - 2026-12-23, completed (throwaway seeded DB, real Anthropic key, Phoenix running, tracing on):
    - Careers application: processed on Claude (AI notes 10.9 s, review 3.0 s, both ok), auto-shortlisted at 95, `processing_state=done`, one `scored`.
    - Autofill: 8 fields filled correctly from a pasted posting; shortlist threshold left at 70.
    - AI interview (2 questions, personalised): question 1 by Sonnet framed on the masked resume, follow-up by Haiku, both answers graded by Sonnet, overall report with the Python-computed tally (0/2/0) and average 58; the candidate saw no scores.
    - Phoenix (project `ats`): all 8 Claude calls present with provider `anthropic`, model and token counts, outcome ok; sessions `application-50` and `interview-1`; the processing graph is one trace of 12 spans (stages, checks, Claude call); the application's stored trace id matches.
    - Kill and restart: the server process was ended 2 s into processing application 52 (stopped mid-screening, checkpoint saved). On restart it audited `processing_resumed` "auto at=screening", did not re-run read/scoring, shortlisted once, one `scored`, checkpoint deleted, trace id updated to the resumed run, which is in Phoenix session `application-52`.
    - Limitation seen: spans of the run that was killed hard never reached Phoenix (batch export loses unsent spans on a hard kill, existing specs/006 behaviour). A graceful shutdown was not tested.
- [X] T041 Owner-approved, cost-bearing: run quickstart section 6 (review, screening and interview_grader sets on Claude within `EVAL_SPEND_LIMIT_USD`), compare with the current baseline (SC-005), and accept the new baseline only on the owner's yes
  - 2026-12-23, runs done (comparison; acceptance waits for the owner's yes). No baseline had ever been accepted, so the comparison is with the last Groq-era reports of 2026-12-22:
    - screening `20261223-101655`: PASSED, 215 cases (Groq run: 9 cases, no AI). 0 wrongful automatic rejections, every planted problem found, no clean resume flagged, AI notes on 0% of clean resumes (Groq: not measured).
    - review `20261223-104044`: PASSED, 0% unsupported claims (first run 34%, all checker false alarms fixed in T046 and T050). No Groq-era review report exists.
    - interview_grader `20261223-103811`: PASSED, 80 cases, 500 calls, 0 failed (Groq: 24 cases, 4 not run). Verdict agreement 0.775 (Groq 0.800), kappa 0.609 (0.658), stability 0.938 (0.950), padded-wrong pass rate 0 (0), tier monotonicity violations 0.000 (Groq 0.667, FAIL). Pattern to watch: Sonnet grades many intended "partially correct" answers as "incorrect" (stricter on partial answers).
    - Judges self-check: all three at control accuracy 1.0 after T045.
    - Owner accepted all three runs as the baselines on 2026-12-23 (`evals/baselines/screening.json`, `review.json`, `interview_grader.json`).

---

## Dependencies & order

- Phase 1 -> Phase 2 -> stories. T003/T004 block every story; T006 blocks US3.
- US1 and US2 are independent of each other (different files) once Phase 2 is done; US3 depends on US1 only through `claude_client` stubs in tests; US4 depends on US1 (review/screening on Claude).
- Within US3: T024 (baseline) must run before T027/T028 change `pipeline.py`.
- Polish after all stories.

## Parallel opportunities

- Phase 2: T005 alongside T006.
- US1: T007, T008, T009, T010, T011 together (separate files), then T012.
- US2: T015-T018 together after T014; T021 alongside T020.
- US3: T025 and T026 together after T024.
- US4: T034 and T035 together.

## Implementation strategy

- **MVP**: Phase 1 + 2 + US1 (Claude for every single-call step). Shippable alone.
- Then US2 (interview), US3 (resumable processing, the riskiest, guarded by the baseline equivalence test), US4 (evals, costs money for real runs), Polish.
- Stop after each story phase to report progress (build-feature Phase 7).

## Phase 8: Convergence

- [X] T042 Create the checkpoint tables the first time `checkpoints.saver()` builds a saver (in every process, not only the web app's startup hook), so `python -m app.email_intake poll`, `seed.py` and evals work on Postgres, in `app/orchestration/checkpoints.py`, with a test per FR-017, plan: research R4 (partial)
- [X] T043 Update `contracts/claude_client.md` to match the code: callers open the `ai_span` and pass it as `span=`; `record_content=False` keeps autofill text off traces (specs/008) per plan: contracts/claude_client.md (contradicts)
- [X] T044 Narrow the leftover search in `quickstart.md` section 2 and list the allowed matches (resume skill vocabulary in `app/parser.py` and `app/screening/tool_years.py`, the removed-settings warning, historical `evals/reports` and `evals/datasets`) per SC-007 (partial)

## Phase 9: Fixes found during the eval rerun (owner asked to fix them in this spec, 2026-12-23)

- [X] T045 Remove `temperature=0` from the AI judge call in `evals/judges.py`: the installed Anthropic SDK (2.x) rejects it, so every judge answer had silently been `None` (pre-existing bug, restores specs/005 behaviour)
- [X] T046 Make the review checker in `evals/sets/review.py` ignore the job's requirements when looking for claims about years and degrees ("falls short of the bachelor's requirement", "the position calls for a master's", "against a 3-year minimum"); Claude words gaps this way where Groq said "lacks"/"missing". Real overclaims next to requirement words are still flagged; tests in `tests/test_evals_review_sets.py`
- [X] T047 Make `parser.estimate_years` read month-year ranges ("Jan 2018 - Dec 2021", "05/2020 - 04/2023") with the timeline check's date tokens; such dates were missed and experience under-counted in real scoring (bug fix restoring specified behaviour: experience from dated roles). Year-only ranges keep year arithmetic. Tests in `tests/test_scoring.py`
- [X] T048 Re-record `tests/data/processing_baseline.json` after T047. The graph's equivalence with the old sequential pipeline was proven before T047 (0 differences, T032); the re-recorded baseline differs from the old one in 4 demo applications that use month-year dates, one outcome changed ("Genuine Contractor" 65 -> 81, now shortlisted automatically by the unchanged rules)
- [X] T049 Point the interview eval sets (`evals/sets/interview_grader.py`, `interview_questions.py`, `interview_report.py`) at `app/interview/graph.run` and `claude_client.model_for`; they still called the removed agent `run()` functions and `_shared.model_for`, so `interview_grader` crashed before any call. The test that faked the old agent module now stubs `graph.run`. Missed by the T038 search, which looked only for Groq/CrewAI names
- [X] T050 Fix two more review-checker misreadings found in the rerun: decimal years ("2.8 years" read as "8 years") and gap sentences without the old gap words ("none of the required skills", "lists only", "ask whether"); tests in `tests/test_evals_review_sets.py`
