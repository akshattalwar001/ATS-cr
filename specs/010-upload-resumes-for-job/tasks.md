# Tasks: Upload Resumes for a Job

**Input**: Design documents from `specs/010-upload-resumes-for-job/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/upload.md, quickstart.md

**Tests**: Included. Project rule (constitution, Development Workflow): every feature ships offline pytest coverage. OCR is stubbed in tests.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: US1 folder upload, US2 single file, US3 per-file results, US4 audit

## Path Conventions

Single web project: `app/`, `app/templates/`, `tests/` at the repository root.

---

## Phase 1: Setup

- [X] T001 Add the local OCR engine (RapidOCR on ONNX Runtime, per research.md R8) to `requirements.txt`, install it in `.venv`, and confirm it imports offline with no keys
- [X] T002 [P] Create `app/ocr.py`: `OcrError`, `image_text(path) -> str` with a lazy import of the engine, lines joined top to bottom, any import or recognition failure raised as `OcrError` (contracts/upload.md `app/ocr.py`)

---

## Phase 2: Foundational (blocking all stories)

- [X] T003 Add `Application.uploaded_by` (data-model.md `Application.uploaded_by`) and `Candidate.consent_basis` (data-model.md `Candidate.consent_basis`) to `app/models.py`, with one `_ensure_schema` line each in `app/main.py`
- [X] T004 [P] Teach `parser.extract_text` in `app/parser.py` to read `.jpg`/`.jpeg` through `ocr.image_text`
- [X] T005 [P] Teach `screening.document.inspect` in `app/screening/document.py` to return the OCR text for `.jpg`/`.jpeg` with no findings (and `visible_text` the same)
- [X] T006 Limit `runs.current_run()` in `app/runs.py` to `kind="mailbox"` so uploads and mailbox fetches never block each other (research.md R5); give SQLite a 30-second busy timeout in `app/db.py` so concurrent runs wait instead of failing with "database is locked" (analyze U1)
- [X] T007 [P] Fill `Candidate.consent_basis` (data-model.md `Candidate.consent_basis`) for new candidates in the careers form (`careers_form`, `app/main.py` apply) and email intake (`email_implied`, `app/email_intake.py` ingest_message)
- [X] T008 [P] Tests in `tests/test_bulk_upload.py`: OCR stub fixture; `extract_text` and `document.inspect` on a `.jpg` use the stub; `OcrError` propagates; schema upgrade adds both columns (extend `tests/test_schema_upgrade.py` if that is where columns are checked)

**Checkpoint**: models, OCR path and run isolation ready.

---

## Phase 3: User Story 1 – Upload a folder of resumes for one job (P1) 🎯 MVP

**Goal**: A recruiter picks an open job and a folder; every resume becomes an application processed by the normal pipeline.

**Independent Test**: Post a folder of 3 readable resumes (with sub-folder paths) for one job; 3 applications exist for that job and each went through `process_application`.

### Tests for User Story 1

- [X] T009 [P] [US1] Unit tests for `bulk_upload.is_hidden` and `sort_files` in `tests/test_bulk_upload.py`: hidden paths (`.DS_Store`, `.git/x`, `Thumbs.db`, `desktop.ini`) dropped and not counted; `.pdf/.docx/.txt/.jpg/.jpeg` → `waiting`; `.png/.xlsx` → `unsupported`; >5 MB → `too_large`; 0 bytes → `error` "Empty file"
- [X] T010 [P] [US1] Unit tests for `bulk_upload.ingest_file` in `tests/test_bulk_upload.py`: new candidate + application with `uploaded_by`, `consent_basis="recruiter_upload"`, `consent=True`; reused candidate by email keeps its basis; duplicate (same email, same job) deletes the staged file; no email → `no_email` and file deleted; JPEG via OCR stub → `new`; `OcrError` → `error` "Could not read text from the image" and file deleted; `process_application` called once per `new`; the same TXT resume ingested by upload and by `email_intake.ingest_message` for the same job gets the same score and `auto_status` (SC-002, analyze C1)
- [X] T011 [P] [US1] Route tests in `tests/test_bulk_upload.py` for `POST /recruiter/upload-resumes`: folder upload with relative paths creates a run and redirects to `/recruiter/runs/{id}`; refusals `no_open_jobs`, `job_closed`, `no_files`, `too_many` (201 non-hidden files), `no_confirm` redirect with the code, store nothing and write no audit entry; `back=job` returns to the job page; login required

### Implementation for User Story 1

- [X] T012 [US1] Create `app/bulk_upload.py`: `ALLOWED_EXT`, `MAX_BYTES`, `MAX_FILES=200`, `is_hidden`, `sort_files`, `stage` (writes `waiting` items to `uploads/<uuid><ext>`), `ingest_file` (extract text, first email lower-cased, name rule from `email_intake._candidate_name` with file-stem fallback, candidate reuse by email, duplicate check, `Application.uploaded_by` per data-model.md, `progress.init`, commit, `on_created`, `process_application`; staged file removed on `duplicate`/`no_email`/`error`) per contracts/upload.md
- [X] T013 [US1] Add `runs.start_upload(db, user, job, items)` and `runs.run_upload(run_id)` in `app/runs.py`: run `kind="upload"`, `retrieve` and `items` shaped as in data-model.md (ProcessingRun, `kind="upload"`); background loop over `waiting` items calls `ingest_file`, updates each item (`processing` → outcome, `application_id`, `reason`, `note`), never stops on one failure, drops `staged` after use and never exposes it through `runs.view()` or the `/status` JSON (analyze I1), sets tally and `done`, or `failed` on a run-level error
- [X] T014 [US1] Add `POST /recruiter/upload-resumes` in `app/main.py`: read every `files` part (name may hold a folder path), validate per contracts/upload.md before storing, `sort_files` → `stage` → `runs.start_upload` → `bg.add_task(runs.run_upload, id)` → 303 to the run page; refusal redirects with `upload_error`; `UPLOAD_ERRORS` messages per spec FR-017
- [X] T015 [US1] Create `app/templates/_upload_panel.html` (a `<details>` panel like the fetch panel: job select or fixed job, folder input with `webkitdirectory multiple`, files input `multiple accept=".pdf,.docx,.txt,.jpg,.jpeg"`, confirmation checkbox with draft wording, Start upload, error notice) and include it in `app/templates/dashboard.html` next to the fetch panel; pass `upload_error` message and open jobs from the `dashboard` route in `app/main.py`
- [X] T016 [US1] Include the panel with the job fixed on the open job's recruiter page `app/templates/candidates.html` (`back=job`), reading `upload_error` in `job_candidates` in `app/main.py`; not shown for closed jobs
- [X] T017 [P] [US1] Minimal panel styles in `app/static/style.css` and bump `?v=` in `app/templates/_head.html`

**Checkpoint**: folder upload works end to end and is testable on its own.

---

## Phase 4: User Story 2 – Upload a single resume (P1)

**Goal**: The same panel accepts one file (or several picked files) instead of a folder.

**Independent Test**: Post one PDF for a job; one application is created and processed. Post one `.png`; the run shows it as unsupported and nothing is stored.

- [X] T018 [P] [US2] Route tests in `tests/test_bulk_upload.py`: single PDF → one `new`; single `.png` → run with one `unsupported` row and no file in `uploads/`; single JPEG with OCR stub → `new`
- [X] T019 [US2] Ensure the files input and the folder input post to the same `files` field and that a single plain file name (no folder) is handled by `sort_files`/`ingest_file` in `app/bulk_upload.py` and `app/templates/_upload_panel.html`; small inline script shows the picked-file count only
- [X] T020 [US2] Serve uploaded JPEGs in the resume view: add `.jpg`/`.jpeg` → `image/jpeg` to `resume_file` in `app/main.py`, and make the candidate page's resume view in `app/templates/application.html` (and `app/resume_format.py` if it renders the file) show the image (FR-005b)

**Checkpoint**: file and folder uploads both work.

---

## Phase 5: User Story 3 – See what happened to each file (P1)

**Goal**: The run page lists every file with its outcome and a summary line.

**Independent Test**: Upload one good resume, one duplicate, one image and one resume with no email; the page shows four rows with the right labels and the FR-013 summary.

- [X] T021 [P] [US3] Tests in `tests/test_bulk_upload.py` (or `tests/test_runs.py`): `runs.view` of an upload run lists every non-hidden file once with labels from data-model.md (File outcomes); `summary_line` for `kind="upload"` matches FR-013 with zero parts left out; a near-empty new application carries the note "no readable text"
- [X] T022 [US3] Add upload labels and reasons to `OUTCOME_LABELS`/`OUTCOME_REASONS` and a `kind="upload"` branch in `summary_line` in `app/runs.py` (FR-011, FR-013); make `view()`'s progress totals use the file count for upload runs
- [X] T023 [US3] Show upload runs in `app/templates/run.html` / `app/templates/run_body.html`: header "Upload resumes: <job>", file path column instead of subject, outcome label, reason, note, candidate link and stages for new applications (FR-010, FR-020)
- [X] T024 [US3] Show "Uploaded by recruiter: <recruiter>" on the candidate page `app/templates/application.html` when `Application.uploaded_by` (data-model.md `Application.uploaded_by`) is set (FR-015)

**Checkpoint**: recruiters can see exactly what each upload did.

---

## Phase 6: User Story 4 – Audit trail for uploads (P2)

**Goal**: Start, each application and finish are audited without file names, emails or text.

**Independent Test**: Run an upload; the audit log has `run_started` (upload, job, files), one `ingested` per new application with `source=upload`, and `upload_finished` with counts; no file name or email appears.

- [X] T025 [P] [US4] Tests in `tests/test_bulk_upload.py`: audit entries and details per contracts/upload.md "Audit entries"; no file names, emails or resume text in any upload audit row; refused requests write nothing
- [X] T026 [US4] Write the audit entries in `app/runs.py` (`run_started` in `start_upload`, `upload_finished` / `upload_failed` in `run_upload`) and `app/bulk_upload.py` (`ingested` with `job=<id> source=upload`, actor = recruiter)

---

## Phase 7: Polish & Cross-Cutting

- [X] T027 [P] Confirm no candidate email or invitation path is reachable from an upload (FR-018), including after an automatic shortlist; add an assertion to `tests/test_bulk_upload.py` that the outbox stays empty
- [X] T028 [P] Confirm deletion of an uploaded application removes its file (FR-019) with a test in `tests/test_bulk_upload.py`
- [X] T029 Run `pytest` (all offline) and the manual steps in `specs/010-upload-resumes-for-job/quickstart.md` with the real OCR engine on one JPEG; time the start request for 50 files (under 5 seconds, SC-004, analyze C2)

---

## Dependencies & Execution Order

### Phase Dependencies

- Setup (T001–T002) → Foundational (T003–T008) → US1 (T009–T017) → US2, US3, US4 → Polish.
- US2, US3 and US4 each need US1's module, route and run code; they do not depend on each other.

### User Story Dependencies

- **US1**: needs Foundational.
- **US2**: needs US1 (same route and panel).
- **US3**: needs US1 (run items exist); T024 needs only T003.
- **US4**: needs US1.

### Within Each User Story

Tests first (they fail), then module → runs → route → templates.

### Parallel Opportunities

- T002 with T001's install; T004, T005, T007, T008 together after T003.
- T009, T010, T011 together; T017 alongside T015/T016.
- After US1: US2, US3 and US4 phases can run side by side (they touch different parts of `runs.py` and templates, so merge carefully).

## Parallel Example: User Story 1

```text
T009 sort_files tests | T010 ingest_file tests | T011 route tests
then T012 → T013 → T014 → T015/T016 (+ T017 in parallel)
```

## Implementation Strategy

### MVP First

Setup + Foundational + US1: a recruiter can upload a folder for a job and every resume is scored. Stop and validate with the US1 independent test.

### Incremental Delivery

US2 (single file, JPEG view) → US3 (per-file results page) → US4 (audit) → Polish. Each adds value without breaking the previous one.

## Notes

- Never send an image or unmasked text to an AI; only `process_application` reaches AI, with masked text.
- Keep `app/ocr.py` the only importer of the OCR engine.
- New columns need `_ensure_schema` lines; CSS changes need a `?v=` bump.

## Phase 8: Convergence

- [X] T030 Show the upload error notice on a job's recruiter page even when the job is closed and the upload panel is hidden, in `app/templates/candidates.html`, per FR-017 (partial)
