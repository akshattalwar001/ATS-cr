# Contract: POST /recruiter/jobs/autofill

**Auth**: signed-in recruiter (`current_user`); otherwise the usual login redirect.

**Request** (form, posted by the "Fill the form" button inside the New job form):
- `source_text`: pasted text (required for an attempt)
- every job form field as on `POST /recruiter/jobs/save` (all optional here; `title` not required)
- `job_id` must be 0 or absent; a non-zero `job_id` returns 400 (FR-014)

**Response**: 200 HTML, the New job form (`job_form.html`) with:
- `v`: posted values with AI values merged into empty fields
- `source_text`: echoed back into the paste box
- `autofill`: `{state, filled: [field labels], truncated}` where state is
  - `filled`: note "Filled N fields from your text by AI. Check every field before saving." and filled fields marked
  - `nothing_found`: "No job details were found in the text."
  - `too_short`: "Paste at least 30 words of the job posting or notes."
  - `unavailable`: "Autofill isn't set up (no AI key). Fill the form by hand."
  - `failed`: "Autofill isn't available right now. Fill the form by hand or try again."

Never creates or changes a `Job`. Writes one `AuditLog` row; commits.

# Module contract: app/job_autofill.py

- `available() -> bool`: Groq key present.
- `extract_job_fields(text: str) -> AutofillResult`: never raises; records one `AICall` (`job_autofill`) unless skipped for no key.
- `clean_fields(raw: dict) -> dict`: pure; R4 rules.
- `merge(form: dict, ai: dict) -> tuple[dict, list[str]]`: pure; FR-015 rule.
