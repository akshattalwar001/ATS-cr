# Quickstart: Validating Automatic Shortlisting and the Shortlisted Tab

Prerequisites: the project `.venv`, tests offline. Jobs and applications are created by the tests or
by the steps below.

## 1. Automated checks

```powershell
.venv\Scripts\python.exe -m pytest tests/test_shortlisting.py -q
.venv\Scripts\python.exe -m pytest -q
```

Expect every test to pass, including the existing suite.

## 2. Manual check in the browser

1. Start the app (`ats` preview, or `uvicorn app.main:app`) and sign in as a recruiter.
2. Open **Jobs**, create or edit a job and confirm **Shortlist automatically** is ticked.
3. Apply through the careers form (or fetch email) with a resume that has all the required skills and
   enough years. Wait for scoring.
4. Open the **Shortlisted** tab: the candidate is listed with source "System, not confirmed", and
   the dashboard shows the count.
5. Open the candidate: a banner shows score against threshold with **Confirm** and **Overturn**.
6. Confirm one, overturn another to On hold. The confirmed one stays listed as "Person, confirmed";
   the overturned one leaves the tab. Re-score the job: neither changes.
7. Raise the job's shortlist threshold above a still-unconfirmed automatic shortlist and click
   **Re-score all**: it returns to undecided and the audit log shows `shortlist_withdrawn`.
8. Apply with a resume that scores high but has a planted timeline overlap: it is rejected by
   screening, not shortlisted.
9. Open `/recruiter/audit`: the actions appear. Check `outbox/`: no new file was written.

## 3. Rule check (SC-003)

On a seeded set, no application with a finding, a missed knockout or near-empty text is
shortlisted: query `applications` where `decision_source = 'shortlist'` and confirm each has no
`screening_findings` rows.
