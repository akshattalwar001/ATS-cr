# Quickstart: Fetch Email Resumes by Job (spec 009)

## Offline tests (no keys needed)

```powershell
pytest tests/test_job_match.py tests/test_email_intake.py tests/test_runs.py tests/test_app.py
pytest
```

Expected results:
- **Close matching:**
  - "ML Engg application" → Machine Learning Engineer
  - "Fullstack dev resume" → Full Stack Developer
  - "Data Scientst" → Data Scientist, over Data Engineer
  - "AI intern" → AI/ML Intern
- **Today's exact matches** still land on the same job.
- **Filtered poll on a stubbed mailbox:**
  - Other-job emails are not downloaded or marked read.
  - The count stops ingestion at the limit.
  - Duplicates don't count toward the limit.
  - Reading continues past the first page until the limit is met or 500 emails are read.
- **Route:** a bad `job` or `limit` redirects with `fetch_error` and makes no Graph call.

## In the app

1. `uvicorn app.main:app --reload`, then sign in as `recruiter@example.com`.
2. On Jobs, click **Fetch email resumes**. A panel opens with a job list (open jobs plus "All open jobs") and a count of 10.
3. Pick a job and click **Start fetch**. The run page names the job and limit. The summary says how many emails were left for other jobs or at the limit.
4. Open a candidate created by a close match. The page shows "Matched by close subject: …".
5. Open the Audit log. `run_started` shows `job=<id> limit=<n>`.

Without Graph configured, step 3 shows the usual "Could not reach the mailbox" failure; use the tests for the matching behaviour.
