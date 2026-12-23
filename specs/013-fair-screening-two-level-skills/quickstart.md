# Quickstart: verify spec 013

Prerequisites: venv active, `pip install -r requirements.txt`. Tests are offline.

## Automated

```powershell
pytest tests/test_timeline_overlap.py tests/test_skill_levels.py tests/test_double_count.py tests/test_skill_cleanup.py tests/test_fairness_rescore.py
pytest
python -m evals cases check
```

Expected: all pass; eval cases validate.

## Manual (demo data; the re-score's AI steps need ANTHROPIC_API_KEY)

1. Start the app (`uvicorn app.main:app`). The fairness re-score runs once in the background; the audit log shows `fairness_rescore_job` per job, then `fairness_rescore`.
2. Reject queue: applications that were rejected only for overlapping roles are back to normal scoring, each with `screening_rejection_withdrawn` in the audit log. Recruiter-confirmed rejections are unchanged.
3. New job → paste a posting naming a tool the library does not know → Fill the form: it appears under "Skills as matched" as one skill with no parts.
4. A job listing Salesforce, Salesforce Apex and Salesforce Flow: the panel says Salesforce is counted without Apex and Flow. Tick "Count all its parts anyway", save; the audit log shows `job_whole_skill_kept`.
5. `/recruiter/skills/cleanup`: chains (e.g. Cloud lists GCP) and AI-made parts are listed; nothing has changed. Approve one: only that entry changes, `skill_cleanup_approved` is logged, the affected open jobs re-score.
6. Skill library: add "gcp" as a part of "cloud" again → refused with the rule's message.
