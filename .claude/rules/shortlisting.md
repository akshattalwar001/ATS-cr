---
paths:
  - "app/shortlisting.py"
  - "app/pipeline.py"
---

# Automatic shortlisting (`app/shortlisting.py`)

Runs in `pipeline.process_application` after screening, in a savepoint, so a failure audits `shortlist_error` and never blocks scoring.

- **Rule:** shortlist when `auto_status == "shortlist"` (the existing `decide()` result: score at or above the job's shortlist threshold, no knockout missed), the text has at least `MIN_WORDS` words, the application has no `ScreeningFinding` of any kind (factual or AI note), `Job.auto_shortlist` is on, and no person has decided it or overturned it. Rejection wins because screening runs first and a rejected application is no longer `new`.
- **State:** `decision_source="shortlist"` and `Application.shortlist_state` of `auto`, `confirmed`, `overturned` or `withdrawn`. Audited as `auto_shortlisted` (score and threshold), `shortlist_confirmed`, `shortlist_overturned`, `shortlist_withdrawn`.
- **Recruiter:** the candidate page shows a banner with Confirm and Overturn (`POST .../shortlist/confirm` and `.../shortlist/overturn`; the main decide form does the same). Confirming sets `decided_by_human`, so the system never touches it again. Overturning sets `shortlist_locked`, so it is never shortlisted again.
- **Withdrawal:** an unconfirmed automatic shortlist that stops qualifying on a re-score (higher threshold, new finding, setting off) returns to undecided. Applications scored before this feature are shortlisted only when their job is next re-scored.
- **Tab:** `/recruiter/shortlisted` lists every shortlisted application with a source label and job and "system, not yet confirmed" filters; the dashboard shows the count.
- **Never emails or invites the candidate.** Interview invitations stay manual.
