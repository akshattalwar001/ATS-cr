# Implementation Plan: Upload Resumes for a Job

**Branch**: `010-upload-resumes-for-job` | **Date**: 2026-12-22 | **Spec**: [spec.md](./spec.md)

## Summary

A new **Upload resumes** panel sits next to **Fetch email resumes** on the dashboard and on each open job's recruiter page (with that job already chosen). The recruiter picks one open job, picks a folder (sub-folders included) or one or more files in the browser, ticks the consent confirmation and starts.

The request is checked before anything is stored (job open, 1–200 files after hidden files, confirmation ticked). Each file is then sorted in the request itself:
- wrong type → `unsupported file type`, too big → `too large`; neither is stored;
- accepted files are written to `uploads/` under a random name, because the browser upload ends with the request.

A tracked run of a new kind, `upload`, is created and the recruiter lands on the existing run page. In the background each staged file is read, its email found, duplicates checked and, for a new one, a candidate and application are created and handed to `pipeline.process_application`, exactly like the mailbox. Files with no email address and duplicates are deleted from `uploads/`. One file failing never stops the rest.

Accepted types are PDF, DOCX, TXT and JPEG. JPEG text is read on the server by local OCR (`app/ocr.py`); the parser and integrity screening learn to read `.jpg/.jpeg` through it, so the pipeline itself is unchanged.

New code lives in a small pure-ish module `app/bulk_upload.py` (no network) so it is unit-tested offline. The run page, summary line and audit reuse the mailbox run machinery with upload-specific labels.

## Technical Context

**Language/Version**: Python 3.11+

**Primary Dependencies**: FastAPI (multipart `UploadFile` lists via `python-multipart`, already installed), Jinja2, SQLAlchemy. **New:** a local OCR engine (RapidOCR on ONNX Runtime, pip-installable, no keys, models bundled) for JPEG text, used only through `app/ocr.py`.

**Storage**: SQLite or Postgres. Two new columns via `_ensure_schema`: `applications.uploaded_by`, `candidates.consent_basis`. Run details go into the existing `processing_runs` JSON columns with `kind="upload"`.

**Testing**: pytest, offline. Uploads are posted with FastAPI's `TestClient` (multipart, several files with relative paths). Scoring AI calls are stubbed as today.

**Target Platform**: Server-rendered web app.

**Project Type**: Web service with server-rendered pages.

**Performance Goals**: The start request returns in under 5 seconds for 50 files (it only checks and writes files). Processing speed per resume is the pipeline's, unchanged.

**Constraints**:
- No client-side framework. Folder picking uses the standard `<input type="file" webkitdirectory multiple>`; a second input allows picking files. A few lines of inline script only show the picked count.
- No network call in the new modules; the pipeline's AI calls see only masked text, as today. OCR runs locally and lazily (the first JPEG loads the engine).
- JPEG is accepted by uploads only (`bulk_upload.ALLOWED_EXT`); the careers form and mailbox keep their own lists.
- The upload never emails anyone.

**Scale/Scope**: At most 200 files × 5 MB per upload. A typical upload is 5–50 resumes.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design.*

| Principle | Check | Result |
|---|---|---|
| I. Masked Data Only | Text reaches scoring and AI only through `process_application`, which masks it. The new module reads text locally only to find the email and name, as email intake already does. JPEG text comes from local OCR; the image never leaves the server (FR-005a). | Pass |
| II. Automated Decisions Limited | No new `status` setter. Screening and shortlisting run unchanged inside the pipeline (FR-008). | Pass |
| III. Explainable, Safe Scoring | Uploads go through `pipeline.process_application` like the careers form and mailbox. Near-empty text with an email still enters and routes to review. | Pass. Wording: the "Every route into scoring" list should name recruiter upload (PATCH, docs phase). |
| IV. Third-Party Failures Never Block | No new third-party call. OCR is local; if it is missing or fails, that file is `error` and the upload continues. Tests stub `app/ocr.py`. Run updates stay display-only and swallow errors; one failing file is recorded as `error` and the loop continues. | Pass |
| V. Resume-Blind Interviews | Not touched. | Pass |
| VI. Every Action Audited | `run_started` (upload, job, file count), `upload_finished` (counts) and `ingested` (job, `source=upload`) per application. No file names or text in the log. | Pass |
| Data protection: consent | The constitution names two consent bases: careers-form consent and mailbox implied consent. A recruiter upload is a third: the recruiter's confirmation, recorded per candidate (`consent_basis`) with the uploader on the application. | Pass after amendment 3.2.0 (approved by the project owner at plan review, 2026-12-22). |
| Data protection: storage | Files stored only in `uploads/` (already git-ignored), deleted with the application; skipped files are never stored or deleted at once. | Pass |

## Project Structure

### Documentation (this feature)

```text
specs/010-upload-resumes-for-job/
├── spec.md
├── plan.md              # this file
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── upload.md
└── checklists/
    └── requirements.md
```

### Source Code (repository root)

```text
app/
├── bulk_upload.py         # NEW: sort_files() (type/size/hidden), stage(), ingest_file() → result dict
├── ocr.py                 # NEW: image_text(path) — the only module that imports the OCR engine (lazy)
├── parser.py              # extract_text(): .jpg/.jpeg → ocr.image_text
├── screening/document.py  # inspect(): images return OCR text with no hidden-text findings
├── runs.py                # start_upload(), run_upload(); upload labels/reasons; summary_line() for kind=upload;
│                          #   current_run() limited to mailbox runs
├── main.py                # POST /recruiter/upload-resumes; dashboard + job page context; _ensure_schema lines
├── models.py              # Application.uploaded_by, Candidate.consent_basis
├── templates/
│   ├── dashboard.html     # Upload resumes panel next to the fetch panel
│   ├── candidates.html    # same panel on an open job's recruiter page, job fixed
│   ├── _upload_panel.html # NEW: the shared panel
│   ├── run_body.html      # file path column for upload runs
│   └── application.html   # "Uploaded by recruiter: <email>"; resume view serves image/jpeg
└── static/style.css       # minor panel styles (bump ?v= in _head.html)

tests/
└── test_bulk_upload.py    # NEW: unit + route tests, offline (OCR stubbed)
requirements.txt           # + RapidOCR / ONNX Runtime
```

**Structure Decision**: Single web project, as today. One new module keeps file sorting and ingestion apart from the web layer, like `email_intake.ingest_message`.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| Constitution amendment (consent basis) | The spec adds a route where the candidate did not send the resume themselves; the constitution must name the basis it relies on. | Treating uploads as implied consent like email was offered in Clarify and rejected by the user. |
