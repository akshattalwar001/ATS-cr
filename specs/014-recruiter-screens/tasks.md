# Tasks: Recruiter Screens That Are Easier to Work With

**Input**: spec.md, plan.md, research.md, data-model.md, contracts/ui.md, quickstart.md

Tests are included: the project requires offline tests.

## Phase 1: Setup

- [X] T001 Create `app/candidate_view.py` (pure functions, no database writes, AI or network) and `tests/test_candidate_view.py` with small builders for applications with and without `match_data`

## Phase 2: Foundational

- [X] T002 Implement `facts(app)` in `app/candidate_view.py` per `data-model.md` Facts: skill credit by the score's own rule from `app/scoring.py`, years from `match_data.experience`, else from the masked resume text, else none
- [X] T003 Test `facts` in `tests/test_candidate_view.py`: inferred counts, keyword method, no `match_data`, no dated roles and no stated years, required matched and missing

## Phase 3: User Story 1 - See a candidate's history at a glance (P1)

**Independent test**: a candidate with no findings and one with findings both show roles and skill history.

- [X] T004 [US1] Test `timeline` in `tests/test_candidate_view.py`: order, length, year-only and "Present", gap over 3 months, overlap note, finding attached or listed above, AI-only role added and merged, titles masked, unconfirmed dates marked (`data-model.md` Timeline row)
- [X] T005 [US1] Implement `timeline` in `app/candidate_view.py` (research.md 1)
- [X] T006 [US1] Test `skill_history` in `tests/test_candidate_view.py`: every required and nice-to-have skill listed, not shown, last used, roles, tool-age finding on its skill, total-years finding above (`data-model.md` Skill row)
- [X] T007 [US1] Implement `skill_history` in `app/candidate_view.py`
- [X] T008 [US1] Move the check status and finding blocks of `app/templates/application/_check.html` into `app/templates/application/_macros.html` and use them from `_check.html`
- [X] T009 [P] [US1] Create `app/templates/application/_timeline.html`: status, roles with gaps and overlap note, findings in place, education level, empty and still-processing states, plain wording
- [X] T010 [P] [US1] Create `app/templates/application/_skill_history.html`: status, one row per job skill, findings in place, how older or keyword results were obtained
- [X] T011 [US1] In `application_detail` (`app/main.py`), pass facts, timeline and skill history to the template; route the two tabs to their templates in `app/templates/application.html`
- [X] T012 [US1] Redesign the header in `app/templates/application.html` and `app/templates/application/_overview.html`: "At a glance" first, then decision, screening, collapsed "How the score was built", AI review, data actions; plain wording; every point, quote, notice and form kept (FR-001 to FR-003)
- [X] T013 [US1] Add the candidate page styles to `app/static/style.css` and bump `?v=` in `app/templates/_head.html`
- [X] T014 [US1] Page tests in `tests/test_recruiter_screens.py`: both tabs with and without findings, overlap adds no count, masked titles, decide, confirm, overturn and mark checked still work, unchanged audit entries; update wording expectations in existing tests

## Phase 4: User Story 2 - Narrow a long candidate list (P2)

**Independent test**: each filter alone and with a status tab; reopening the address gives the same view.

- [X] T015 [US2] Test `parse_filters` and `apply` in `tests/test_candidate_view.py` against `data-model.md` Filters and Rules: ranges with ends included, any and all, bad values ignored, hidden-for-no-data count, unscored last
- [X] T016 [US2] Implement `parse_filters` and `apply` in `app/candidate_view.py`
- [X] T017 [US2] Update `job_candidates` in `app/main.py`: apply filters before counting tabs, pass facts per row; "Past applicants who fit" unchanged
- [X] T018 [US2] Update `app/templates/candidates.html`: GET filter panel keeping `view`, tab links keeping filters, "Clear filters", "Showing N of M", hidden count, years and required matched per row, picked skills with inferred marked (FR-022, `contracts/ui.md`)
- [X] T019 [US2] Add filter panel styles to `app/static/style.css`
- [X] T020 [US2] Page tests in `tests/test_recruiter_screens.py`: combined filters and tab, tab counts, address reopened, clear, bad parameters return 200, no status or audit change

## Phase 5: User Story 3 - Know that Fill the form is working (P3)

**Independent test**: click the button and watch the page before it reloads.

- [X] T021 [US3] In `app/templates/job_form.html`, add the spinner, status text and inline script: act on that button only, disable it, block further submits, restore on `pageshow` (FR-017, FR-018)
- [X] T022 [US3] Add spinner styles (respecting reduced motion) to `app/static/style.css`
- [X] T023 [US3] Test in `tests/test_recruiter_screens.py` that the New job page carries the progress markup and the button still posts to the autofill route

## Phase 6: Polish

- [X] T024 Run `pytest` and fix failures
- [X] T025 Check the three screens in the running app per `quickstart.md`, on a copy of the database, including a narrow window
- [X] T026 Update `CLAUDE.md` (candidate view module, list filters, candidate page) and mark spec 014 Implemented; tick items 1, 3 and 4 in `TODO.md` "Walkthrough feedback"

## Dependencies

T001 → T002, T003 → US1 and US2. US3 needs nothing. Within US1: T004→T005, T006→T007, T008→T009 and T010→T011→T012→T014. T013, T019 and T022 share the stylesheet and run one after another.

## Parallel opportunities

T009 and T010; US3 alongside US2.

## Implementation strategy

US1 first (the biggest gain for recruiters) and check it, then US2, then US3.

## Phase 7: Filter change (2026-12-23)

- [X] T027 [US2] Update `tests/test_candidate_view.py` and `tests/test_recruiter_screens.py`: experience orders (unknown last, ties by score), old year parameters ignored, skills dropdown with picked count
- [X] T028 [US2] In `app/candidate_view.py` replace the year range with the `most_exp` and `least_exp` orders
- [X] T029 [US2] In `app/templates/candidates.html` add the single "Sort by" list and the skills dropdown, and remove the year fields
- [X] T030 [US2] Style the dropdown in `app/static/style.css` and bump the version in `app/templates/_head.html`
- [X] T031 Run `pytest`, check the list in the running app, update `CLAUDE.md` and mark spec 014 Implemented
