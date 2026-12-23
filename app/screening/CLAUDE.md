# Resume integrity screening

Loaded when working under this folder. Project-wide invariants stay in the root CLAUDE.md.

## Resume integrity screening (`app/screening/`)

Runs inside `pipeline.process_application` after scoring, in a savepoint, so a failure sets `screening_status="error"` and never blocks the score.

- **Factual checks** (any one rejects automatically): `timeline` (title regressions and jumps between roles that follow one another; overlapping roles are never a finding, specs/013), `skill_history` (years claimed with a tool older than that, or total years above the dated span), `document` (hidden text in PDF/DOCX: white, tiny or off-page), `duplicates` (near-identical wording to another person's application, or a phone or email shared by different people).
- **Plausibility notes** (`plausibility.py`, Claude, masked text only) are `factual=False`. They are prompts for a person and never reject. When Claude is down the run is `partial`.
- `extract_text` returns only the visible text of a PDF or DOCX, so hidden keywords never reach scoring.
- **Rejection rule** (`apply_rejection_rule` in `__init__.py`): skipped when a person already decided, when the application is `screening_locked` (a recruiter overturned it), or when the text is near-empty (unless the finding is hidden text). Otherwise it sets `status="rejected"`, `decision_source="screening"`, `rejection_state="awaiting_confirmation"` and audits `screening_rejected`. A duplicate or shared-contact match also rejects the other application (a mirror finding). A rescore that removes the basis withdraws an unconfirmed rejection.
- **Recruiter review:** the candidate page shows an automated-rejection banner and an "Items to verify" panel. `POST .../screening/confirm` emails the candidate the notice (through `mailer.deliver`; it names automated screening and how to ask for review, and never findings or scores). `.../resend-notice` retries a failed send. `.../screening/overturn` sets a status of new, hold or shortlisted and locks screening. `POST /recruiter/findings/{id}/check` marks an item checked. `/recruiter/screening` lists rejections awaiting confirmation.
- Findings are deleted with their application. Candidates never see findings.
