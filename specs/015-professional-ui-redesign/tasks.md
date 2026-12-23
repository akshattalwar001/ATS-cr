# Tasks: Professional UI Redesign

**Input**: Design documents from `specs/015-professional-ui-redesign/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/ui-contract.md, `design-system/ats/MASTER.md` (the guide)

**Tests**: Included. The project requires passing offline tests, and the UI contract needs protection while markup moves.

**Format**: `[ID] [P?] [Story] Description`. [P] = different files, can run in parallel.

Every page task also means: remove inline styles, use only the guide's tokens and the shared macros, keep everything the UI contract lists for that page, and go through the guide's page checklist.

## Phase 1: Setup

**Purpose**: Record how things are now, before anything changes

- [X] T001 Record today's forms (target, method, field names) and links for every page, and the exact locked texts, as `tests/data/ui_baseline.json`, using the seeded test app and a small script in the scratchpad
- [X] T002 Take "before" pictures of the dashboard, a candidate list and a candidate page at 1440 by 900 and 375 wide from a throwaway demo database (see quickstart.md), kept in the scratchpad

## Phase 2: Foundation (blocks all stories)

**Purpose**: The shared look every page uses

- [X] T003 Write `tests/test_design.py`: tokens in `app/static/style.css` match the guide; text pairs reach 4.5:1 and outlines 3:1; forms, field names and links in `tests/data/ui_baseline.json` are still on each page; locked texts are identical; pages contact no outside host other than the font service used today (FR-014, FR-017, FR-019, FR-021)
- [X] T004 Rewrite `app/static/style.css` around the guide's tokens: base, type, buttons, fields, status labels, tables, tabs, notices, empty states, meters, focus, reduced motion, 44-pixel touch controls; remove entrance animations. Keep the old token names as aliases of the new ones so pages not yet rebuilt stay readable (FR-001 to FR-005, FR-018)
- [X] T005 [P] Serve the original logo colours and a light favicon in `app/brand.py`
- [X] T006 [P] Update `app/templates/_head.html`: one font, light theme colour, bump `?v=`; check that the font's digits line up in tables (research.md 3)
- [X] T007 Create `app/templates/_ui.html` with macros for status labels, avatar, score meter and empty state (the page head is the `.head` style; menu icons live in `_nav.html`), using the words and tones in data-model.md
- [X] T008 Create `app/templates/_nav.html` and rebuild `app/templates/app.html` with the sidebar, the `<details>` menu for narrow screens and a "Skip to content" link (FR-016); rebuild `app/templates/base.html` with the public header and footer
- [X] T009 Add menu tests to `tests/test_design.py`: every destination and Sign out are in the narrow menu without scripting

**Checkpoint**: Every page loads with the new colours, and all existing tests pass

## Phase 3: User Story 1 - Work through jobs and candidates faster (P1) 🎯 first release

**Goal**: Dashboard, candidate list and candidate page in their new layout

**Independent Test**: Sign in, open a job, filter, open a candidate, decide. SC-002 and SC-003 hold at 1440 by 900.

- [X] T010 [P] [US1] Rebuild `app/templates/dashboard.html` and `app/templates/_upload_panel.html`: action row, search, one strip of numeric figures, job table, Quality link, "Demo data" section at the bottom (FR-007, FR-008)
- [X] T011 [P] [US1] Rebuild `app/templates/candidates.html`: tabs, one filter bar, rows of about 56 pixels with Experience and Required skills columns, past applicants (FR-009, FR-010)
- [X] T012 [US1] Create `app/templates/application/_decision.html` with the status, automatic notices in every state, Confirm, Overturn, Resend notice and the decision form (FR-011, FR-012)
- [X] T013 [US1] Rebuild `app/templates/application.html` in two columns with the sticky panel on every tab, above the tabs when narrow
- [X] T014 [US1] Rebuild `app/templates/application/_overview.html` and `app/templates/application/_macros.html`: key facts first, score detail collapsed, every quote and point kept
- [X] T015 [P] [US1] Restyle `app/templates/application/_timeline.html`, `_skill_history.html`, `_check.html`, `_resume.html`, `_interview.html` and `_pipeline.html`
- [X] T016 [US1] Extend `tests/test_design.py`: the decision panel is on every tab; automatic decisions show label, reason, Confirm and Overturn in each state; the demo reset still needs RESET
- [X] T017 [US1] Check these pages in the browser at 1440 by 900 and 375 wide, including SC-002 and SC-003, and run the full test suite (FR-020, SC-006)
- [X] T018 [US1] **Owner checkpoint**: show before and after pictures and wait for approval (SC-007). Record changes asked for in `design-system/ats/MASTER.md` before continuing

## Phase 4: User Story 2 - A trustworthy careers site and interview (P2)

**Goal**: Public pages that work as well on a phone as on a computer

**Independent Test**: At 375 wide, open a role, apply, open an interview link and answer a question.

- [X] T019 [P] [US2] Rebuild `app/templates/careers.html` with the automated-screening text unchanged
- [X] T020 [P] [US2] Rebuild `app/templates/job.html`: description, application form, consent, other-roles choice, success and duplicate messages
- [X] T021 [P] [US2] Rebuild `app/templates/interview/room.html`, `_poll.html` and `_macros.html`: notice, question, recording, typing, waiting, retry, finished; keep every id the script reads
- [X] T022 [US2] Check the careers and interview flow in the browser at 375 and 1440 wide (FR-013)

## Phase 5: User Story 3 - Every other screen matches (P3)

**Goal**: Nothing left from the old look

**Independent Test**: Open each page and compare it with the guide.

- [X] T023 [P] [US3] Rebuild `app/templates/job_form.html`, keeping the spinner, AI marks and "Skills as matched"
- [X] T024 [P] [US3] Rebuild `app/templates/login.html`, `shortlisted.html` and `screening_queue.html`
- [X] T025 [P] [US3] Rebuild `app/templates/run.html`, `run_body.html`, `audit.html` and `quality.html`
- [X] T026 [P] [US3] Rebuild `app/templates/skills.html` and `skills_cleanup.html`
- [X] T027 [P] [US3] Rebuild `app/templates/interview/list.html`, `new.html` and `report.html`
- [X] T028 [US3] Remove the old token aliases and unused rules from `app/static/style.css`; add leftover checks to `tests/test_design.py`: no raw colours in templates or outside the tokens, no inline styles except data values, no old fonts (SC-001)

## Phase 6: User Story 4 - Any screen size and keyboard (P3)

**Goal**: The access requirements hold on every page

**Independent Test**: Go through each page at four widths, then with the keyboard only.

- [X] T029 [US4] Check every page at 375, 768, 1024 and 1440 for sideways scrolling, contrast, missing names and missing labels with a script in the browser, and fix what it finds (FR-015, FR-017, SC-004, SC-005)
- [X] T030 [US4] Go through the main flows with the keyboard only and with reduced motion, checking focus is visible and never covered, and fix what is found (FR-005, FR-018)
- [X] T031 [US4] Check long names, titles and skills, empty lists, failed and unfinished candidates, no scripting and no web font (spec Edge Cases)

## Phase 7: Finish

- [X] T032 Run the quickstart.md scenarios and the full test suite (FR-020, SC-006)
- [X] T033 Run the UI UX Pro Max review rules (`references/quick-reference.md`, sections 1 to 9) against the finished pages and fix gaps (FR-006)
- [X] T034 Update `CLAUDE.md` with the design guide, tokens and shared macros, and set the spec's Status to Implemented
- [X] T035 Show the owner before and after pictures of the whole product (SC-007)

## Dependencies

- Phase 1 → Phase 2 → Phase 3. Phases 4 and 5 start only after the owner approves at T018.
- Phase 6 needs Phases 3 to 5. Phase 7 is last.
- Within Phase 3: T012 → T013 → T014; T016 to T018 come after the pages.
- T004 comes before T007 and T008.

## Parallel examples

- Foundation: T005 and T006
- US1: T010, T011 and T015
- US2: T019, T020 and T021
- US3: T023 to T027

New styles go into `app/static/style.css`, which these tasks share, so stylesheet edits are made one at a time.

## Strategy

1. Phases 1 to 3 give a usable first release: the daily recruiter screens.
2. Stop at T018 for the owner.
3. Then the public pages, the remaining pages, and the access checks.

## Phase 8: Convergence

- [X] T036 Make the logo link, back links, disclosure headings, checkbox rows, candidate name links and screening check links at least 44 pixels high on touch screens in `app/static/style.css` per FR-018 (partial)
