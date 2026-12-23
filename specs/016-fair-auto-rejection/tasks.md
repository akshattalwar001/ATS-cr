# Tasks: Screening Stops Rejecting Normal Careers

**Input**: design documents in `specs/016-fair-auto-rejection/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/screens-and-audit.md

**Tests**: included, because project rules require offline tests for automated decisions.

## Phase 1: Setup

No setup is needed: no new dependency, folder or setting in `.env`.

## Phase 2: Foundational (blocks every story)

- [X] T001 Add `Job.auto_reject` in `app/models.py` (data-model.md, `Job.auto_reject`) and its column line in `_ensure_schema` in `app/main.py`
- [X] T002 Add `is_serious(kind, evidence)` and `Finding.serious` in `app/screening/base.py`, and `ScreeningFinding.serious` in `app/models.py` (data-model.md, `ScreeningFinding.serious`)
- [X] T003 [P] Test every row of the serious table, including unknown kinds and missing evidence, in `tests/test_auto_reject.py`

## Phase 3: User Story 1 - Ordinary careers are never rejected automatically (P1)

**Goal**: notes never reject.

**Independent test**: on a job that allows automatic rejection, each of the four situations leaves the application undecided with a note.

- [X] T004 [US1] Test in `tests/test_auto_reject.py`: title drop, title rise, total years and shared phone never reject, alone or together, and neither application of a phone pair is rejected; each still blocks automatic shortlisting; a serious finding next to a note rejects and the audit names only the serious one (FR-001 to FR-004)
- [X] T005 [US1] Make `apply_rejection_rule`, `_mirror` and `store_and_decide` in `app/screening/__init__.py` use serious findings only, with audit text naming serious findings only
- [X] T006 [US1] Label findings "Serious" or "Note to check" in `app/templates/application/_macros.html`; add serious counts to `checks_summary` in `app/screening/__init__.py`; say what can reject in the check descriptions in `app/screening/base.py` (FR-010, FR-012)
- [X] T007 [US1] Show serious findings only as the reason in the rejection banner in `app/templates/application/_decision.html` and in `app/templates/screening_queue.html` (FR-012)

## Phase 4: User Story 2 - The recruiter controls automatic rejection for each job (P1)

**Goal**: nothing is rejected unless the job allows it.

**Independent test**: the same resume with hidden text is rejected on one job and left undecided on another.

- [X] T008 [US2] Test in `tests/test_auto_reject.py`: off by default for new jobs and for a job row created before the column; off means findings stored but no rejection; near-copies across two jobs follow each job's own setting; hidden text in a near-empty resume rejects only when on; an overturned application is never rejected again; turning the setting off leaves a waiting rejection until re-score, which withdraws it with the reason (FR-005 to FR-009)
- [X] T009 [US2] Check the setting in `apply_rejection_rule`, and withdraw on re-score with the contract's reasons, in `app/screening/__init__.py`
- [X] T010 [US2] Add `auto_reject` to the job form values, save, refused-save and autofill routes in `app/main.py`, audited as `job_auto_reject_changed` only when it changes
- [X] T011 [US2] Add the tick box with the contract's text to `app/templates/job_form.html`, and the field to `tests/data/ui_baseline.json`
- [X] T012 [US2] Test in `tests/test_auto_reject.py`: the form saves and audits the setting, and Fill the form keeps it unchanged (FR-008)
- [X] T013 [US2] Show "A person needs to decide" in `app/templates/application/_decision.html` for an undecided application with a serious finding, with a test in `tests/test_auto_reject.py` (FR-011)

## Phase 5: User Story 3 - Past unfair rejections are withdrawn (P2)

**Goal**: people already rejected for something ordinary get a person's look.

**Independent test**: stored waiting rejections of each kind, then one start of the app.

- [X] T014 [US3] Test in `tests/test_auto_reject.py`: note-only and old overlap rejections return to undecided with the right suggestion and an audit entry; serious, confirmed, overturned and human ones are unchanged; a second run does nothing; a failure part-way leaves nothing changed; no AI call, email or shortlist (FR-013, FR-014)
- [X] T015 [US3] Write `correct_unfair_rejections()` in `app/pipeline.py`, sharing the withdrawal code in `app/screening/__init__.py`
- [X] T016 [US3] Call it from `_startup_processing` in `app/main.py` before unfinished runs resume

## Phase 6: Polish

- [X] T017 [P] Turn `auto_reject` on for bench jobs in `evals/sets/_resume.py`, and correct any expectation in `evals/datasets/screening/` that relied on the old rule
- [X] T018 Update tests that relied on the old rule: `tests/test_screening_flow.py`, `tests/test_screening_checks.py`, `tests/test_screening_duplicates.py`, `tests/test_screening_document.py`, `tests/test_shortlisting.py`, `tests/test_fairness_rescore.py`, `tests/test_runs.py`, `tests/test_decision_panel.py`
- [X] T019 Run the full test suite, then `quickstart.md` in the browser on a copy of the database
- [X] T020 [P] Update `CLAUDE.md` and `app/screening/CLAUDE.md`, and set the spec's status to Implemented

## Dependencies

- T001 and T002 come before everything else.
- US1 (T004 to T007) comes before US2, because both change `apply_rejection_rule`. US3 needs the withdrawal code from T009.
- T018 follows T009. T019 follows all code tasks. T020 is last.

## Parallel work

T003 can be written alongside T001 and T002, and T017 alongside Phase 5. The rest share files, so they run in order.

## Strategy

The smallest useful release is US1 with US2: together they stop new unfair rejections. US3 repairs the past ones.

## Phase 7: Convergence

- [X] T021 Correct the remaining texts that describe the old rule in `README.md` and `app/templates/application/_overview.html` per FR-012 (partial)
