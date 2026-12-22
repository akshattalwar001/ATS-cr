# Quickstart: Validating ATS Version 1

Run from the repository root. All automated checks are offline.

## Setup

```powershell
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python seed.py
uvicorn app.main:app --reload
```

Sign in at `http://127.0.0.1:8000/recruiter` with `recruiter@example.com` / `recruiter123` (seed data).

## Automated checks

```powershell
pytest
pytest tests/test_resume_format.py tests/test_profile_tabs.py tests/test_pipeline_progress.py tests/test_verification.py tests/test_proctoring.py
```

Expected: the full suite passes with no network and no keys. The new tests are listed in plan.md. Key assertions:

- `test_resume_format`: for every fixture resume, the normalised non-blank lines of the input equal those of the output; unplaceable lines land in Other.
- `test_profile_tabs`: every tab opens; a clean application shows "ran and found nothing" on each check; an application whose document check failed never shows "passed"; an application without recorded checks shows "not recorded".
- `test_pipeline_progress`: stage states appear in order; a failing check shows `failed` while later stages still complete; a run's tally accounts for every message.
- `test_verification`: questions use only masked snippets; fewer claims means fewer questions with a note; the average score is unchanged by verification results.
- `test_proctoring`: events before consent are dropped; weight and `technical` come from the server; rating thresholds; a waiver gives `unmonitored`; purge deletes rows and files and writes an audit row; proctoring data never changes score, verdict or application status.

## Manual scenario 1: Profile tabs and scorecard (US2, US3)

1. Open a seeded candidate. Expected: header (name, job, score, decision), Overview selected, scorecard with five screening lines and an overall outcome.
2. Open a candidate flagged by timeline. Expected: Timeline tab label shows a count; the tab lists the overlapping roles with dates; marking a finding checked lowers the count and is recorded in the audit page.
3. Open a clean candidate. Expected: every check tab says the check ran and found nothing.
4. Copy a tab URL, open it in a new window. Expected: same tab.

## Manual scenario 2: Formatted resume (US1)

1. Open the Resume tab for PDF, DOCX and TXT candidates. Expected: sections in standard order, most recent job first.
2. Switch to Original. Expected: plain extracted text and the file.
3. Open a scanned or near-empty resume. Expected: a "could not be fully organised" note, no missing text.

## Manual scenario 3: Pipeline view (US7)

Needs the hiring mailbox configured, or use the offline test fixture that feeds `ingest_message` with sample messages.

1. Click **Fetch email resumes** with several messages waiting, including a duplicate and one with no job match. Expected: you land on the run page at once, stages advance in order, the overall bar moves.
2. Leave the page mid-run and come back. Expected: current real progress, not a restart.
3. Make the AI service unavailable (unset its key). Expected: the AI notes stage shows failed, other stages finish, scoring still completes.
4. When finished. Expected: tally (new, duplicate, no job match, no resume, failed) and a candidate list with score and screening outcome, each linking to the profile.
5. Submit an application through the careers form and open its profile quickly. Expected: a pipeline strip showing progress.

## Manual scenario 4: Verification questions (US5)

1. Open a job, set verification questions to 2, create an interview for a candidate with a detailed resume.
2. Complete the interview. Expected: after the skill questions, two verification questions that refer to things on the resume.
3. Open the report. Expected: a Verification section listing each claim, answer summary and result, separate from the job-skill score. The skill score is the same as it would be without them.
4. Try a candidate with a thin resume. Expected: fewer verification questions and a note saying why.

## Manual scenario 5: Proctoring (US4)

Use a desktop browser with a camera and microphone.

1. Open the invitation link. Expected: the monitoring notice is shown and the interview cannot start until it is agreed. Declining shows contact instructions.
2. Run the device check, block the camera, and confirm the instructions appear and a technical event (not misconduct) is recorded.
3. During the interview: switch tabs, paste into the answer box, cover the camera, then have a second person appear, and open the same link in a second window.
4. Open the report. Expected: each action is on the timeline against the right question, with a rating and the weights table. The score and verdict are unchanged and the candidate's status did not change.
5. Waive monitoring on a new interview with a reason. Expected: the report says monitoring was waived and by whom.
6. Set `PROCTORING_RETENTION_DAYS=0`, run the purge, and confirm events and snapshots are gone and an audit row exists.

```powershell
python -m app.interview.proctoring purge
```

## Release checklist

- Legal and data-protection review of the interview and monitoring notices (spec D8).
- Constitution amended (Principle V clarification, `proctoring/` in the do-not-commit list) and `CLAUDE.md` updated together.
- Stylesheet version bumped in `app/templates/_head.html`.
- `.env.example` documents `PROCTORING_RETENTION_DAYS` and any snapshot cap setting.
- `.gitignore` includes `proctoring/`.
