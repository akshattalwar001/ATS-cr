# Tasks: Fetch Email Resumes by Job

**Input**: Design documents from `specs/009-fetch-by-job/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/fetch.md, quickstart.md

**Tests**: Included. Project convention (CLAUDE.md) requires offline tests for new behaviour, and each spec story has an independent test.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on incomplete tasks)
- **[Story]**: US1 one job · US2 count limit · US3 result and audit · US4 close matching

---

## Phase 1: Setup

- [X] T001 Confirm the baseline: run `pytest tests/test_email_intake.py tests/test_runs.py` and note any failures already present before changes.

---

## Phase 2: Foundational (blocks all stories)

- [X] T002 Add `Application.job_match` and `Application.match_subject` (see data-model.md `Application.job_match`, `Application.match_subject`) in app/models.py.
- [X] T003 Add two `_ensure_schema` lines for the new `applications` columns in app/main.py.
- [X] T004 [P] Add `iter_unread(max_items)` to app/graph_client.py. It is a generator yielding normalised messages newest first, paging lazily with `$top=50` via `@odata.nextLink`. In group mode it yields from `_list_group_posts(max_items)` (research.md R3).
- [X] T005 Extend `poll_mailbox` in app/email_intake.py with `job_id=None, limit=None, scan=None`:
  - Iterate `gc.iter_unread(scan or gc.fetch_limit())`.
  - Per message, in this order (research.md R3): already seen → match the subject → no match / other job → download and ingest.
  - Stop when the count of ingested results equals `limit`.
  - Return results including the new statuses `other_job` and `left_at_limit`. Neither is ever marked read.
  - With no arguments, behaviour matches today except the matching-before-resume order (spec FR-009, FR-013).
- [X] T006 Let `ingest_message` in app/email_intake.py accept a precomputed `match` and set `job_match`/`match_subject` (data-model.md `Application.job_match`, `Application.match_subject`; subject cut to 255). Add `match=<kind>` to the `ingested` audit detail.
- [X] T007 Update existing tests in tests/test_email_intake.py and tests/test_runs.py that stub `list_unread` or depend on the old order, so the suite is green again.

**Checkpoint**: the CLI poll behaves as before, and the suite passes.

---

## Phase 3: User Story 1 - Fetch applicants for one chosen job (P1) 🎯 MVP

**Goal**: the recruiter picks one open job, or "All open jobs", in a panel; only that job's emails become applications, and other jobs' emails stay unread.
**Independent Test**: stubbed mailbox with emails for two jobs; fetch for one; only it gets applications, and the other emails are not downloaded or marked read.

- [X] T008 [P] [US1] Tests in tests/test_email_intake.py:
  - A filtered poll creates applications only for the chosen job.
  - Other-job emails are not downloaded or marked read and get status `other_job`.
  - No-match emails with no attachment stay unread (`no_job_match`).
  - `job_id=None` files every match as today.
- [X] T009 [P] [US1] Tests in tests/test_app.py:
  - The dashboard shows the fetch panel listing open jobs plus "All open jobs" and not closed jobs.
  - POST with a closed or unknown job redirects with `fetch_error=job_closed` and makes no poll call.
  - With no open jobs, POST redirects with `no_open_jobs`.
  - A valid POST starts a run.
- [X] T010 [US1] Change `runs.start(db, user, job_id=None, limit=None)` in app/runs.py to store `job_id`, `job_title` and `limit` in `run.retrieve`. Change `run_mailbox` to pass `job_id`, `limit` and `scan=500` to `poll` (data-model.md ProcessingRun).
- [X] T011 [US1] In `fetch_email` in app/main.py, read form fields `job` and `limit` (contracts/fetch.md). Validate per FR-012 and redirect to `/recruiter?fetch_error=<code>` on failure without starting a run.
- [X] T012 [US1] Have `dashboard` in app/main.py pass `open_jobs` and the `fetch_error` message (spec FR-012 wording) to the template.
- [X] T013 [US1] Replace the plain fetch button in app/templates/dashboard.html with a `<details class="fetch-panel">` holding:
  - a `<summary>` styled as today's button
  - a form with a job `<select>` (default the first open job, plus "All open jobs")
  - a number input with min 1, max 100 and value 10
  - a **Start fetch** button

  The panel renders `open` with the error message when `fetch_error` is set, and shows the no-open-jobs message with no Start button when there are none.
- [X] T014 [P] [US1] Add panel styles in app/static/style.css and bump `?v=` in app/templates/_head.html.

**Checkpoint**: fetching for one job works end to end with the default count.

---

## Phase 4: User Story 2 - Limit how many applicants one fetch brings in (P1)

**Goal**: the count limits new applications, and the fetch reads deeper, up to 500 emails, when needed.
**Independent Test**: 8 matching emails and a limit of 3 give 3 applications, with 5 left unread.

- [X] T015 [P] [US2] Tests in tests/test_email_intake.py:
  - A limit of 3 with 8 matching emails gives 3 ingested, and the rest are neither downloaded nor marked read.
  - Duplicates and no-resume emails do not count toward the limit.
  - Reading continues past the first page of 50 until the limit is met.
  - It stops at `scan` and reports that the ceiling was hit.
  - `left_at_limit` counts only in-scope emails already read (spec FR-008b).
- [X] T016 [P] [US2] Tests in tests/test_app.py: limits 0, -1, 101 and "abc" redirect with `fetch_error=bad_limit`; a missing limit defaults to 10.
- [X] T017 [US2] In app/email_intake.py, make `poll_mailbox` report `scanned` and `ceiling_hit` (for example via an `on_scanned` callback or a summary result) so the run can store them in `retrieve` (data-model.md ProcessingRun).
- [X] T018 [US2] Store `scanned` and `ceiling_hit` in `run.retrieve` and the new tally keys in `run.tally` in app/runs.py.

**Checkpoint**: Stories 1 and 2 together cover the user's request.

---

## Phase 5: User Story 4 - Match subjects that are close to a job title (P1)

**Goal**: short forms, joined or split words, and one-letter typos match. Today's exact matches are unchanged.
**Independent Test**: close-but-not-exact subjects land on the intended job.

- [X] T019 [P] [US4] Create tests/test_job_match.py covering:
  - every Story 4 scenario
  - a set of at least 20 close subjects (5 or more each of short forms, joined/split words and typos), asserting at least 90% match (SC-006)
  - a regression set: subjects with an exact-word winner today keep the same job
  - the exact-tie-broken-by-close-word case is labelled `close`
  - words shorter than 5 letters get no typo matching
  - the result is the same every time
- [X] T020 [US4] Create app/job_match.py per research.md R2:
  - `SHORT_FORMS`, phrase folding, stopwords (today's plus sr/jr/snr/jnr)
  - Damerau-Levenshtein distance ≤1 for words of 5 or more letters
  - `match(subject, jobs) -> MatchResult | None`, ranked (exact, close, -id)
  - `kind` per spec FR-004e
  - no imports from the DB or network
- [X] T021 [US4] Make `match_job` in app/email_intake.py use `job_match.match` over open jobs ordered by id. Add `match_job_detail` returning the `MatchResult`. Have `poll_mailbox` use it (contracts/fetch.md).
- [X] T022 [US4] Show "Matched by close subject: {{ match_subject }}" on the candidate page in app/templates/application.html when `job_match == "close"`.
- [X] T023 [US4] Add a `match` field to ingested and duplicate rows in app/runs.py `result()`, and show a "close match" marker in app/templates/run_body.html.
- [X] T024 [US4] Update `OUTCOME_REASONS["no_job_match"]` in app/runs.py to mention close matching ("The subject is not close to any open job title…").

**Checkpoint**: close matching works in every fetch, including the CLI.

---

## Phase 6: User Story 3 - See and audit what the filtered fetch did (P2)

**Goal**: the result line, run page and audit name the job, the limit and why emails were left unread.
**Independent Test**: a filtered fetch's summary line and audit entries contain the job, the limit and the leftover counts.

- [X] T025 [P] [US3] Tests in tests/test_runs.py:
  - `summary_line` follows spec FR-010a for: some new and some left for other jobs; left at limit; ceiling hit; nothing found; all jobs.
  - `run_started` audit detail is `mailbox job=<id|all> limit=<n>`.
  - `email_fetched` detail includes `other_job`, `left_at_limit`, `scanned` and `ceiling_hit`.
  - A rejected start writes no audit entry.
- [X] T026 [US3] Rewrite `summary_line` in app/runs.py per spec FR-010a, using `retrieve.job_title` and `limit`. Add labels for `other_job` and `left_at_limit`, and leave out zero parts.
- [X] T027 [US3] Update the `run_started` and `email_fetched` audit details in app/runs.py (research.md R7).
- [X] T028 [US3] In app/templates/run_body.html, show a header line with the job and limit and the left-unread counts. The progress total is `min(limit, in-scope found)`, with the row count as a floor, in `runs.view` (research.md R4).

---

## Phase 7: Polish & Cross-Cutting

- [X] T029 Run the full `pytest` and fix any failures.
- [X] T030 Run the app, open the fetch panel on `/recruiter`, start a fetch for one job (a failure without Graph is expected), check the run page header and the error messages, and take a screenshot.
- [X] T031 [P] Update CLAUDE.md:
  - Hiring workflow step 2 and the Email intake section: the panel, close matching, the count and 500 ceiling, the new outcomes
  - Data model: the new Application fields
  - Audit details
- [X] T032 Set spec.md **Status** to `Implemented`.

---

## Dependencies & Execution Order

- Setup (T001) → Foundational (T002–T007) → US1 (T008–T014) → US2 (T015–T018) → US4 (T019–T024) → US3 (T025–T028) → Polish.
- US4's module T020 depends only on Foundational and could run alongside US1 and US2. It is placed after them because T021 edits the same `poll_mailbox` code.
- US3 reads data recorded by US1, US2 and US4, so it goes last among the stories.

## Parallel Examples

- **Foundational**: T004 (graph_client) alongside T002–T003 (models and schema).
- **US1**: T008, T009 (tests) and T014 (CSS) alongside T010–T013.
- **US4**: T019 (tests) alongside T020 (new module).

## Implementation Strategy

- **MVP**: Phase 2 + US1 + US2, the user's direct request.
- **Then**: US4 close matching, then US3 reporting polish.
- After each story, run its tests and the full suite before moving on.
