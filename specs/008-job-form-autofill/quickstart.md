# Quickstart: Job Form Autofill

## Offline
```powershell
pytest tests/test_job_autofill.py
pytest
```
Expected: all pass with no keys set.

## Live (needs GROQ_API_KEY in .env)
1. `uvicorn app.main:app --reload`, sign in, open `/recruiter/jobs/new`.
2. Type a title "My title". Paste a real posting (title, location, skills, "5+ years", "Bachelor's degree") and click **Fill the form**.
3. Expect: title still "My title"; location, description, skills, years 5, education "Bachelor's or higher" filled; note "Filled N fields…"; no new job in the Jobs list.
4. Click **Save job**. The job is created with the shown values.
5. `/recruiter/audit` shows a `job_autofill` row with no pasted text; `/recruiter/quality` lists "Job autofill".
6. Paste "hello world" and click Fill: the "at least 30 words" message appears and no AI call is made.
7. Unset GROQ_API_KEY and reload: the autofill card says it's not set up; Save job still works.
8. `/recruiter/jobs/<id>/edit` shows no autofill card.
