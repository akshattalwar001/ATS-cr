---
paths:
  - "app/bulk_upload.py"
  - "app/ocr.py"
  - "app/runs.py"
---

# Recruiter upload (`app/bulk_upload.py`, `app/ocr.py`, specs/010)

- The route checks everything before storing (open job, 1–200 non-hidden files, confirmation); a refusal redirects with `upload_error=<no_open_jobs|job_closed|no_files|too_many|no_confirm>` (to `/recruiter` or, with `back=job`, the job page) and is not audited.
- `sort_files()` drops hidden files and sets `unsupported` / `too_large` / `error` (empty) without storing; `stage()` writes the rest to `uploads/` in the request (the browser upload ends with it). `runs.start_upload()` creates a `ProcessingRun(kind="upload")`; `runs.run_upload()` calls `ingest_file()` per file in the background.
- `ingest_file()` reads the text locally (`parser.extract_text`), takes the first email (lower-cased), reuses a candidate by email or creates one (`consent_basis="recruiter_upload"`), refuses a second application for the same job (`duplicate`), sets `Application.uploaded_by`, and calls `process_application`. Files ending as `duplicate`, `no_email` or `error` are deleted at once. One failing file never stops the run.
- Uploads and mailbox fetches never block each other: `runs.current_run()` looks at mailbox runs only. SQLite waits up to 30 s for the writer (`app/db.py`).
- `app/ocr.py` is the only module that imports the OCR engine (RapidOCR, local, bundled models, lazy, cached per file). `parser.extract_text` and `screening.document.inspect` read `.jpg/.jpeg` through it (no hidden-text findings for images). Failure or a missing engine raises `OcrError` → that file is `error` "Could not read text from the image". Tests stub `ocr.image_text`. JPEG is accepted by uploads only.
- Audit: `run_started` (`upload job=<id> files=<n>`), `ingested` (`job=<id> source=upload`), `upload_finished` (counts), `upload_failed`. No file names, emails or text.
- Never emails the candidate. The candidate page shows "Uploaded by recruiter: <login>" and shows JPEGs as an image.
