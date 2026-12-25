---
paths:
  - "app/models.py"
  - "app/main.py"
  - "app/db.py"
  - "app/schema.py"
  - "app/db_update.py"
  - "app/migrations/**"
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

## Changing the structure

Add a step in `app/migrations/versions/` (next number, `down_revision` = the last one); `tests/test_db_update.py` fails while
the models and the steps differ. `app/migrations/baseline.py` and released steps are frozen. `app/schema.py` says whether a
database is current (the app refuses to start otherwise); `app/db_update.py` backs up, runs, checks and tries steps. On SQLite
every step is one transaction, so a failed step changes nothing. LangGraph's checkpoint tables are its own.

## Database behaviour

`app/db.py`: PostgreSQL connections are checked before use (`pool_pre_ping`); errors never carry values (`hide_parameters`,
and PostgreSQL's own text is cut to its main sentence); null characters are removed at flush. Do not hold a transaction
across an AI call (a database restart would strand the work). Order related rows and lists explicitly: PostgreSQL has no
order of its own. A page during an outage is the static 503 in `main.py`. Limits: `app/textlimits.py`.
