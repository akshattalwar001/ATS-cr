# Quickstart: checking the feature

1. `pytest tests/test_auto_reject.py`, then the full suite.
2. Work on a copy of the database: set `DATABASE_URL` to the copy, with `ATS_RESUME_ON_STARTUP=0`, `ATS_MATCHING_ROLLOUT=0`, `ATS_FAIRNESS_RESCORE=0` and an empty `ANTHROPIC_API_KEY`.
3. Start the app. Expect one `auto_reject_correction` entry on `/recruiter/audit`, and a shorter list on `/recruiter/screening` holding serious findings only.
4. Start it again: no second entry.
5. Open a job: "Reject automatically" is unticked. Upload a resume with hidden text: not rejected, "A person needs to decide".
6. Tick the setting, save, re-score: the same resume is rejected and waits for confirmation.
7. Untick, save, re-score: the rejection is withdrawn, with the reason in the audit trail.
