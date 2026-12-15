---

description: "Task list for Automatic Shortlisting and Shortlisted Tab"
---

# Tasks: Automatic Shortlisting and Shortlisted Tab

**Input**: Design documents from `specs/002-auto-shortlist-and-tab/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/routes.md, quickstart.md; constitution v3.0.0

**Tests**: Included. The spec asks for measurable guarantees (SC-003, SC-005, SC-006) and the constitution requires offline tests.

**Organization**: Tasks are grouped by user story. Each task names its file. `[P]` means it can run beside other `[P]` tasks (different files, no unfinished dependency).

## Format: `[ID] [P?] [Story] Description`

## Phase 1: Setup

**Purpose**: Schema that every story needs.

- [X] T001 Add `Job.auto_shortlist` (boolean, default true) and the five `Application` columns `shortlist_state`, `auto_shortlisted_at`, `shortlist_reviewed_by`, `shortlist_reviewed_at`, `shortlist_locked` in `app/models.py`, per data-model.md `Job.auto_shortlist`, `Application.shortlist_state`, `Application.auto_shortlisted_at`, `Application.shortlist_reviewed_by`, `Application.shortlist_reviewed_at` and `Application.shortlist_locked`
- [X] T002 Add one best-effort `ALTER TABLE ... ADD COLUMN` line per T001 column to `_ensure_schema` in `app/main.py` (`jobs.auto_shortlist` with default 1 so existing jobs are on, per FR-009)
- [X] T003 [P] Add the `auto_shortlist` checkbox ("Shortlist automatically", ticked by default for a new job) to `app/templates/job_form.html` and accept `auto_shortlist` in the job save route in `app/main.py`, per FR-009 and `Job.auto_shortlist` in data-model.md

**Checkpoint**: The app starts on an existing database and the job form saves the new setting.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: The rule and state logic that User Stories 2 and 3 both use.

- [X] T004 Create `app/shortlisting.py` with `qualifies(app, job, finding_count, word_count, min_words)` returning `(bool, reason)` per contracts/routes.md and research R1: true only when `auto_status == "shortlist"`, word count is at least `min_words`, `finding_count == 0`, `job.auto_shortlist` is on, `app.status == "new"`, `decided_by_human` is false and `Application.shortlist_locked` is false
- [X] T005 Add `apply(db, app, job, min_words)` to `app/shortlisting.py` per research R3 and R4 and the state transitions in data-model.md: shortlist a qualifying application (`status="shortlisted"`, `decision_source="shortlist"`, `Application.shortlist_state="auto"`, `Application.auto_shortlisted_at`, audit `auto_shortlisted` with score and threshold); withdraw an unconfirmed `auto` one that no longer qualifies (`status="new"`, `Application.shortlist_state="withdrawn"`, audit `shortlist_withdrawn` with the reason); do nothing for human-decided applications. It adds audit rows and never commits
- [X] T006 Call `shortlisting.apply` from `process_application` in `app/pipeline.py` after `run_screening` and before `generate_review`, inside its own try/except that audits `shortlist_error` and leaves the score and status unchanged (constitution IV)
- [X] T007 In `apply_rejection_rule` in `app/screening/__init__.py`, when it rejects an application whose `Application.shortlist_state` is `auto`, set the state to `withdrawn` and audit `shortlist_withdrawn` (research R4; rejection wins, FR-014)

**Checkpoint**: Scoring a qualifying application shortlists it and a rescore withdraws it when it stops qualifying. No pages yet.

---

## Phase 3: User Story 1 - See every shortlisted candidate in one place (Priority: P1) 🎯 MVP

**Goal**: A Shortlisted tab listing every shortlisted candidate across all jobs.

**Independent Test**: With candidates shortlisted by hand in two jobs, the tab lists exactly those, with role, score and source, and the dashboard shows the count.

### Tests for User Story 1

- [X] T008 [P] [US1] Write tab tests in `tests/test_shortlisting.py` (reuse the helpers from `tests/test_screening_flow.py`): lists only shortlisted applications across two jobs newest first; the `job` filter and the `source=system` filter; the empty message; source labels "System, not confirmed", "System, confirmed" and "Person"; a candidate leaves the tab when set to hold; the dashboard count; an anonymous request redirects to login; `shortlisted_viewed` is audited (FR-001, FR-002, FR-003)

### Implementation for User Story 1

- [X] T009 [US1] Add `GET /recruiter/shortlisted` to `app/main.py` per contracts/routes.md: query shortlisted applications with optional `job` and `source=system` filters, order by the derived shortlist time from data-model.md ("Derived values for the tab", using `Application.auto_shortlisted_at` and `Application.shortlist_reviewed_at`), audit `shortlisted_viewed`
- [X] T010 [US1] Create `app/templates/shortlisted.html`: a table of candidate, role, score, source label and date linking to `/recruiter/applications/{id}`, a job filter, a "System, not yet confirmed" toggle and an empty-state message (model it on `app/templates/screening_queue.html`)
- [X] T011 [US1] Add a "Shortlisted" entry beside Jobs in `app/templates/app.html` (active on `/recruiter/shortlisted`) and add `shortlisted_total` and `shortlisted_unconfirmed` to the dashboard route in `app/main.py`; show a count card linking to the tab in `app/templates/dashboard.html` (FR-003)

**Checkpoint**: The tab works for hand-shortlisted candidates. This is the MVP and ships without automatic shortlisting.

---

## Phase 4: User Story 2 - The system shortlists strong candidates automatically (Priority: P1)

**Goal**: Qualifying applications are shortlisted at scoring time with no recruiter action.

**Independent Test**: A clean, above-threshold resume applied through the careers form appears shortlisted, marked as shortlisted by the system, with an `auto_shortlisted` audit row and no email.

### Tests for User Story 2

- [X] T012 [P] [US2] Write rule tests in `tests/test_shortlisting.py`: one failing case per condition of `qualifies` (score below threshold, missed knockout, near-empty text, a factual finding, an AI plausibility note, job setting off, human-decided, locked) and the passing case (FR-004, FR-012, SC-003)
- [X] T013 [P] [US2] Write pipeline tests in `tests/test_shortlisting.py`: a qualifying careers-form application is shortlisted with `decision_source="shortlist"` and an `auto_shortlisted` audit row carrying score and threshold; no outbox file or email is produced (FR-005, FR-011, SC-006); screening rejection beats shortlisting; re-scoring never changes a recruiter decision (SC-005); a raised threshold plus re-score withdraws an unconfirmed shortlist with `shortlist_withdrawn`; a withdrawn application can be shortlisted again when it qualifies (FR-008); a shortlisted earlier application that gains a duplicate mirror finding is rejected and withdrawn
- [X] T014 [US2] Pin the existing tests that assert `status == "new"` for a high-scoring clean resume by creating their jobs with `auto_shortlist=False`, in `tests/test_screening_flow.py`, `tests/test_screening_document.py`, `tests/test_screening_duplicates.py` and `tests/test_app.py`; keep each test about what it was about (research R7). Run the full suite and fix any other failure the new step causes

### Implementation for User Story 2

- [X] T015 [US2] Make `process_application` and the rescore path pass the finding count and word count to `shortlisting.apply`, and confirm `POST /recruiter/jobs/{id}/rescore` in `app/main.py` runs the same path so Re-score all shortlists previously scored applications (research R6)
- [X] T016 [US2] Verify an application scored before this feature is shortlisted by Re-score all and that nothing is backfilled at startup; add the case to `tests/test_shortlisting.py`

**Checkpoint**: Automatic shortlisting works end to end and is covered by tests.

---

## Phase 5: User Story 3 - Recruiter confirms or overturns automatic shortlists (Priority: P2)

**Goal**: A recruiter can confirm or overturn any automatic shortlist in one click.

**Independent Test**: Open an automatically shortlisted candidate; the banner shows score against threshold; Confirm keeps it through a re-score; Overturn removes it from the tab and the system never re-shortlists it.

### Tests for User Story 3

- [X] T017 [P] [US3] Write route tests in `tests/test_shortlisting.py` for every route in contracts/routes.md: confirm sets `Application.shortlist_state="confirmed"`, `decided_by_human` and the reviewer, audits `shortlist_confirmed`, and survives a re-score; overturn validates the status (400), sets the status, `Application.shortlist_locked` and state `overturned`, audits `shortlist_overturned`, and a re-score does not shortlist it again; 409 when the state is not `auto`; 404 unknown; the main decide form confirms when choosing shortlisted and overturns otherwise; the banner appears on the candidate page only for an automatic shortlist; candidate-facing pages never show shortlist state (FR-006, FR-007, FR-010, FR-013)

### Implementation for User Story 3

- [X] T018 [US3] Add `confirm(db, app, user)` and `overturn(db, app, user, status, note)` to `app/shortlisting.py` per research R3 and the state transitions in data-model.md, setting `Application.shortlist_reviewed_by` and `Application.shortlist_reviewed_at`
- [X] T019 [US3] Add `POST /recruiter/applications/{id}/shortlist/confirm` and `.../shortlist/overturn` to `app/main.py` per contracts/routes.md, and make `decide_application` call `confirm` or `overturn` when the application's `Application.shortlist_state` is `auto` (a person choosing shortlisted confirms; any other status overturns)
- [X] T020 [US3] Add the automatic-shortlist banner to `app/templates/application.html` (shows who decided, score against `job.shortlist_threshold`, Confirm and Overturn forms, and for an overturned or confirmed one a short note), with the route passing what it needs in `app/main.py`
- [X] T021 [US3] If the banner or tab need new styles, add them to `app/static/style.css` and bump the `?v=` number in `app/templates/_head.html` (currently `?v=5`)

**Checkpoint**: All three stories work independently and together.

---

## Phase 6: Polish and Cross-Cutting Concerns

- [X] T022 [P] Update `CLAUDE.md`: workflow step 3 and 4 (the system may shortlist), an "Automatic shortlisting" architecture entry for `app/shortlisting.py`, the new routes, the new columns in the data model entry, and change "once built" to present tense in the overview
- [X] T023 [P] Update `README.md` with a short "Automatic shortlisting and the Shortlisted tab" section: what qualifies, the per-job switch, confirm and overturn, that nothing is emailed, and that Re-score all applies it to earlier applications
- [X] T024 [P] Add demo applications to `seed.py` that show the feature: a strong clean candidate (shortlisted by the system), a strong candidate with a planted overlap (rejected, not shortlisted) and a strong candidate for a job with `auto_shortlist` off
- [X] T025 Run the SC-003 check from quickstart.md section 3 on the seeded data: no application with a finding, a missed knockout or near-empty text has `decision_source = 'shortlist'`
- [X] T026 Run the full offline suite (`.venv\Scripts\python.exe -m pytest -q`) and the manual quickstart.md section 2 in the browser on a scratch database with AI keys blanked

---

## Dependencies and Execution Order

- Phase 1 (T001 to T003): T001 then T002, both touch the models and `app/main.py`; T003 can run beside T002.
- Phase 2 (T004 to T007) depends on Phase 1 and blocks Stories 2 and 3. T004 then T005 (same file), then T006 and T007 (different files, both need T005).
- Story 1 (T008 to T011) needs only Phase 1, so it can ship before Phase 2 is done; T008 can be written first.
- Story 2 (T012 to T016) needs Phase 2. T014 must finish before the full suite is green.
- Story 3 (T017 to T021) needs Phase 2 and Story 2's banner data (T018 builds on T005).
- Polish needs the stories it describes.

Files edited by several tasks, so those tasks are never parallel with each other: `app/main.py` (T002, T003, T009, T011, T015, T019, T020), `app/shortlisting.py` (T004, T005, T018), `tests/test_shortlisting.py` (T008, T012, T013, T016, T017).

### Parallel Opportunities

- T003 beside T002.
- T008, T012, T013 and T017 are test sections that can be written ahead of their implementation.
- T022, T023 and T024 touch different files.

```text
Task: "T008 [US1] tab tests in tests/test_shortlisting.py"
Task: "T010 [US1] shortlisted.html template"
Task: "T022 CLAUDE.md update"
Task: "T024 seed.py demo cases"
```

## Implementation Strategy

1. **MVP (Story 1)**: Phase 1, then T008 to T011. The Shortlisted tab ships on its own and is useful with hand-shortlisted candidates.
2. **Automation (Story 2)**: Phase 2 then T012 to T016. Turn it on and watch the audit log; the per-job switch is the safety valve.
3. **Review (Story 3)**: T017 to T021 so a person can confirm or overturn from the candidate page.
4. **Polish**: docs, seed and the full verification.

## Notes

- Every task keeps constitution v3.0.0 Principle II: two automated outcomes only, both audited and overturnable; a person's decision and a confirmed shortlist are never changed; an automatic shortlist never emails the candidate.
- New columns need `_ensure_schema` lines (T002); there is no migration tool.
- Existing high-scorer tests are pinned with `auto_shortlist=False` (T014) so they stay about what they test.
- Commit after each phase checkpoint.
