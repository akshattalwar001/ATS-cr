# Quickstart: Validating Resume Integrity Screening

These steps prove the feature end to end once it is implemented. They refer to
[data-model.md](./data-model.md) and the [contracts](./contracts/) instead of repeating them.

## Prerequisites

- Project virtualenv set up (`pip install -r requirements.txt`); no new packages.
- `INVITE_SEND` unset or `0`, so the rejection notice goes to `outbox/` instead of email.
- `GROQ_API_KEY` optional. Without it the plausibility review is skipped and the page says so.

## 1. Automated tests (offline)

```powershell
.venv\Scripts\python.exe -m pytest tests/test_screening_timeline.py tests/test_screening_document.py tests/test_screening_duplicates.py tests/test_screening_flow.py -q
.venv\Scripts\python.exe -m pytest -q
```

Expected: everything passes, and the earlier suite (64 tests) is unchanged.

The new tests cover:

- planted overlaps, skill-year overstatements and hidden text are found;
- clean resumes produce no findings;
- hidden-only skills do not change the score;
- one person applying to two jobs is not flagged;
- rejection, confirm (with the notice in the outbox), overturn, and no re-rejection after rescoring;
- the audit entries.

## 2. Manual run

```powershell
python seed.py
uvicorn app.main:app --reload
```

1. Sign in at `/recruiter` (`recruiter@example.com` / `recruiter123`).
2. On the careers site, apply to an open job with a test PDF containing white-on-white skill
   keywords.
   - **Expected:**
     - the candidate page shows "Rejected automatically by screening, awaiting confirmation";
     - "Items to verify" lists the hidden text;
     - the dashboard shows "1 automated rejection awaiting confirmation".
3. Open `/recruiter/screening`; the application is listed.
4. Click **Confirm**.
   - **Expected:**
     - a notice file appears in `outbox/`; it mentions automated screening and human review, and
       contains no findings or scores;
     - the page shows the notice as written to the outbox;
     - `/recruiter/audit` shows `screening_confirmed` and `rejection_notice`.
5. Apply again from a different email with a resume that has two overlapping full-time roles.
   Click **Overturn** and choose `hold`.
   - **Expected:** the status is hold, no notice is sent, and `screening_overturned` is audited.
6. Click **Re-score all** on that job.
   - **Expected:** the overturned application stays on hold and its findings are refreshed.
7. Mark a finding as checked with a note, then reload.
   - **Expected:** the note persists, and `finding_checked` is audited.
8. Open the careers home page.
   - **Expected:** the wording mentions automated screening with human review. It no longer says
     people make every decision.

## 3. False-positive check (SC-008)

Run the seeded genuine resumes (contract overlaps, career breaks, year-only dates) through the
pipeline. At most 2% are rejected automatically. If more are, tune the constants in research R1,
R3 and R5 before release.
