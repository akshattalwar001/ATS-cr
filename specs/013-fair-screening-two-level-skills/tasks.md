# Tasks: Fair screening and a two-level skill model

**Input**: [spec.md](./spec.md), [plan.md](./plan.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/](./contracts/), [quickstart.md](./quickstart.md)

**Tests**: included (project convention: every behaviour change has offline tests; quickstart names the test files).

**Format**: `- [ ] T### [P?] [US?] Description with file path`

## Phase 1: Setup

- [X] T001 Add `whole_skills` JSON column (default `[]`) to `Job` per data-model.md `Job.whole_skills` in app/models.py, and its `ALTER TABLE jobs ADD COLUMN whole_skills JSON` line in `_ensure_schema` in app/main.py
- [X] T002 Add the `ATS_FAIRNESS_RESCORE` switch (default on) to .env.example, and set `ATS_FAIRNESS_RESCORE=0` for tests in tests/conftest.py next to `ATS_MATCHING_ROLLOUT`

## Phase 2: Foundational (blocks US2, US3, US4)

- [X] T003 Implement the pure validator `check_two_levels(entries) -> list[str]` per contracts/library-rules.md (family = has parts; part must not resolve, by key or alternative name, to a family; no self-reference; a part of a family cannot have parts), plus `new_problems(before, after)` that returns only problems the change adds, in app/skill_library.py
- [X] T004 [P] Unit tests for `check_two_levels` and `new_problems` (chain, self-reference, part with parts, alias resolving to a family, shared parts allowed, existing problems not blocking unrelated edits) in tests/test_skill_levels.py

**Checkpoint**: the rule exists and is tested; user stories can start.

## Phase 3: User Story 1 - Overlapping roles never reject a candidate (P1) MVP

**Goal**: no overlap finding on any job; a one-time re-score withdraws unconfirmed overlap-only rejections.
**Independent test**: a resume with overlapping full-time roles gets no timeline finding and is not rejected; after the re-score, an overlap-only unconfirmed rejection is withdrawn (audited) and a confirmed one is not.

- [X] T005 [P] [US1] Tests: overlapping full-time roles produce no finding; no title drop or jump between overlapping roles (research.md R9); title regression and jump between consecutive roles still found; part-time overlap still no finding, in tests/test_timeline_overlap.py
- [X] T006 [P] [US1] Tests for the re-score: overlap-only unconfirmed rejection withdrawn with `screening_rejection_withdrawn`; overlap plus hidden text stays rejected; recruiter-confirmed or recruiter-decided application unchanged; note-only application withdrawn but not auto-shortlisted; closed jobs included; resumes after a simulated stop without re-scoring a finished job; runs once (`fairness_rescore` marker) in tests/test_fairness_rescore.py
- [X] T007 [US1] Remove the overlap block from `find_issues` in app/screening/timeline.py (keep `parse_roles` and part-time detection; compare titles only between roles that follow one another, research.md R9); update the module docstring
- [X] T008 [US1] Implement `fairness_rescore()` in app/pipeline.py modelled on `rollout_rescore`: every job (open and closed), `normalize_job_skills` first, then `process_application` for each application; per-job marker `fairness_rescore_job` and final `fairness_rescore` audit rows (data-model.md §State); never raises
- [X] T009 [US1] Start `fairness_rescore` once in the startup background thread after `resume_unfinished` and `rollout_rescore`, gated by `ATS_FAIRNESS_RESCORE`, in app/main.py
- [X] T010 [US1] Update the screening help text that mentions overlapping roles (timeline check explanation) in app/screening/__init__.py and any template that lists it (grep "overlap" in app/templates/)
- [X] T011 [P] [US1] Add a screening eval case: overlapping full-time roles, expected no timeline finding, in evals/datasets/screening/

**Checkpoint**: US1 works alone (spec SC-001, SC-002).

## Phase 4: User Story 2 - Skills have exactly two levels, no invented parts (P1)

**Goal**: unknown skills become individual skills; no chain can be created; "through components" only for families.
**Independent test**: saving a job with an unknown skill adds it with no parts; adding a family as a part on the Skill library page is refused.

- [X] T012 [P] [US2] Tests: gate 1 adds an unknown skill with `components=[]` (fake_claude answer without components); no component filling for seeded entries; `update` and `merge` refuse a chain with the rule's message and audit `skill_change_refused`; `composites_for` never expands a part that is a family; an individual skill's `components` match is stored as `direct` with `ai_type` kept, in tests/test_skill_levels.py
- [X] T013 [US2] Gate 1 without parts: remove `new_components` from `_Mapped`, the component sentences from `SYSTEM`, `_needs_components`, the fill branch of `_normalize_fields`/`_ask`/`_apply`; new entries get `components=[]`; update the audit detail text, in app/skill_library.py
- [X] T014 [US2] Make `update` and `merge` validate with `new_problems` before writing; on a problem raise `ValueError(message)` and audit `skill_change_refused` (data-model.md audit actions) in app/skill_library.py
- [X] T015 [US2] Show the refusal message on the Skill library page for save and merge (redirect with the message as notice) in app/main.py (`/recruiter/skills/save`, `/recruiter/skills/merge`, `/recruiter/skills/{key}`)
- [X] T016 [US2] Validate the job-form "Skills as matched" panel edits with `new_problems` on Save; on a problem re-render the form with the message and save nothing, in app/main.py (`save_job` and the panel apply code near `_panel_posted`)
- [X] T017 [US2] `composites_for` returns a part that resolves to a family as a plain name only (FR-016) in app/skill_library.py
- [X] T018 [US2] Matching: prompt says a concrete feature or sub-technology of a skill with no components counts as direct; in `_verify_entry`/`verify_skills` store `components` as `direct` for skills with no effective components, keeping `ai_type`, in app/skill_matching.py
- [X] T019 [US2] In tools/build_skill_seed.py empty the components of every entry that is a part of another family, refuse to write a seed that still fails `check_two_levels`, regenerate app/data/skill_seed.json offline, and test that the shipped seed has no problems (FR-013b) in tests/test_skill_levels.py
- [X] T020 [US2] Wording on the Skill library page: "skill families and their skills", the components help text says parts must be single skills, in app/templates/skills.html
- [X] T021 [P] [US2] Skill-matching eval case: individual skill evidenced by a concept (Apex triggers for Salesforce Apex) is `direct`, never `components`, in evals/datasets/skill_matching/ (added in T038)

**Checkpoint**: US2 works alone (spec SC-003 for new entries).

## Phase 5: User Story 3 - Each resume line counts once (P2)

**Goal**: a family whose parts are listed separately is narrowed (or dropped); one quote credits one job skill; the recruiter sees it and can undo it.
**Independent test**: a job requiring Salesforce, Salesforce Apex and Salesforce Flow credits an Apex-only line to Salesforce Apex and not to Salesforce; the form explains it; "Count all its parts anyway" restores the family and is audited.

- [X] T022 [P] [US3] Tests: `effective_job_skills` narrows across lists, drops a fully covered family, respects `Job.whole_skills`, is deterministic; verified family quotes equal to a part's quotes are discarded with `counted for <part>`; scoring of the same stored matches is unchanged on re-score; keyword path uses the effective lists, in tests/test_double_count.py
- [X] T023 [US3] Implement `effective_job_skills(db, job)` per contracts/library-rules.md, using data-model.md `Job.whole_skills`, in app/skill_library.py
- [X] T024 [US3] Use the effective lists and narrowed components in `match_application`, `_job_block`, `keyword_match` and `verify_skills` (replace `_kinds(job)` with the effective kinds), and record `match_data.narrowed`, in app/skill_matching.py
- [X] T025 [US3] One line, one skill: after verification, for each narrowed family drop quotes equal (via `_norm`) to a kept quote of a separately listed part, reason `counted for <part name>`; type falls to `inferred` or `none`, in app/skill_matching.py
- [X] T026 [US3] "Skills as matched": show narrowed and dropped families in plain words with a "Count all its parts anyway" checkbox (`whole_skills`) per narrowed family, in app/templates/job_form.html and `_skill_panel`/`_job_form_values` in app/main.py
- [X] T027 [US3] Save `Job.whole_skills` (data-model.md `Job.whole_skills`) from the form, keep only keys still in the job's lists, and audit `job_whole_skill_kept` when it changes, in app/main.py (`save_job`)
- [X] T028 [US3] Candidate page score explanation: show `counted for <part>` discard reasons and the narrowing note from `match_data.narrowed`, in app/templates/application/_overview.html
- [X] T029 [P] [US3] Skill-matching eval case: job lists Salesforce plus Salesforce Apex; an Apex-only resume credits Apex once, in evals/datasets/skill_matching/ (added in T038)

**Checkpoint**: US3 works alone (spec SC-004, SC-005).

## Phase 6: User Story 4 - Owner-reviewed library clean-up (P2)

**Goal**: a page lists rule-breaking entries with proposed fixes; nothing changes until approved; decisions are audited; approvals re-score affected open jobs.
**Independent test**: on demo data the page lists Cloud (chain via GCP) and job-made entries with AI parts; nothing changed; approving one changes only that entry, audits it and re-scores its open jobs; a stale approval is refused.

- [X] T030 [P] [US4] Tests: proposals for a chain (inner entry becomes individual, outer keeps it as a part) and for invented parts (`reviewed=False` with parts → individual); jobs listed; GET changes nothing; approve applies one change, audits `skill_cleanup_approved`, schedules re-scores of open jobs using it; reject audits `skill_cleanup_rejected` and the entry stays listed as rejected; a rejected proposal can be approved later; stale proposal refused, in tests/test_skill_cleanup.py
- [X] T031 [US4] Implement `cleanup_proposals(db)` and `apply_cleanup(db, key, problem, actor)` per research.md R7 and data-model.md (Clean-up proposal), validating the result with `new_problems`, in app/skill_library.py
- [X] T032 [US4] Routes `GET /recruiter/skills/cleanup`, `POST /recruiter/skills/cleanup/approve`, `POST /recruiter/skills/cleanup/reject` per contracts/routes.md, declared before the catch-all `/recruiter/skills/{key:path}`; approval re-scores affected open jobs in the background like the Re-score button, in app/main.py
- [X] T033 [US4] New page app/templates/skills_cleanup.html (shared stylesheet, plain language: problem, proposed fix, jobs using it, Approve / Reject, rejected marker, empty state) and the "Library clean-up (N to review)" link in app/templates/skills.html

**Checkpoint**: US4 works alone (spec SC-003 after approval).

## Phase 7: Polish & cross-cutting

- [X] T034 Add notes pointing to spec 013 in specs/001-resume-integrity-screening/spec.md (overlap scenario) and specs/012-semantic-skill-matching/spec.md (new skills get suggested components; two levels) (FR-018)
- [X] T035 Update existing tests that expect overlap findings or AI-proposed components (grep `overlap`, `new_components`, `components proposed` in tests/), and refresh tests/data/processing_baseline.json only if the snapshot test shows overlap-driven differences, documenting each change
- [X] T036 Run `python -m evals cases check` and the full `pytest`; fix failures
- [ ] T037 Run the app on demo data and walk quickstart.md steps 2-6 in the browser; record results (partly: on a copy of the database, steps 4 and 5 seen in the browser; steps 4 and 6 covered by web tests; steps 2 and 3 need the live AI re-score and were not run)

## Dependencies

- Phase 1 → Phase 2 → US2, US3, US4. US1 needs only Phase 1 (T002) and can run first (MVP).
- US3 depends on US2's T017-T018 (effective components build on the flattened library and the direct relabel).
- US4 depends on T003 (validator) and T013 (no invented parts going forward).
- Polish after all stories.

## Parallel opportunities

- T004, T005, T006 (test files) in parallel once T003 exists.
- T011, T021, T029 (eval cases) in parallel with code tasks.
- US1 (timeline, pipeline) and US2 (skill_library) touch different files and can proceed side by side.

## Implementation strategy

1. MVP: Phase 1 + US1, so the wrong rejections stop and are withdrawn.
2. US2 (no new chains or invented parts), then US3 (no double counting), then US4 (clean up what exists).
3. Polish: spec notes, tests, evals, browser walkthrough.

## Phase 8: Convergence

- [X] T038 Add skill-matching eval cases for a family listed with one of its skills (one line counts once; a concept counts for its single skill) per SC-004, SC-006 (partial; completes T021 and T029)
