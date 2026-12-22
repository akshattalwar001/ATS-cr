# Tasks: Phoenix UI Integration

**Input**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md)

## Phase 1: Setup

- [X] T001 Add `arize-phoenix-client>=5,<6` to `requirements.txt`; document `ATS_PHOENIX_URL` and `PHOENIX_API_KEY` in `.env.example`

## Phase 2: Foundational

- [X] T002 Create `app/phoenix_ui.py`: `enabled()` (needs `ATS_PHOENIX_URL` and an importable `phoenix.client`), lazy client with optional `PHOENIX_API_KEY`, `set_client()` for tests, every public function wrapped so failures return a short status and never raise (FR-010)
- [X] T003 In `app/tracing.py` add `current_ids()` returning the current trace id (32 hex) and span id (16 hex) or empty strings, and keep each `EvalCase`'s trace id, span id, start and end times

## Phase 3: US1 Datasets and experiments (P1)

- [X] T004 [US1] In `evals/runner.py` record per case: trace id, span id, start/end time, result and reason (first failing or error reason) when `end_cases` runs, as `ctx.case_records[set][case_id]`
- [X] T005 [US1] Add `record_run(rep, planned, case_records)` to `app/phoenix_ui.py`: per set, get-or-create dataset `ats-eval-<set>-v<version>` (data-model.md Phoenix objects) from the active cases with a short readable input summary, create the experiment named by run id with run config metadata, `log_run` per case with trace id and error, `log_evaluation` result plus per-case metrics; return per-set experiment URLs or a status (FR-001–FR-005)
- [X] T006 [US1] In `evals/__main__.py` call `phoenix_ui.record_run` after the report is built, store results under `rep["phoenix"]`, print links; in `evals/report.py` add a Phoenix section with the links or the reason it was not updated (FR-006)

## Phase 4: US2 Annotations (P1)

- [X] T007 [US2] In `record_run`, when trace ids exist, log an "eval result" CODE span annotation per case root span and scored annotations for per-case metrics (FR-007)

## Phase 5: US3 Sessions, US4 Projects (P2, P3)

- [X] T008 [US3] In `app/tracing.py` add `session.id` (`application-<id>`, `interview-<id>`) to `application_span` and `interview_span` (FR-008)
- [X] T009 [US4] In `evals/__main__.py` default `ATS_TRACING_SERVICE` to `ats-evals` before `tracing.setup()` (FR-009)

## Phase 6: US5 Recruiter feedback (P2)

- [X] T010 [US5] Add `Application.trace_id` and `Application.trace_span_id` (data-model.md) to `app/models.py` with `_ensure_schema` lines in `app/main.py`; in `app/pipeline.py` store `tracing.current_ids()` on the application inside the root span (FR-013)
- [X] T011 [US5] Add `annotate_decision(app, kind, label, new_status)` to `app/phoenix_ui.py` posting a HUMAN "recruiter decision" annotation on a daemon thread, no names, contacts or notes (FR-014, FR-015)
- [X] T012 [US5] Call it from `app/main.py` shortlist confirm/overturn, screening confirm/overturn and the decide route when it confirms or overturns an automatic decision

## Phase 7: Tests and polish

- [X] T013 Write `tests/test_phoenix_ui.py` with a stub client: off when unconfigured; dataset/experiment/run/evaluation/annotation calls and arguments; per-version dataset reuse; failures return a status and never raise; recruiter annotation content has no personal data; session ids on spans; the runner keeps case records (FR-012)
- [X] T014 Run `pytest`; run quickstart steps 3–5 against the local Phoenix and show it in the browser pane; record the outcome — Result 2026-12-22: 333 tests pass; live Phoenix 23.2 showed dataset ats-eval-screening-v1 with the run as an experiment (rows, result chart); a recruiter overturn annotation was read back from Phoenix (HUMAN, overturned, kind shortlist, new status hold).
- [X] T015 Update `CLAUDE.md` (settings, module, what appears in which Phoenix screen); mark spec Status `Implemented` after converge
