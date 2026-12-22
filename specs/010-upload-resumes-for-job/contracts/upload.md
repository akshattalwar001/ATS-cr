# Contract: Upload Resumes

## `POST /recruiter/upload-resumes` (login required)

Form (multipart/form-data):

| Field | Required | Value |
|---|---|---|
| `job` | yes | id of an open job |
| `files` | yes, 1–200 after hidden files | repeated file parts; the part's file name may hold a folder path (`Folder/Sub/a.pdf`) |
| `confirm` | yes | any non-empty value: the recruiter confirms the right to process these resumes |
| `back` | no | `dashboard` (default) or `job`: where a refusal returns |

Responses:

- **303 → `/recruiter/runs/{run_id}`**: run created; background processing started.
- **303 → `/recruiter?upload_error=<code>`** (or `/recruiter/jobs/{job}?upload_error=<code>` when `back=job`): refused before anything is stored, not audited. Codes and messages (FR-017):

| Code | Message |
|---|---|
| `no_open_jobs` | There are no open jobs to upload resumes for. |
| `job_closed` | That job is no longer open. Pick another job. |
| `no_files` | Pick a resume file or a folder of resumes. |
| `too_many` | Upload at most 200 files at a time. |
| `no_confirm` | Confirm you have the right to process these resumes. |

The panel re-opens showing the message.

## Run page `/recruiter/runs/{id}` for `kind="upload"`

Existing page and `/status` JSON. For upload runs:
- header: "Upload resumes: <job title>"; one row per file showing its path, outcome label, reason and (for `new`) the pipeline stages and candidate link;
- summary line (FR-013): `"<Job title>, <n> files: <a> new, <b> duplicate, <f> no email address, <c> unsupported file type, <d> too large, <e> error."` with zero parts left out.

## Audit entries

| action | actor | detail |
|---|---|---|
| `run_started` | recruiter | `upload job=<id> files=<n>` |
| `ingested` | recruiter | `job=<id> source=upload` (no file name, no email) |
| `upload_finished` | recruiter | `<n> files: {counts}` |
| `upload_failed` | recruiter | error text (run-level failure only) |

## `app/bulk_upload.py` (internal)

- `is_hidden(path) -> bool`
- `sort_files(files: list[tuple[str, bytes]]) -> list[dict]`: drops hidden files; returns items with outcome `waiting`, `unsupported`, `too_large` or `error` (empty).
- `ALLOWED_EXT = {".pdf", ".docx", ".txt", ".jpg", ".jpeg"}` (uploads only)
- `stage(items) -> None`: writes `waiting` items to `uploads/`, sets `staged`.
- `ingest_file(db, job, staged_path, display_name, user, run_id=None, on_created=None) -> dict`: returns `{"status": "new"|"duplicate"|"no_email"|"error", ...}`; on `new` calls `process_application`. An `OcrError` becomes `error` with reason "Could not read text from the image".

## `app/ocr.py` (internal)

- `image_text(path) -> str`: local OCR of a JPEG, lines top to bottom. Raises `OcrError` when the engine is missing or recognition fails. The only module that imports the OCR engine; tests stub it.
