# Resume integrity screening

Loaded when working under this folder. Project-wide invariants stay in the root CLAUDE.md.

## Resume integrity screening (`app/screening/`)

Runs inside `pipeline.process_application` after scoring, in a savepoint, so a failure sets `screening_status="error"` and never blocks the score.

- **Serious or note** (specs/016, `is_serious` in `base.py`, computed from the stored kind and evidence): only hidden text, a near-copy of another person's application, one email under different names, and more years with a tool than it has existed are serious. Title drops and jumps, total years and a shared phone are notes to check and never reject, alone or together. Any finding still blocks automatic shortlisting. `factual` only means "found by code, not AI".
- **Job setting:** `Job.auto_reject`, default off. Each application follows its own job, including the other side of a duplicate. Changes are audited as `job_auto_reject_changed` and take effect when an application is next processed or re-scored.
- **Factual checks:** `timeline` (title regressions and jumps between roles that follow one another; overlapping roles are never a finding, specs/013), `skill_history` (years claimed with a tool older than that, or total years above the dated span), `document` (hidden text in PDF/DOCX: white, tiny or off-page), `duplicates` (near-identical wording to another person's application, or a phone or email shared by different people).
- **Plausibility notes** (`plausibility.py`, Claude, masked text only) are `factual=False`. They are prompts for a person and never reject. When Claude is down the run is `partial`.
- `extract_text` returns only the visible text of a PDF or DOCX, so hidden keywords never reach scoring.
- **Rejection rule** (`apply_rejection_rule` in `__init__.py`): needs a serious finding and the job's setting on; skipped when a person already decided, when the application is `screening_locked` (a recruiter overturned it), or when the text is near-empty (unless the finding is hidden text). Otherwise it sets `status="rejected"`, `decision_source="screening"`, `rejection_state="awaiting_confirmation"` and audits `screening_rejected`. A duplicate or shared-contact match is also stored on the other application (a mirror finding), which follows the same rule. A rescore withdraws an unconfirmed rejection when no serious finding remains or the job's setting is off.
- **One-time correction** (`pipeline.correct_unfair_rejections`, at startup, audited as `auto_reject_correction`): waiting rejections with no serious finding return to undecided. Stored data only, no AI, one transaction.
- **Recruiter review:** the candidate page shows an automated-rejection banner and an "Items to verify" panel. `POST .../screening/confirm` emails the candidate the notice (through `mailer.deliver`; it names automated screening and how to ask for review, and never findings or scores). `.../resend-notice` retries a failed send. `.../screening/overturn` sets a status of new, hold or shortlisted and locks screening. `POST /recruiter/findings/{id}/check` marks an item checked. `/recruiter/screening` lists rejections awaiting confirmation.
- Findings are deleted with their application. Candidates never see findings.
