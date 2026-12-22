---

description: "Task list for ATS Version 1 Product Scope"
---

# Tasks: ATS Version 1 Product Scope

**Input**: Design documents from `/specs/003-ats-v1-product-scope/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/recruiter-pages.md, contracts/interview-proctoring.md, quickstart.md

**Tests**: Included. The project constitution requires every change to have offline tests (`pytest`, LLMs, Graph and mail stubbed). Write each story's tests first and see them fail.

**Organization**: Grouped by user story. Story order follows spec priority, adjusted for dependencies: US2 (tab shell) first, because US3 and US1 plug into it.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1 formatted resume, US2 profile tabs, US3 check tabs and scorecard, US4 proctoring, US5 verification questions, US6 leadership scope decisions, US7 pipeline view
- Field citations such as `data-model.md Application.pipeline` point to the canonical field definition. Do not copy its constraints.

## Path Conventions

Single project: `app/` package, `app/templates/`, `app/static/`, `tests/` at the repository root.

---

## Phase 1: Setup

**Purpose**: Housekeeping before any feature work

- [X] T001 Run `pytest` on the unchanged tree and note the baseline result in the PR description (no file change)
- [X] T002 [P] Add `proctoring/` to `.gitignore` and add `PROCTORING_RETENTION_DAYS` (default 30) and `PROCTORING_SNAPSHOT_CAP` (default 10) with comments to `.env.example`
- [X] T003 [P] Create the empty directories `app/templates/application/` and `app/static/vendor/face-detector/` (add a `.gitkeep` in each)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Schema, vocabulary and progress helper that every story uses

**CRITICAL**: No user story work starts until this phase is complete

- [X] T004 Add the new Application columns to `app/models.py`: `Application.screening_checks`, `Application.pipeline`, `Application.processing_run_id` as defined in data-model.md
- [X] T005 Add the `ProcessingRun` model to `app/models.py` with the fields in data-model.md `ProcessingRun.kind`, `ProcessingRun.status`, `ProcessingRun.retrieve`, `ProcessingRun.items`, `ProcessingRun.tally`, `ProcessingRun.started_by`, `ProcessingRun.started_at`, `ProcessingRun.updated_at`, `ProcessingRun.finished_at` (depends on T004, same file). `ProcessingRun.status` stores only `running`, `done` or `failed`; `stalled` is computed when read (see T042)
- [X] T006 Add the interview and job columns and the `ProctorEvent` model to `app/models.py`: `InterviewSession.proctoring_level`, `InterviewSession.verification_planned`, `InterviewSession.verification_note`, `InterviewSession.proctoring_consent_text`, `InterviewSession.proctoring_consented_at`, `InterviewSession.proctoring_waived_by`, `InterviewSession.proctoring_waiver_reason`, `InterviewSession.integrity_rating`, `InterviewSession.integrity_score`, `InterviewTurn.kind`, `InterviewTurn.claim`, `InterviewTurn.verification`, `Job.proctoring_level`, `Job.verification_questions`, and every field of `ProctorEvent` (data-model.md `ProctorEvent.kind`, `ProctorEvent.technical`, `ProctorEvent.weight`, `ProctorEvent.detail`, `ProctorEvent.snapshot_path`, `ProctorEvent.at`, `ProctorEvent.turn_number`, `ProctorEvent.duration_ms`, `ProctorEvent.session_id`). `ProctorEvent.session_id` cascades with the session like turns do (depends on T005)
- [X] T007 Add one best-effort `ALTER TABLE ... ADD COLUMN` line to `_ensure_schema` in `app/main.py` for every new column added in T004 to T006 (no migrations framework). Existing rows must read as the defaults in data-model.md (depends on T006)
- [X] T008 [P] Add the `CHECKS` vocabulary to `app/screening/base.py`: for each check key (`timeline`, `skill_history`, `document`, `duplicates`, `plausibility`) its label, plain-language explanation, the finding kinds it covers (`duplicates` covers `duplicate` and `shared_contact`; `document` covers `hidden_text`) and whether it is factual. See data-model.md `Application.screening_checks`
- [X] T009 [P] Create `app/progress.py` with the stage vocabulary (`read`, `scoring`, `timeline`, `skill_history`, `document`, `duplicates`, `plausibility`, `decisions`, `done`), states (`pending`, `running`, `done`, `flagged`, `failed`) and `mark(db, app, stage, state, count=None, reason="")` that updates `Application.pipeline` on the given session, never commits, and swallows its own errors (constitution Principle IV). Also `init(app)` that sets every stage to `pending`
- [X] T010 Create `tests/test_progress_helper.py` (after T009): `mark` records state and reason, `init` sets all stages pending, an exception inside `mark` does not propagate
- [X] T011 Run `pytest` and confirm the new columns and models load on a fresh database and on a database created from the old schema (create an old-schema SQLite file in a test, call `_ensure_schema`, assert no error) in `tests/test_schema_upgrade.py`

**Checkpoint**: Schema, `CHECKS` and `progress.mark` exist. User stories can start.

---

## Phase 3: User Story 2 - A Candidate Profile with Clear Tabs (Priority: P1) 🎯 MVP

**Goal**: The candidate page becomes a tab shell with a persistent header. Existing content moves into tabs without changing behaviour.

**Independent Test**: Open any seeded candidate. The header and all tabs appear, each tab opens by URL, and the decision and automated-decision actions still work from Overview.

### Tests for User Story 2

- [X] T012 [US2] Create `tests/test_profile_tabs.py`: default tab is Overview; every tab value returns 200; an unknown `tab` falls back to Overview; header (name, job, score, decision) is present on every tab; a candidate with no interview shows the no-interview message on the Interview tab; POST to `decide`, `shortlist/confirm`, `screening/confirm` and `findings/{id}/check` redirects back with the same `tab`

### Implementation for User Story 2

- [X] T013 [US2] Rewrite `app/templates/application.html` as the shell: persistent header, automated-decision banners (moved unchanged from the current file), tab bar of plain links using `?tab=`, and an include of the active tab partial
- [X] T014 [P] [US2] Create `app/templates/application/_overview.html` with the score breakdown card, decision form and notes moved unchanged from the current aside
- [X] T015 [P] [US2] Create `app/templates/application/_resume.html` holding, for now, the embedded original file and extracted text cards moved unchanged (US1 replaces the body later)
- [X] T016 [P] [US2] Create `app/templates/application/_interview.html` holding the AI interview card moved unchanged, including invitation messages
- [X] T017 [US2] Update `application_detail` in `app/main.py`: read `tab` with a whitelist and fallback, pass `tab` and open-finding counts per check to the template, keep the existing `findings_viewed` audit call
- [X] T018 [US2] Make the existing POST routes in `app/main.py` (`decide`, `shortlist/confirm`, `shortlist/overturn`, `screening/confirm`, `screening/resend-notice`, `screening/overturn`, `findings/{id}/check`) preserve the `tab` form or query value in their redirect, falling back to Overview
- [X] T019 [P] [US2] Add tab bar and tab-count styles to `app/static/style.css` and bump the `?v=` number in `app/templates/_head.html`

**Checkpoint**: Profile is tabbed, behaves as before, and passes `tests/test_profile_tabs.py`.

---

## Phase 4: User Story 3 - Check Tabs and Screening on the Scorecard (Priority: P1)

**Goal**: Every screening check records whether it ran, passed, flagged or failed. The Overview scorecard and five check tabs show it with evidence.

**Independent Test**: Open a candidate flagged by each check type, a clean candidate, a candidate whose document check failed, and an application screened before this release. Statuses and evidence match the spec scenarios 1 to 12.

### Tests for User Story 3

- [X] T020 [P] [US3] Create `tests/test_screening_checks.py`: after `run_screening`, `Application.screening_checks` has an entry per check; a clean resume is `passed` for all; a hidden-text file is `flagged` for `document`; a plain-text resume gives `document` `not_run` with a reason; a raised error in one check gives `failed` and never `passed`; a plausibility outage gives `failed` for `plausibility` while the factual checks complete; rejection behaviour is unchanged (reuse `tests/screening_fixtures.py`)
- [X] T021 [P] [US3] Extend `tests/test_profile_tabs.py` with scorecard cases: one line per check with status and count, each line links to its tab, "Pending" while `screened_at` is empty, "Not recorded" for an application with findings but no `screening_checks`, overall outcome text for clear, items to verify and rejected, tab labels show open counts, marking a finding checked lowers the count and writes an audit row

### Implementation for User Story 3

- [X] T022 [US3] In `app/screening/__init__.py` record `Application.screening_checks` inside `run_screening`: wrap each check so an exception sets `failed` with a short reason, a skipped check sets `not_run` with a reason, otherwise `passed` or `flagged` with the finding count and `ran_at`. Do not change when or whether the rejection rule fires
- [X] T023 [US3] Add `checks_summary(app)` to `app/screening/__init__.py` that merges stored `Application.screening_checks` with live finding counts (open = findings still in state `open`), returns `not_recorded` for older applications, and returns the overall outcome (`clear`, `items_to_verify`, `rejected`, or pending)
- [X] T024 [US3] Pass `checks_summary` and `CHECKS` to the template in `application_detail` (`app/main.py`) and add the five check tab keys to the tab whitelist
- [X] T025 [US3] Add the scorecard to `app/templates/application/_overview.html`: score breakdown beside one screening line per check (label, status chip, count, link to `?tab=<check>`) and the overall outcome, per contracts/recruiter-pages.md
- [X] T026 [US3] Create `app/templates/application/_check.html` used by all five check tabs: status chip and last run time, the plain-language explanation from `CHECKS`, the reason when `not_run` or `failed` (never a "passed" message), "This check ran and found nothing." when `passed`, and each finding with its evidence block (timeline roles and dates, skill claim against limit, hidden words and method, duplicate link and matching passage or shared contact, plausibility quote labelled as a prompt for a person; the tab, scorecard line and spec all call this check "AI notes") and the existing Mark checked form. Move the evidence markup out of the old "Items to verify" card
- [X] T027 [US3] Link an automated-rejection banner in `app/templates/application.html` to the check tabs that produced it (read the check keys from the finding kinds)
- [X] T028 [US3] Add scorecard and check-tab styles to `app/static/style.css` and bump the `?v=` number in `app/templates/_head.html` (after T019, same files)

**Checkpoint**: US2 and US3 deliver the profile the recruiter asked for. This is the recommended first release.

---

## Phase 5: User Story 1 - Formatted Resume (Priority: P1)

**Goal**: The Resume tab shows the resume in standard sections without changing any content.

**Independent Test**: Open PDF, DOCX and TXT candidates and a near-empty resume. Sections appear in order, nothing is lost, the original stays one click away.

### Tests for User Story 1

- [X] T029 [P] [US1] Create fixture resumes (typical, no headings, multi-column style, bulleted, near-empty, oddly ordered sections) as strings in `tests/resume_fixtures.py`
- [X] T030 [US1] Create `tests/test_resume_format.py`: for every fixture the multiset of whitespace-normalised non-blank source lines equals that of the output (the lossless invariant); experience and education come most recent first; unplaceable lines land in `other` and `complete` is false; near-empty text gives `complete` false with the note; a resume with no headings is not dropped

### Implementation for User Story 1

- [X] T031 [US1] Create `app/resume_format.py` with `format_resume(text) -> FormattedResume` per data-model.md "Formatted resume": heading alias table, section splitting, entry grouping that starts a new entry at each line containing a date range (reuse the date parsing in `app/screening/timeline.py`; every source line is kept whole and unmodified, and dates are shown as a label read from the line, never cut out of it), bullets kept, everything unplaced to `other`, no AI and no rewording (research R3)
- [X] T032 [US1] Replace the body of `app/templates/application/_resume.html` with the formatted view (sections, entries, bullets, completeness note) and a switch to `?tab=resume&view=original` showing the plain extracted text and the embedded original file
- [X] T033 [US1] In `application_detail` (`app/main.py`) call `format_resume(a.resume_text)` for the resume tab only, handle any formatter exception by falling back to the original view with a note, and record `resume_viewed` via `audit` once per tab view (when `view=original` embeds the file, the file route in `app/main.py` must not write a second `resume_viewed` row for the same page load, for example by checking a `from_tab=1` query flag)
- [X] T034 [US1] Add formatted-resume styles to `app/static/style.css` and bump the `?v=` number in `app/templates/_head.html` (after T028)
- [X] T035 [US1] Add a timing assertion to `tests/test_resume_format.py` that formatting the largest fixture takes well under 100 ms

- [ ] T084 [US1] Build a 50-resume evaluation set of synthetic resumes (no real person's data) in `tests/resume_eval/`, covering PDF text, DOCX, TXT, two-column, no-headings and unusual section order, each with a hand-labelled expected section list, and add `tests/test_resume_eval.py` that reports (a) the share of readable resumes whose every line survives formatting (target 95%) and (b) the share with all sections identified (target 90%), per SC-002, failing below target

**Checkpoint**: Resume tab complete and lossless.

---

## Phase 6: User Story 7 - Live Pipeline View (Priority: P1)

**Goal**: Fetching resumes shows real per-stage progress in a pipeline page, and the profile shows progress for unfinished applications.

**Independent Test**: Run a fetch against a stubbed mailbox with a duplicate, an unmatched email, a flagged resume and a forced AI failure. The run page shows stages advance, failures isolated, and a final tally that accounts for every message.

### Tests for User Story 7

- [ ] T036 [P] [US7] Create `tests/test_pipeline_progress.py` for `process_application`: stage states are recorded in order and committed between stages; a check that raises marks only that stage `failed` and later stages still complete; scoring and shortlisting results are unchanged from today; a failure in the second check leaves the first check's progress committed and still audits `screening_error`
- [X] T037 [P] [US7] Create `tests/test_runs.py` with a stubbed `poll_mailbox`: `POST /recruiter/fetch-email` redirects to `/recruiter/runs/{id}`; a second fetch while one is running redirects to it; the status JSON matches contracts/recruiter-pages.md (stages, progress, tally, items, no findings detail); the tally accounts for every message; a run with no update for 10 minutes reads as `stalled` in the status response while the stored `ProcessingRun.status` stays `running`; unknown run gives 404; run start and finish are audited

### Implementation for User Story 7

- [X] T038 [US7] In `app/pipeline.py` call `progress.init` and `progress.mark` at each stage boundary (`read`, `scoring`, `decisions`, `done`) and commit after each stage so other requests see progress; keep the existing failure behaviour (unreadable resume goes to review, screening and shortlisting errors are audited and never block)
- [X] T039 [US7] Split `run_screening` in `app/screening/__init__.py` into two functions: `collect_findings(db, app, text, masked, on_check=None)`, which runs the five checks one after another and calls `on_check(name, state, count)` as each finishes (it writes nothing except `Application.screening_checks` and `Application.person_key`, `doc_meta`, `shingles`), and `store_and_decide(db, app, findings, ...)`, which stores findings, mirrors duplicates, applies the rejection rule and audits `screening_run`. In `app/pipeline.py` call `collect_findings` **outside** any savepoint with a callback that calls `progress.mark` and then `db.commit()`, then call `store_and_decide` inside `with db.begin_nested()` as today. A failure in `collect_findings` sets `screening_status = "error"` and audits `screening_error` as before. Keep `run_screening` as a wrapper that calls both so existing callers and tests keep working (depends on T022, T038)
- [X] T040 [US7] Add an optional `on_result` callback to `poll_mailbox` and set `Application.pipeline` initial state and `Application.processing_run_id` in `ingest_message` in `app/email_intake.py` (see data-model.md `Application.processing_run_id`)
- [X] T041 [US7] In `app/main.py` change `fetch_email` to create a `ProcessingRun` (`ProcessingRun.status` running), schedule `poll_mailbox(on_result=...)` as a background task that appends to `ProcessingRun.items` and `ProcessingRun.tally` as messages are handled, finishes with `done` or `failed`, and redirect 303 to the run page. Reuse a running run if one exists. Audit `run_started`, `run_finished` and keep `email_fetch_failed`
- [X] T042 [US7] Add `GET /recruiter/runs/{id}` and `GET /recruiter/runs/{id}/status` in `app/main.py` per contracts/recruiter-pages.md, including stalled detection: when `ProcessingRun.status` is `running` and `ProcessingRun.updated_at` is more than 10 minutes old, return `stalled` in the response (computed on read, never stored)
- [X] T043 [US7] Add `GET /recruiter/applications/{id}/pipeline` in `app/main.py` returning the application's stages and `finished`
- [X] T044 [P] [US7] Create `app/templates/application/_pipeline.html`, the stage strip partial shared by the run page and the profile
- [X] T045 [US7] Create `app/templates/run.html`: retrieve stage, overall progress bar, per-resume rows with the stage strip, tally and candidate list when finished (score, screening outcome, decision, link to profile), failed stages with short reasons. When a run has more than 20 resumes, show per-stage counts and collapse each resume row, expandable on click, and keep expanded rows open across refreshes
- [X] T046 [P] [US7] Create `app/static/pipeline.js` (vanilla JS): poll the status URL every 1 to 2 seconds, update stage states and the bar, stop when finished, stay correct after leaving and returning
- [X] T047 [US7] Show the pipeline strip under the header in `app/templates/application.html` while any stage is pending or running, polling `/recruiter/applications/{id}/pipeline`, and set the initial pipeline state for careers-form applications in the `apply` route in `app/main.py`
- [X] T048 [US7] Remove the full-screen overlay and its script from `app/templates/dashboard.html` so the Fetch button submits a normal form; keep the `fetched` message path working for old links
- [X] T049 [US7] Add pipeline and progress-bar styles to `app/static/style.css` and bump the `?v=` number in `app/templates/_head.html` (after T034)

**Checkpoint**: All four P1 stories complete. Recommended release 1.

---

## Phase 7: User Story 5 - Verification Questions in the AI Interview (Priority: P2)

**Goal**: Interviews include job-configured verification questions tied to masked resume claims, reported separately and never affecting the skill score.

**Independent Test**: Run a stubbed interview for a candidate with a detailed resume and one with a thin resume. Verification turns follow the skill turns, results appear in their own report section, and the average score is identical with and without them.

### Blocking prerequisite for User Story 5

- [X] T082 [US5] BLOCKING: Amend `.specify/memory/constitution.md` (MINOR, version 3.1.0). In Principle V add: "A verification assessment step MAY receive one identity-masked resume snippet from `candidate_context.build_context` together with the candidate's answer to the question written from it. It never receives the job posting, never sets or changes a score, verdict, tally or readiness band, and its output is shown to recruiters only." In Principle I extend the snippet allowance from "question writers" to "question writers and the verification assessment step". Get the project owner's approval before merging (Governance), and update `CLAUDE.md` in the same change. T052 to T054 must not start until this is approved. If the owner declines, redesign verification so the assessor receives no resume text, then revise T053 and T054

### Tests for User Story 5

- [ ] T050 [P] [US5] Create `tests/test_verification.py`: claims come only from `build_context(...)["evidence"]`; fewer qualifying claims give fewer questions and a `InterviewSession.verification_note`; verification turns come after all skill turns; average score, tally and readiness band ignore them; the Evaluation and Overall stubs never receive a verification turn; a failing assessor stores `verification` `unavailable` and the interview still completes; candidate pages never render `InterviewTurn.claim` or `InterviewTurn.verification`; job setting 0 produces none; no question text contains the candidate's name, email or phone; an interview created before this release (no verification fields set) shows no Verification section

### Implementation for User Story 5

- [ ] T051 [US5] Create `app/interview/verification.py` with Python claim selection (a snippet qualifies when it contains a named tool, a number or a project noun) and planning (`verification_planned` capped by qualifying claims, with a note when reduced)
- [ ] T052 [P] [US5] Create `app/interview/agents/verification_writer.py` following the existing single-agent crew conventions (no tools, no memory, typed output, lazy CrewAI import): one masked claim, role and difficulty in, one open question out, no job posting input
- [ ] T053 [P] [US5] Create `app/interview/agents/verification_assessor.py` the same way: claim, question and answer in, `{result, reason}` out with result one of the values in data-model.md `InterviewTurn.verification`
- [ ] T054 [US5] In `app/interview/engine.py` add `_run_verification_question` and `_run_verification_assessment` stubs-friendly wrappers, create verification turns (`InterviewTurn.kind`, `InterviewTurn.claim`) after the last skill turn, route evaluation by turn kind, store the assessment result, set `unavailable` and audit `verification_unavailable` on failure, and restrict average, tally, readiness and the overall-summary input to `skill` turns
- [ ] T055 [US5] Copy `Job.verification_questions` onto the interview at creation in `app/interview/routes.py` (`InterviewSession.verification_planned`), and call the planner from `engine.prepare`
- [ ] T056 [US5] Add the `verification_questions` field (0 to 5, invalid falls back to the default) to `app/templates/job_form.html` and to `POST /recruiter/jobs/save` in `app/main.py`
- [ ] T057 [US5] Add the Verification section to the interview report template `app/templates/interview/report.html` (claim, answer summary, result, note when fewer asked or unavailable), shown only when verification turns exist, and keep the candidate room template free of claims and results

- [ ] T083 [US5] Add a test in `tests/test_interview.py` that reopening `/interview/{token}` mid-interview (status `awaiting_answer`) returns the current question with earlier answers intact, and that the same holds after a simulated server restart (new session object). Fix any gap found. This verifies menu item M12

**Checkpoint**: Verification works end to end and cannot alter the skill score.

---

## Phase 8: User Story 4 - Proctored AI Interviews (Priority: P2)

**Goal**: Consented, advisory proctoring with a recruiter timeline and rating, waiver, retention and audit. Flags never change a score, verdict or status.

**Independent Test**: Start a stubbed interview over HTTP. Events before consent are dropped, events after consent are stored with server-set weights, the rating follows the thresholds, a waiver gives `unmonitored`, purge deletes data and audits, and no score or status changes.

### Tests for User Story 4

- [ ] T058 [P] [US4] Create `tests/test_proctoring.py`: events before monitoring consent are dropped; `ProctorEvent.weight` and `ProctorEvent.technical` come from the server table, not the request; unknown kinds ignored; size, per-minute and per-interview caps; `second_window` created only by the server when a different `client_id` heartbeats while the first is alive; rating thresholds give clean, some concerns, serious concerns; waiver gives `unmonitored` and needs a reason and status `ready`; level `off` records nothing; an interview with an empty `InterviewSession.proctoring_level` (created before this release) shows no Proctoring section; the score, verdict, readiness band and `Application.status` are identical with and without events; purge deletes rows and snapshot files past `PROCTORING_RETENTION_DAYS` and writes `proctoring_purged`; deleting a candidate removes their events and snapshot folder; viewing events is audited as `proctoring_viewed`

### Implementation for User Story 4

- [ ] T059 [US4] Create `app/interview/proctoring.py`: event kinds, weights table and thresholds from contracts/interview-proctoring.md, `rate(session)` returning rating and weighted total, strict-level adjustments, `purge()` and a `python -m app.interview.proctoring purge` entry point. Grading code in `engine.py` must not import this module
- [ ] T060 [US4] Add the monitoring notice text to `app/interview/notice.py` (separate from the interview notice, marked as a draft pending data-protection review)
- [ ] T061 [US4] In `app/interview/routes.py` require `agree_monitoring` in `interview_begin` when monitoring applies, store `InterviewSession.proctoring_consent_text` and `InterviewSession.proctoring_consented_at`, audit `proctoring_consent`, and show decline instructions instead of starting; copy `Job.proctoring_level` onto `InterviewSession.proctoring_level` when the interview is created
- [ ] T062 [US4] Add `POST /interview/{token}/proctor/events`, `/proctor/heartbeat` and `/proctor/snapshot` to `app/interview/routes.py` per contracts/interview-proctoring.md (batching, filtering of `ProctorEvent.detail`, caps, rate limit, 204 responses, snapshot size limit and storage under `proctoring/{session_id}/` up to `PROCTORING_SNAPSHOT_CAP`)
- [ ] T063 [US4] Recompute `InterviewSession.integrity_rating` and `InterviewSession.integrity_score` when the interview completes and when late events arrive, in `app/interview/routes.py`
- [ ] T064 [US4] Add `POST /recruiter/interviews/{id}/proctoring/waive` in `app/interview/routes.py` (reason required, only while status is `ready`, stores `InterviewSession.proctoring_waived_by` and `InterviewSession.proctoring_waiver_reason`, audits `proctoring_waived`)
- [ ] T065 [P] [US4] Vendor the face-detection model and runtime into `app/static/vendor/face-detector/` with a `README.md` stating source, version and licence (research R6)
- [ ] T066 [P] [US4] Create `app/static/proctor.js` (vanilla JS): start only after consent, device check, `visibilitychange` and blur, paste (length only), camera and microphone track end or mute, face sampling every 2 seconds, raising an event only after 5 seconds without a face or with more than one face (3 seconds in strict mode), `client_id` heartbeat every 15 seconds, batched event posts, fixed polite reminders, snapshots only on face events, and a `monitoring_unavailable` event if the detector cannot load
- [ ] T067 [US4] Update `app/templates/interview/room.html` with the monitoring notice and checkbox, the device-check step, decline and contact message, and the proctor script include
- [ ] T068 [US4] Add the Proctoring section to `app/templates/interview/report.html`: rating, weighted total and the weights table, event timeline grouped by question, technical events listed separately, snapshots (each view audited as `proctoring_viewed`), waiver notice and "monitoring unavailable" notice, and for a `serious_concerns` rating a prompt suggesting a follow-up conversation (no automatic action)
- [ ] T069 [US4] Add the `proctoring_level` field (`off`, `standard`, `strict`, invalid falls back to the default) to `app/templates/job_form.html` and `POST /recruiter/jobs/save` in `app/main.py` (after T056, same files)
- [ ] T070 [US4] Call `proctoring.purge()` on recruiter dashboard load in `app/main.py`, and make `POST /recruiter/candidates/{id}/delete` remove proctoring events and snapshot folders with the application
- [ ] T071 [US4] Add proctoring styles to `app/static/style.css` and bump the `?v=` number in `app/templates/_head.html` (after T049)

- [ ] T085 [US4] Make `proctoring.purge()` in `app/interview/proctoring.py` idempotent and safe to run twice at once, and document in the README how to schedule `python -m app.interview.proctoring purge` daily (a Windows Task Scheduler example and a cron example), so SC-012 does not depend on a recruiter opening the dashboard

**Checkpoint**: Proctoring and verification work together in the interview report.

---

## Phase 9: User Story 6 - Leadership Interview Scope (Priority: P3) (do first: before Phases 7 and 8)

**Goal**: Every interview menu item and decision has a recorded in or out so the delivered V1 matches what leadership approved.

**Independent Test**: Every row of the spec's Interview Feature Menu has an In or Out, every decision D1 to D9 has an answer or a confirmed default.

- [ ] T072 [US6] Record leadership's answers in `spec.md`: mark each Interview Feature Menu row In or Out and add the chosen value beside each of D1 to D9, noting "default confirmed" where unchanged
- [ ] T073 [US6] Reconcile the plan with those answers: update defaults in `plan.md`, `research.md` (R6 snapshots, R7 weights and thresholds, R9 retention, R11 levels) and `contracts/interview-proctoring.md`, and adjust or drop tasks T051 to T071 that depend on any item marked Out
- [ ] T074 [US6] Confirm in writing (a short note at the end of `spec.md`) that the data-protection review of both notices (D8) is scheduled before launch

**Checkpoint**: Scope is final. Phase 7 and 8 start from these answers; with no answers the defaults apply.

---

## Phase 10: Polish & Cross-Cutting Concerns

- [ ] T075 Amend `.specify/memory/constitution.md` (after T082): add `proctoring/` to the Data Protection do-not-commit list, add proctoring events and snapshots to what is deleted with an application, and add the monitoring-consent rule; bump the version and dates. Needed before Release 3
- [ ] T076 Update `CLAUDE.md` in the same change (hiring workflow, architecture, data model, invariants, commands including the purge command) so it matches the constitution
- [ ] T077 [P] Document `PROCTORING_RETENTION_DAYS` and `PROCTORING_SNAPSHOT_CAP` behaviour in `.env.example` and the README sections that list settings
- [ ] T078 [P] Add `seed.py` data covering every state the tabs and pipeline show (a flagged candidate per check, a clean candidate, a failed check, a completed interview with verification and proctoring events)
- [ ] T079 Run the full `pytest` suite and fix any regression
- [ ] T080 Walk through every manual scenario in `quickstart.md` and record the result of each in the PR description, including the proctoring browser checks that automated tests cannot cover
- [ ] T081 Review accessibility of the new pages (tab bar keyboard use, status not conveyed by colour alone, camera and consent controls labelled) and fix findings in the templates and `app/static/style.css`
- [ ] T086 Record an `interview_completed` audit row in `app/interview/engine.py` when an interview finishes, so the share of started interviews that complete (SC-013) can be counted from the audit log; add the assertion to `tests/test_interview.py`
- [ ] T087 Write `specs/003-ats-v1-product-scope/measurement-plan.md` describing how each outcome that needs people or time is measured: SC-004 usability test (10 recruiters), SC-006 and SC-007 scripted and honest test interviews, SC-011 pilot survey, SC-013 completion rate before and after proctoring, with who runs each, sample size and pass mark
- [ ] T088 Add regression assertions in `tests/test_app.py` for rules that must stay unchanged: `process_application` passes only masked text to `rule_score`, `llm_score` and `generate_review` (stubs capture arguments, FR-010); the careers pages and `/interview/{token}` pages contain no finding text, score, rating, claim or verification result (FR-021 and Principle V); the existing interview and screening tests still pass unchanged (FR-045)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: none
- **Foundational (Phase 2)**: after Setup. Blocks everything
- **US2 (Phase 3)**: after Foundational. Blocks US3 and US1 (the tab shell)
- **US3 (Phase 4)**: after US2. Its `run_screening` change (T022) precedes US7's T039
- **US1 (Phase 5)**: after US2. Independent of US3 apart from sharing `style.css` and `_head.html`
- **US7 (Phase 6)**: after Foundational. T039 needs T022 (US3). The profile strip (T047) needs the tab shell (T013)
- **US5 (Phase 7)** and **US4 (Phase 8)**: after Foundational. Independent of the profile work. US4's report section (T068) and job form field (T069) follow US5's (T057, T056) because they edit the same files. Start after US6 answers, or on the defaults. T052 to T054 depend on T082 (constitution amendment approved)
- **US6 (Phase 9)**: do before Phases 7 and 8. Its answers, or written confirmation of the defaults, must exist before US5 and US4 start
- **Polish (Phase 10)**: after the stories being released

### Shared-file ordering

`app/main.py`, `app/models.py`, `app/static/style.css`, `app/templates/_head.html`, `app/templates/job_form.html`, `app/templates/interview/report.html` are touched by several stories. Do those tasks in task-number order, not in parallel.

### Parallel Opportunities

- Setup: T002 and T003
- Foundational: T008, T009 and T010 together after the model tasks start
- US3: T020 and T021 (tests) together
- US1: T029 fixtures while T031 is being written
- US7: T036 and T037 tests; T044 and T046 front-end files
- US5: T052 and T053 (two agents); T050 tests
- US4: T058 tests, T065 vendoring and T066 script
- Across stories: after Foundational, one developer can take US2 to US1 to US3, a second US7 (from T040 on), a third US5 then US4

### Parallel Example: User Story 4

```text
Task: "Create tests/test_proctoring.py"                              (T058)
Task: "Vendor face detector into app/static/vendor/face-detector/"   (T065)
Task: "Create app/static/proctor.js"                                 (T066)
```

---

## Implementation Strategy

### MVP First (profile tabs and scorecard)

1. Phase 1 and Phase 2
2. Phase 3 (US2) then Phase 4 (US3)
3. **Stop and validate** with quickstart scenario 1. This delivers what the recruiter asked for first: screening results beside the score and a tab per check

### Incremental Delivery

1. Release 1: Foundational, US2, US3, US1 (formatted resume), US7 (pipeline view). All four P1 stories
2. Release 2: US6 decisions recorded, US5 (verification questions)
3. Release 3: US4 (proctoring), after legal review of the monitoring notice (D8)
4. Release 2 starts with T082 (the Principle I and V amendment, owner approval required). Release 3 includes T075

### Notes

- Commit after each task or logical group. Keep the suite green after every task
- Candidate pages must never show scores, claims, verification results, proctoring counts or ratings
- No task may let proctoring, verification or pipeline data set `status`, `auto_status` or any score (constitution Principle II)

## Phase 11: Convergence

- [X] T089 Let screening continue after one factual check crashes: in `collect_findings` (`app/screening/__init__.py`) record the failing check as `failed`, keep running the remaining checks, set `screening_status` to `partial` (still `error` only if every check fails), and update `tests/test_screening_flow.py::test_a_failing_check_never_blocks_scoring` and `tests/test_screening_checks.py` to match per FR-022e (partial)
- [X] T090 Show a failed stage's short reason as visible text, not only a tooltip, in `app/templates/application/_pipeline.html`, and assert it in `tests/test_runs.py` per FR-022b (partial)
