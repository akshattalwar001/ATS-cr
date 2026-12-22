# Tasks: Job Form Autofill from Pasted Text

**Input**: `specs/008-job-form-autofill/` (plan.md, spec.md, research.md, data-model.md, contracts/autofill-route.md)

**Tests**: included. The constitution requires offline tests for new behaviour.

## Phase 1: Setup

- [X] T001 Register the AI step: add `"job_autofill"` to `STEPS` in app/ai_calls.py and `"job_autofill": "Job autofill"` to `STEP_LABELS` in app/quality.py

## Phase 2: Foundational

- [X] T002 Refactor app/templates/job_form.html to read every field from a values dict `v` (display strings; skill lists joined with ", ") instead of `job.*`, and add a helper `_job_form_values(job=None, form=None)` in app/main.py used by `job_new` and `job_edit` (data-model.md "Form values `v`"). No visible change.

## Phase 3: User Story 1 - Fill a new job from a pasted posting (P1) MVP

**Goal**: paste text on New job, click Fill the form, see empty fields filled, save as usual.
**Independent test**: with `job_autofill.extract_job_fields` stubbed, POST to the autofill route and check the merged form and that no Job exists.

- [X] T003 [P] [US1] Create app/job_autofill.py: `available()`, `clean_fields(raw)` (research.md R4; data-model.md AutofillResult.fields), `merge(form, ai)` (data-model.md merge rule, FR-015), `AutofillResult` dataclass (data-model.md AutofillResult.outcome, .fields, .truncated)
- [X] T004 [US1] In app/job_autofill.py add `extract_job_fields(text)`: Groq JSON-mode call inside `tracing.ai_span("job_autofill", "groq", MODEL)` with usage only and no content (research.md R2, R3, R6, R7), 20,000-char cut (R5), `ai_calls.record("job_autofill", ...)`; never raises
- [X] T005 [US1] Add `POST /recruiter/jobs/autofill` in app/main.py per contracts/autofill-route.md: recruiter only, 400 on non-zero job_id, 30-word minimum without AI call, merge, re-render job_form.html with `v`, `source_text`, `autofill`; audit `job_autofill` with outcome and filled field names, never the text (FR-010, FR-011)
- [X] T006 [US1] Add the autofill card to app/templates/job_form.html, shown only when `job` is None: textarea `source_text`, button `formaction="/recruiter/jobs/autofill" formnovalidate` "Fill the form", status note per state, and a marker on each AI-filled field (FR-001, FR-006, FR-014)
- [X] T007 [P] [US1] Tests in tests/test_job_autofill.py: clean_fields (dedup, education whitelist, year ranges, junk types), merge keeps typed values, route fills empty fields with stub, no Job created, audit row without pasted text, not shown on Edit page, 400 with job_id, too-short makes no AI call

## Phase 4: User Story 2 - Clear failure when the AI cannot help (P2)

**Goal**: no key or a failing call shows a message, and the pasted text and typed values stay.
**Independent test**: stub returns `failed`; no key set; check messages and preserved values.

- [X] T008 [US2] Handle `unavailable` (no key: card says not set up, button disabled) and `failed`/`rate_limited`/`unreadable` outcomes in app/main.py and app/templates/job_form.html (FR-008, FR-016)
- [X] T009 [P] [US2] Tests in tests/test_job_autofill.py: failure keeps typed values and source text; no-key page state; `extract_job_fields` with httpx stubbed to 500 / bad JSON returns failed / unreadable and records an AICall

## Phase 5: Polish

- [X] T010 [P] (not needed: existing classes used, style.css unchanged) Style the autofill card in app/static/style.css if needed and bump `?v=` in app/templates/_head.html
- [X] T011 Run `pytest`; check the page in the browser (quickstart.md)
- [X] T012 Docs: CLAUDE.md (workflow step 1, route, audit action, AI step), spec Status → Implemented

## Dependencies

T001 → T004. T002 → T005, T006. T003 → T004 → T005 → T006 → T007. US2 (T008–T009) after US1. Polish last.

## Parallel examples

T003 and T002 touch different files. T007 and T009 can be written alongside their implementation tasks.

## Implementation strategy

MVP is US1 (T001–T007). US2 hardens failure paths. Small feature, so all of it in one pass.
