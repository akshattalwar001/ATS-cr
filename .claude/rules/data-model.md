---
paths:
  - "app/models.py"
  - "app/main.py"
  - "app/db.py"
---

# Data model (`app/models.py`)

- **`Recruiter`:** `session_version` is stored in the login cookie; `current_user` checks that the login exists and the version matches, so deleting a recruiter or resetting the password (`create_recruiter.py`) ends their sessions.
- **`Job`:** all scoring configuration, with skill lists stored as JSON, plus `interview_difficulty` for AI interviews. `auto_shortlist` is off by default and only acts while the fairness lock is open. `auto_reject` (default off) allows integrity screening to reject for this job (specs/016).
- **`Candidate`:** `consent_basis` is `careers_form`, `email_implied` or `recruiter_upload` (empty for older rows); a reused candidate keeps the basis it was created with. `consider_other_roles` (+ `_at`): optional careers-form consent to be considered for other roles (specs/012); the latest application decides.
- **`CompositeSkill`:** the shared skill library (specs/012).
- **`Application`:** `auto_status` is the machine suggestion and `status` is the decision, kept separate on purpose. Email intake sets `job_match` (`exact` or `close`) and `match_subject`; the candidate page shows "Matched by close subject" for close matches. A recruiter upload sets `uploaded_by`. `processing_state` (`""`, `running`, `done`) tracks the processing run (specs/011). `match_data` holds the stored skill matches, roles, outcomes and signals (specs/012; `None` = scored before it). `Job.threshold_review_due` shows the threshold-review notice after go-live. `status` is set by a recruiter, by integrity screening when it rejects automatically, or by automatic shortlisting when it shortlists (each recorded as automated, overturnable by a recruiter).
- **`InterviewSession` / `InterviewTurn`:** interview state; deleted along with their application.
- **`AuditLog`:** append-only.
- **`AICall`:** one AI call (step, outcome, duration); no prompt or resume text. Pruned after 180 days at startup. Written only by `ai_calls.record()`.

There is no migrations framework. `_ensure_schema` in `main.py` runs best-effort `ALTER TABLE ... ADD COLUMN` on startup, so add a line there for every new column.
