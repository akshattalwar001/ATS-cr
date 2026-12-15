---

description: "Tasks for Resume Integrity Screening"
---

# Tasks: Resume Integrity Screening

**Input**: Design documents from `specs/001-resume-integrity-screening/`

**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md),
[data-model.md](./data-model.md), [contracts/](./contracts/), [quickstart.md](./quickstart.md)

**Tests**: Included. The constitution's Development Workflow requires new behaviour to be covered
by offline pytest tests, and the plan names the test files. Tests use generated fixture files
(reportlab PDFs, python-docx DOCX) and stub every network call.

**Organization**: Tasks are grouped by user story. Priority order is US1 and US5 (both P1, shipped
together as the MVP), then US2 and US3 (P2), then US4 (P3).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story from spec.md (US1–US5)

---

## Phase 1: Setup

**Purpose**: Package skeleton and shared helpers

- [X] T001 Create the `app/screening/` package: empty `__init__.py`, `timeline.py`, `skill_history.py`, `tool_years.py`, `document.py`, `duplicates.py`, `plausibility.py` and `notice.py`, per the plan.md Project Structure
- [X] T002 [P] Create `tests/screening_fixtures.py` with helpers that build test resumes: plain text with given roles and dates, a reportlab PDF with optional white, tiny or off-page text, and a python-docx DOCX with optional hidden, white or tiny runs

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Data model, the screening entry point with the rejection rule, and pipeline wiring. Every story depends on these.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T003 Add the `ScreeningFinding` model in `app/models.py` with the fields in data-model.md `ScreeningFinding.*`:
  - `ScreeningFinding.kind`: enum of 6 values
  - `ScreeningFinding.state`: `open` or `checked`
  - `ScreeningFinding.related_application_id`: nullable, `ondelete SET NULL`
  - `ScreeningFinding.summary`: str(300)
  - `ScreeningFinding.fingerprint`: str(64)
  - `ScreeningFinding.application_id`: required foreign key to applications.id, deleted with its application (data-model.md)
  - `ScreeningFinding.factual`: true for every kind except `plausibility`; saved from `Finding.factual` when findings are stored (data-model.md)
  - Add the relationship `Application.findings` with `cascade="all, delete-orphan"`.
- [X] T004 Add the new `Application` columns in `app/models.py`, per data-model.md:
  - `Application.decision_source`, `Application.rejection_state`, `Application.auto_rejected_at`
  - `Application.rejection_reviewed_by`, `Application.rejection_reviewed_at`
  - `Application.screening_locked`, `Application.notice_sent_at`, `Application.notice_mode`
  - `Application.screened_at`, `Application.screening_status`, `Application.doc_meta`
  - `Application.shingles`, `Application.person_key` (indexed)
- [X] T005 Add one `ALTER TABLE applications ADD COLUMN ...` line per T004 column to `_ensure_schema` in `app/main.py`, with defaults matching data-model.md. `screening_findings` is created by `create_all`.
- [X] T006 Move `_outbox_dir()` and `deliver()` from `app/interview/invite.py` into a new `app/mailer.py`. Make `deliver` take a `kind` label for the outbox filename, re-export it from `invite.py`, and keep `INVITE_SEND` as the one switch (research R9).
- [X] T007 Define the `Finding` and `ScreeningResult` dataclasses and `run_screening(db, app, text, masked)` in `app/screening/__init__.py`, per contracts/screening.md:
  - It calls the check functions (stubs returning `[]` until the story phases fill them in).
  - It replaces findings following the data-model.md "Finding lifecycle", matching kept checked findings on `ScreeningFinding.fingerprint`, and saving each `Finding.factual` to `ScreeningFinding.factual`.
  - It sets `Application.screened_at`, `Application.screening_status` and `Application.person_key` (normalised email, research R6).
  - It applies the research R8 rejection rule in order:
    1. `Application.decided_by_human` → findings only;
    2. `Application.screening_locked` → findings only;
    3. word count < `MIN_WORDS` → `screening_status="skipped"`, findings only;
    4. any finding with `factual=True` → `status="rejected"`, `auto_status="reject"`, `decision_source="screening"`, `rejection_state="awaiting_confirmation"`, `auto_rejected_at`, and audit `screening_rejected`.
  - It audits `screening_run` on every run, with detail `status=<screening_status> findings=<count> factual=<count>`.
  - It does not commit.
- [X] T008 Call `run_screening` from `process_application` in `app/pipeline.py` after scoring and before the review, inside its own `try`. On an exception, set `Application.screening_status="error"`, add audit `screening_error`, and keep the scoring results. Commit once at the end.
- [X] T009 Make `decide_application` in `app/main.py` set `Application.decision_source="recruiter"`. When `Application.rejection_state` is `awaiting_confirmation` and the new status is not `rejected`, also set `rejection_state="overturned"` and `screening_locked=True` (contracts/routes.md "Changed routes").
- [X] T010 [P] Write `tests/test_screening_flow.py` foundation tests with stubbed checks returning one factual finding:
  - the application is rejected with `decision_source="screening"` and an audit row;
  - no change when `decided_by_human` or `screening_locked` is set, or for near-empty text;
  - a check that raises gives `screening_status="error"` and keeps the score;
  - findings are deleted with the application;
  - every run writes one `screening_run` audit row, including runs that find nothing.

**Checkpoint**: Screening runs on every application, and the rejection rule and its guards are tested.

---

## Phase 3: User Story 1 - Timeline and skill-history checks (Priority: P1) 🎯 MVP

**Goal**: Find overlapping full-time roles, title regressions and jumps, and skill years that exceed the tool's age or the candidate's dated roles.

**Independent Test**: A seeded resume with a 7-month full-time overlap and "8 years of Kubernetes" produces both findings with dates. A clean resume and a contract-overlap resume produce none (spec US1).

### Tests for User Story 1

- [X] T011 [P] [US1] Write `tests/test_screening_timeline.py`:
  - month and year range parsing;
  - an overlap over 1 month is flagged;
  - overlaps with part-time, contract or intern markers are not flagged;
  - year-only overlaps are not flagged;
  - a 2-rank regression and a 3-rank jump within 12 months are flagged, single-rank moves are not;
  - a skill claim above release age + 1 is flagged, a tool not in the table is ignored;
  - stated experience above role span + 2 years is flagged;
  - missing dates produce no finding (scenarios 1.1–1.4).

### Implementation for User Story 1

- [X] T012 [P] [US1] Fill the `TOOL_RELEASE_YEAR` table in `app/screening/tool_years.py`, keyed by canonical names in `parser.SKILL_ALIASES` and excluding broad skills and umbrella terms (research R4).
- [X] T013 [US1] Implement `find_issues(text, today)` in `app/screening/timeline.py`:
  - role extraction from date-range lines, including month formats;
  - the overlap rule with the part-time marker list;
  - the title rank table with regression (≥2 drop) and jump (≥3 rise, <12 months) (research R5).
  - Emit `Finding(kind="timeline")` with the data-model.md `ScreeningFinding.evidence` timeline shape and a neutral `ScreeningFinding.summary`.
- [X] T014 [US1] Implement `find_issues(text, today)` in `app/screening/skill_history.py`:
  - "N years of/with X" claims checked against `TOOL_RELEASE_YEAR` (N > age + 1);
  - stated experience checked against the merged role span (> 2 years), reusing the timeline role parser.
  - Emit `Finding(kind="skill_history")` with the data-model.md `ScreeningFinding.evidence` skill_history shape.
- [X] T015 [US1] Wire `timeline.find_issues` and `skill_history.find_issues` into `run_screening` in `app/screening/__init__.py`, and add a US1 end-to-end case to `tests/test_screening_flow.py`: a resume posted through the careers form is rejected automatically with timeline findings.

**Checkpoint**: Timeline and skill-history findings are created and reject automatically; visible once US5 lands.

---

## Phase 4: User Story 5 - Recruiter verification checklist and decision review (Priority: P1) 🎯 MVP

**Goal**: The "Items to verify" panel, marking findings as checked, the automated-rejection banner, confirm or overturn, the candidate notice, the confirmation queue, and the careers wording.

**Independent Test**: Open a candidate with findings, mark one as checked with a note, and reload: it persists and is audited. Confirm an automated rejection: a notice appears in `outbox/` with no findings or scores. Overturn another: no notice, and re-scoring does not reject it again (spec US5, quickstart §2).

### Tests for User Story 5

- [X] T016 [P] [US5] Add route tests to `tests/test_screening_flow.py` for every route in contracts/routes.md:
  - check finding: note persists, audit `finding_checked`;
  - confirm: `rejection_state="confirmed"`, notice file in a temporary `OUTBOX_DIR`, audits `screening_confirmed` and `rejection_notice`; a second confirm is a 409 with no second notice;
  - overturn: status set, `screening_locked`, no notice; a re-score does not reject again;
  - resend only after a failed notice;
  - a 409 for confirm or overturn when the application is not an automated rejection;
  - the queue page lists only `awaiting_confirmation`;
  - candidate pages never show findings (FR-015);
  - the notice body contains no score, finding summary or resume text.

### Implementation for User Story 5

- [X] T017 [P] [US5] Implement `build_rejection_notice(app)` in `app/screening/notice.py`. It returns `(subject, body)` per the contracts/routes.md "Rejection notice email" table, with no findings, scores or resume text.
- [X] T018 [US5] Add `POST /recruiter/findings/{finding_id}/check` to `app/main.py`. It sets `ScreeningFinding.state="checked"`, `ScreeningFinding.note`, `ScreeningFinding.checked_by` and `ScreeningFinding.checked_at`, audits `finding_checked`, and redirects to the candidate page.
- [X] T019 [US5] Add `POST /recruiter/applications/{app_id}/screening/confirm` and `.../screening/resend-notice` to `app/main.py`:
  - state checks with 409s per contracts/routes.md;
  - set `Application.rejection_state="confirmed"`, `Application.rejection_reviewed_by` and `Application.rejection_reviewed_at`;
  - deliver through `app/mailer.deliver`, then store `Application.notice_sent_at` and `Application.notice_mode`;
  - with no candidate email, set `notice_mode="failed"`;
  - audit `screening_confirmed` and `rejection_notice`;
  - redirect with `?notice=`.
- [X] T020 [US5] Add `POST /recruiter/applications/{app_id}/screening/overturn` to `app/main.py`:
  - status must be one of `new`, `hold` or `shortlisted` (400 otherwise);
  - set `Application.rejection_state="overturned"`, `Application.screening_locked=True`, `Application.decision_source="recruiter"` and `decided_by_human=True`, plus the reviewer fields;
  - audit `screening_overturned`.
- [X] T021 [US5] Add `GET /recruiter/screening` to `app/main.py` and the new template `app/templates/screening_queue.html`. It lists `Application.rejection_state="awaiting_confirmation"`, newest first, with job, candidate, finding count and kinds, and audits `screening_queue_viewed`.
- [X] T022 [US5] Extend `app/templates/application.html` and its route in `app/main.py`:
  - the "Items to verify" panel: kind label, summary, evidence, state, a mark-checked form with a note, a link to the related application, and "Nothing needs verifying" when there are no findings;
  - "Plausibility review unavailable" when `Application.screening_status="partial"`;
  - `Application.doc_meta` shown as information;
  - the automated-rejection banner with the Confirm and Overturn forms and the notice result;
  - the message "Document checks do not apply" for `.txt`/`.md` resumes (spec US2 scenario 3);
  - the audit entry `findings_viewed`.
- [X] T023 [US5] Add the "N automated rejections awaiting confirmation" link to `app/templates/dashboard.html` and its route in `app/main.py`, shown only when N > 0.
- [X] T024 [US5] Replace the "People read every one and make every decision" line in `app/templates/careers.html`, and add the matching sentence to the consent text in `app/templates/job.html`, per research R10. Mark the wording as pending legal review in a template comment.
- [X] T025 [US5] If the panel or banner needs new styles, add them to `app/static/style.css` and bump `?v=` in `app/templates/_head.html`.

**Checkpoint**: MVP complete. Timeline and skill-history findings reject automatically, and recruiters review, confirm or overturn them with notices and audit.

---

## Phase 5: User Story 2 - Hidden-text and document checks (Priority: P2)

**Goal**: Detect white, tiny and off-page text in PDF and DOCX files, keep it out of scoring, and record file details.

**Independent Test**: A PDF with white-on-white skill keywords gets a hidden-text finding quoting them and scores the same as the clean version. A `.txt` resume says document checks do not apply (spec US2).

### Tests for User Story 2

- [X] T026 [P] [US2] Write `tests/test_screening_document.py` using the T002 fixtures:
  - white, near-white grey, CMYK-white, sub-2pt and off-page PDF text are found;
  - DOCX hidden-flag, white and tiny runs are found;
  - hidden text under 3 words is ignored;
  - `visible_text` excludes hidden text;
  - a resume with hidden skills gets the same `rule_score` as without them (SC-003);
  - `.txt` returns empty hidden text and metadata;
  - metadata fields are read.

### Implementation for User Story 2

- [X] T027 [US2] Implement `inspect(path)` and `visible_text(path)` in `app/screening/document.py` with pdfplumber and python-docx, per research R1 and R2. Hidden runs of 3 or more words become `Finding(kind="hidden_text")` with the data-model.md `ScreeningFinding.evidence` hidden_text shape, and `meta` fills `Application.doc_meta`.
- [X] T028 [US2] Change `extract_text` in `app/parser.py` to return `document.visible_text(path)` for `.pdf` and `.docx` (FR-005). Keep the `.txt`/`.md` behaviour, and check that existing parser and pipeline tests still pass.
- [X] T029 [US2] Wire `document.inspect` into `run_screening` in `app/screening/__init__.py`: store `Application.doc_meta` and add the hidden-text findings. Add a careers-form end-to-end case to `tests/test_screening_flow.py`.

**Checkpoint**: Hidden keyword stuffing is caught, cannot raise scores, and rejects automatically.

---

## Phase 6: User Story 3 - Duplicate and shared-detail checks across applicants (Priority: P2)

**Goal**: Link near-identical work histories and shared phone numbers or emails between different people.

**Independent Test**: Two paraphrased resumes from different emails are linked to each other. The same person applying to two jobs is not flagged. Two unrelated resumes are not flagged (spec US3).

### Tests for User Story 3

- [X] T030 [P] [US3] Write `tests/test_screening_duplicates.py`:
  - shingle hashing is deterministic and capped at 2,000;
  - a paraphrased pair at ≥ 0.50 similarity with ≥ 40 shared shingles is linked both ways;
  - an unrelated pair with a shared skill list is not flagged;
  - the same `person_key` (including `+tag` and case variants) is never flagged;
  - the same phone under different emails is flagged on both;
  - the same email under non-overlapping names is flagged;
  - mirror findings carry `related_application_id`;
  - the earlier application in a duplicate or shared-contact pair is also rejected automatically, unless a recruiter has decided on it, overturned an earlier rejection, or its text is near-empty.
  - Include a small seeded set measuring SC-002: ≥ 90% of duplicate pairs found, ≤ 5% of unrelated pairs flagged.

### Implementation for User Story 3

- [X] T031 [US3] Implement `shingle_hashes(masked)` and `find(db, app, hashes)` in `app/screening/duplicates.py`, per research R3. Store `Application.shingles`, compare only applications with a different `Application.person_key`, and create `Finding(kind="duplicate")` on both sides with `ScreeningFinding.related_application_id` and the data-model.md duplicate evidence shape.
- [X] T032 [US3] Implement `shared_contacts(db, app)` in `app/screening/duplicates.py`, per research R6: phone normalised to its last 10 digits, email under non-overlapping name tokens. Create mirrored `Finding(kind="shared_contact")` with the data-model.md shared_contact evidence shape and no raw value.
- [X] T033 [US3] Wire `duplicates.find` and `duplicates.shared_contacts` into `run_screening` in `app/screening/__init__.py`. When a mirror finding is added to the other application, apply the research R8 rejection rule to that application too. If it is not `decided_by_human`, not `screening_locked` and not near-empty, set it to `rejected` / `awaiting_confirmation` with `decision_source="screening"` and audit `screening_rejected` for it. Overturning one application does not overturn the other.

**Checkpoint**: Resume farms and shared contact details are detected across the applicant pool.

---

## Phase 7: User Story 4 - Plausibility review of claimed results (Priority: P3)

**Goal**: AI notes on out-of-scale claims from masked text. They never reject.

**Independent Test**: With a stubbed AI response, a junior resume claiming company-wide revenue ownership gets a plausibility note and is **not** rejected for it. With the AI call raising, the other checks complete and the page shows "Plausibility review unavailable" (spec US4).

### Tests for User Story 4

- [X] T034 [P] [US4] Write plausibility tests in `tests/test_screening_flow.py`:
  - the stub receives text equal to `mask_identity()` output (Principle I);
  - notes are stored with `factual=False`;
  - an application with only plausibility notes is not rejected and its `auto_status` is unchanged;
  - a raising stub gives `screening_status="partial"` and factual findings still stored;
  - with no `GROQ_API_KEY`, `[]` is returned.

### Implementation for User Story 4

- [X] T035 [US4] Implement `plausibility_notes(masked, job_title)` in `app/screening/plausibility.py`, following the `app/review.py` Groq pattern (model setting, 20-second timeout, 429/5xx retries), per research R7. Return up to 3 `Finding(kind="plausibility", factual=False)` with the data-model.md plausibility evidence shape, and `[]` on any failure.
- [X] T036 [US4] Wire `plausibility_notes` into `run_screening` in `app/screening/__init__.py`, passing only `masked`. Set `Application.screening_status="partial"` when it fails while a key is configured.

**Checkpoint**: All five stories are functional.

---

## Phase 8: Polish & Cross-Cutting Concerns

- [X] T037 [P] Update `CLAUDE.md`:
  - the hiring workflow step for screening after scoring;
  - an Architecture entry for `app/screening/` and `app/mailer.py`;
  - the new routes;
  - `INVITE_SEND` described as covering all candidate emails;
  - the data model.
- [X] T038 [P] Update `README.md` and `.env.example` to describe screening, the confirmation queue, and `INVITE_SEND` for rejection notices.
- [X] T039 [P] Extend `seed.py` with a few demo applications that trigger each finding type, plus genuine resumes with contract overlaps, career breaks and year-only dates, for quickstart §2 and §3.
- [X] T040 Run the SC-008 false-positive check from quickstart.md §3 on the seeded genuine resumes. If more than 2% are auto-rejected, tune the constants in `app/screening/timeline.py`, `document.py` and `duplicates.py` and record the change in research.md.
- [X] T041 Run the full offline suite (`.venv\Scripts\python.exe -m pytest -q`) and the manual quickstart.md §2 walkthrough in the browser.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: none.
- **Foundational (Phase 2)**: after Setup. Blocks all stories.
- **US1 (Phase 3)** and **US5 (Phase 4)**: after Foundational. US5's route tests can use stubbed findings, so they can run in parallel with US1.
- **US2, US3, US4 (Phases 5–7)**: after Foundational. Each is independent of the others. They rely on US5 only for display; their tests work without it.
- **Polish (Phase 8)**: after the stories being shipped.

### Within Phases

- T003 → T004 → T005: all in `app/models.py` and `app/main.py`, so sequential.
- T007 → T008 → T010.
- Each story: write its tests first and see them fail, then implement, then wire into `run_screening`.
- Files edited by several stories, so their tasks are never [P] with each other: `app/screening/__init__.py` (T015, T029, T033, T036) and `app/main.py` (T018–T023).

### Parallel Opportunities

- T002 can run alongside T001.
- T010, T011, T016, T026, T030 and T034 are separate test files or separate sections written ahead of implementation.
- T012 (tool table) and T017 (notice text) can run alongside the other work in their phases.
- After Foundational, US1, US2, US3 and US4's check modules (`timeline.py`, `skill_history.py`, `document.py`, `duplicates.py`, `plausibility.py`) can be built in parallel. Only their wiring tasks touch the shared `__init__.py`.
- T037, T038 and T039 can run in parallel.

---

## Parallel Example: After Foundational

```text
Task: "T013 [US1] timeline.find_issues in app/screening/timeline.py"
Task: "T027 [US2] document.inspect / visible_text in app/screening/document.py"
Task: "T031 [US3] duplicates.find in app/screening/duplicates.py"
Task: "T035 [US4] plausibility_notes in app/screening/plausibility.py"
# then wire each into app/screening/__init__.py one at a time (T015, T029, T033, T036)
```

---

## Implementation Strategy

### MVP (US1 + US5)

1. Phases 1–2.
2. Phase 3 (US1) and Phase 4 (US5).
3. **Stop and validate**: quickstart §2 steps 3–8 with a timeline-overlap resume. Run the SC-008 check on genuine resumes before switching the rejection on in any real use.

### Incremental Delivery

1. MVP: timeline and skill-history checks with recruiter review.
2. Add US2 (hidden text). It also protects scoring, so it is a good second increment.
3. Add US3 (duplicates and shared contact).
4. Add US4 (plausibility notes).
5. Polish, then legal review of the careers wording and notice before release.

---

## Notes

- Every task keeps the constitution v2.0.0 guarantees: masked text only for AI; only screening auto-rejects, always overturnable; near-empty is never rejected; outside failures never block; everything is audited.
- New columns need `_ensure_schema` lines (T005); there is no migration tool.
- Commit after each phase checkpoint.
- `tests/conftest.py` is a justified helper outside the task list: it clears AI keys so the suite stays offline (T046).

## Phase 9: Convergence

- [X] T042 Resolve the mostly-hidden-text gap: `run_screening` skips the rejection rule when visible text is under `MIN_WORDS`, so a resume whose content is almost all hidden keywords (a `hidden_text` finding) is never rejected. Either add a narrow exception for `hidden_text` in `apply_rejection_rule` or record the exemption in spec.md edge cases and the constitution invariant; add a test in `tests/test_screening_document.py` per FR-004 and FR-011a (partial)
- [X] T043 Add a timing test that screening plus scoring of one application finishes well inside the 1-minute target, in `tests/test_screening_flow.py`, per SC-005 (missing)
- [X] T044 Add tests for the "must not" requirements in `tests/test_screening_flow.py`: no fraud score or "AI-written" field on `Application`, `ScreeningFinding` or the candidate page, and no stylometric code path, per FR-011 and FR-012 (missing)
- [X] T045 Make the `screening_rejected` audit detail carry the findings behind the rejection (kind plus a short summary per factual finding), not just the kinds, in `app/screening/__init__.py`, per FR-011b (partial)
- [X] T046 Review `tests/conftest.py`, which was added to keep tests offline but is not named in any task: add it to Phase 1 or Polish notes in tasks.md as a justified helper, per plan: offline tests (unrequested)
