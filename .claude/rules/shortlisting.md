---
paths:
  - "app/shortlisting.py"
  - "app/pipeline.py"
---

# Automatic shortlisting (`app/shortlisting.py`)

Runs in `pipeline.process_application` after screening, in a savepoint, so a failure audits `shortlist_error` and never blocks scoring.

- **Rule:** shortlist when `auto_status == "shortlist"` (the existing `decide()` result: score at or above the job's shortlist threshold, no knockout missed), the text has at least `MIN_WORDS` words, the application has no `ScreeningFinding` of any kind (factual or AI note), `Job.auto_shortlist` is on (off by default), the job does not use the AI second score (`use_llm`), `match_data.method` is `ai`, the fairness lock is open, and no person has decided it or overturned it. Rejection wins because screening runs first and a rejected application is no longer `new`.
- **Fairness lock** (`app/fairness_gate.py`): open only when `app/data/fairness_result.json` says `pass` and its fingerprint matches the scoring in use (the files in `SCORING_FILES`, plus the `skill_match` model and `ATS_MATCH_VOTES`). Read on every check; anything missing or invalid means locked. The file is written by the fairness test (not built yet), so today it is always locked. Any edit to a listed file, a comment included, locks it again. No setting skips the check.
- **Job form:** while locked the switch is off and disabled with the reason; a save that turns it on returns 409, saves nothing and is audited `job_auto_shortlist_refused`. A saved change is audited `job_auto_shortlist_changed`.
- **Tests:** the `open_lock` fixture in `tests/conftest.py` stores a pass and treats matches as AI matches.
- **State:** `decision_source="shortlist"` and `Application.shortlist_state` of `auto`, `confirmed`, `overturned` or `withdrawn`. Audited as `auto_shortlisted` (score and threshold), `shortlist_confirmed`, `shortlist_overturned`, `shortlist_withdrawn`.
- **Recruiter:** the candidate page shows a banner with Confirm and Overturn (`POST .../shortlist/confirm` and `.../shortlist/overturn`; the main decide form does the same). Confirming sets `decided_by_human`, so the system never touches it again. Overturning sets `shortlist_locked`, so it is never shortlisted again.
- **Withdrawal:** an unconfirmed automatic shortlist that stops qualifying on a re-score (higher threshold, new finding, setting off) returns to undecided. Applications scored before this feature are shortlisted only when their job is next re-scored.
- **Tab:** `/recruiter/shortlisted` lists every shortlisted application with a source label and job and "system, not yet confirmed" filters; the dashboard shows the count.
- **Never emails or invites the candidate.** Interview invitations stay manual.
