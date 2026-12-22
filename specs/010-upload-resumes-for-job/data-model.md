# Data Model: Upload Resumes for a Job

## Changed entities

### Application (`applications`)

| Field | Type | Default | Meaning |
|---|---|---|---|
| `uploaded_by` | String(255) | `""` | Recruiter login that uploaded the resume. Non-empty means the source is a recruiter upload (FR-015). |

`_ensure_schema`: `ALTER TABLE applications ADD COLUMN uploaded_by VARCHAR(255) DEFAULT ''`.

### Candidate (`candidates`)

| Field | Type | Default | Meaning |
|---|---|---|---|
| `consent_basis` | String(20) | `""` | `careers_form`, `email_implied` or `recruiter_upload`. Empty for candidates created before this feature (FR-016). |

`_ensure_schema`: `ALTER TABLE candidates ADD COLUMN consent_basis VARCHAR(20) DEFAULT ''`.

### ProcessingRun (`processing_runs`), `kind="upload"`

No new columns. JSON contents for an upload run:

- `retrieve`: `{"state": "running|done|failed", "job_id": int, "job_title": str, "files": int, "error": ""}`
- `items`: one per non-hidden file, in upload order:
  `{"message_id": "f<n>", "subject": "<path inside folder, max 120 chars>", "outcome": <outcome>, "application_id": int|None, "reason": str, "note": "no readable text"|None}`
  (`message_id` / `subject` keep the keys the run page already uses.) Staged paths are kept in `items[n]["staged"]` until processed, then removed.
- `tally`: counts by outcome.

## File outcomes (state per item)

```text
waiting ──► processing ──► new
   │             ├──────► duplicate        (file deleted)
   │             ├──────► no_email         (file deleted)
   │             └──────► error            (file deleted unless an application holds it)
   ├─ unsupported (set in the request; never stored)
   └─ too_large   (set in the request; never stored)
```

Labels: `new` "New candidate", `duplicate` "Duplicate", `no_email` "No email address", `unsupported` "Unsupported file type", `too_large` "Too large", `error` "Error".

## Validation rules

- Job: exists and `is_open` (FR-003, FR-017).
- Files: 1–200 after hidden files are dropped (FR-004, FR-007).
- Confirmation checkbox present (FR-016).
- Per file: extension in {.pdf, .docx, .txt, .jpg, .jpeg} (FR-005); size ≤ 5 MB, else `too_large` (FR-006). A 0-byte file is set to `error` with reason "Empty file" in the request and never stored.

## Deletion

Uploaded files sit in `uploads/` and are removed with their application by the existing delete path (FR-019). No new deletion code.
