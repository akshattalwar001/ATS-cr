# Research: Upload Resumes for a Job

## R1. Picking a folder in the browser

- **Decision**: `<input type="file" name="files" webkitdirectory multiple>` for a folder and a second `<input type="file" name="files" multiple accept=".pdf,.docx,.txt">` for files. Both post to the same form field.
- **Rationale**: `webkitdirectory` is supported by Chrome, Edge, Firefox and Safari and needs no script. With it, browsers send each file's path inside the folder as the multipart file name (for example `Fair/Sub/ana.pdf`), which gives the sub-folder path for the progress page and the hidden-file check.
- **Alternatives**: drag-and-drop with the File System Access API (needs a client-side script and is not in Firefox); zip upload (one more step for the recruiter).

## R2. When to store the files

- **Decision**: Read and sort every file inside the request. Write accepted files to `uploads/<uuid><ext>` before returning; the background run works from those paths.
- **Rationale**: FastAPI closes `UploadFile` objects when the request ends, so a background task cannot read them. Unsupported and too-large files are never written.
- **Alternatives**: keep bytes in memory for the background task (up to 1 GB in memory); process synchronously (the recruiter waits minutes).

## R3. Finding the candidate's email and name

- **Decision**: `parser.extract_text` then the first `parser.EMAIL_RE` match is the email. The name is the first short text line without an email (the rule `email_intake._candidate_name` already uses), else the file name without its extension. The email is lower-cased and stripped before the duplicate check.
- **Rationale**: Same rules as email intake, no new heuristics; the parser is already offline and tested.
- **Alternatives**: AI extraction (sends unmasked text to a third party, breaks Principle I).

## R4. Duplicate rule

- **Decision**: Reuse the candidate with the same email; `duplicate` when that candidate already has an application for the job. Same as the careers form and mailbox. Two copies of one file in one upload resolve to the same email, so the second is a duplicate.
- **Rationale**: Clarify Q2: resumes without an email are skipped, so email is always available.

## R5. Run kind and concurrency

- **Decision**: `ProcessingRun(kind="upload")`. `runs.current_run()` becomes limited to `kind="mailbox"`, so a running mailbox fetch never swallows an upload and vice versa. Several uploads may run at once; each processes its files one by one.
- **Rationale**: Uploads are explicit batches, not a shared mailbox where a second fetch would double-read mail.
- **Alternatives**: one upload at a time (forces recruiters to wait for no correctness gain).

## R6. Hidden files

- **Decision**: A file is hidden when any segment of its path starts with `.` (covers `.DS_Store`, `.git/…`) or the name is `Thumbs.db` / `desktop.ini`. Hidden files are dropped before counting and not listed.
- **Rationale**: FR-004; system files are noise, not unsupported resumes.

## R8. Reading text from JPEG resumes

- **Decision**: Local OCR with RapidOCR (ONNX Runtime), wrapped in `app/ocr.py` with one function `image_text(path) -> str`, imported lazily. Lines are joined top to bottom. Any import or recognition failure raises `OcrError`, which `ingest_file` turns into an `error` row ("Could not read text from the image").
- **Rationale**: The user chose local OCR at plan review. Pip-installable with bundled models, so no system program to install and no keys. Nothing leaves the server, so Principle I holds. One thin module keeps the heavy dependency out of tests (stubbed) and out of every other import path.
- **Alternatives**: Tesseract (needs a separate system install on every machine); AI vision (sends the unmasked image to a third party, breaks Principle I); OCR for scanned PDFs (out of scope per spec).
- **Pipeline effect**: `parser.extract_text` gains a `.jpg/.jpeg` branch so `process_application` scores JPEG resumes unchanged; `screening.document.inspect` returns the OCR text with no findings for images. The resume view route serves `image/jpeg`.

## R7. Consent record

- **Decision**: New `Candidate.consent_basis` (`careers_form`, `email_implied`, `recruiter_upload`; empty for old rows). New candidates from an upload get `consent=True`, `consent_basis="recruiter_upload"`; `Application.uploaded_by` holds the recruiter's login. An existing candidate keeps their earlier basis. The careers form and email intake start filling their own basis too (one line each).
- **Rationale**: FR-015/FR-016 and Clarify Q1. Recording the basis per candidate makes each route's legal ground visible.
