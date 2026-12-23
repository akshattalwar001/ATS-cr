# Quickstart: Checking the Redesign

**Use a throwaway database.** `python seed.py` wipes the database and the uploads folder it is pointed at, and starting the app on real data can trigger the pending paid re-score. Set `DATABASE_URL` and `UPLOAD_DIR` to a temporary folder, `ANTHROPIC_API_KEY` to empty, and `ATS_FAIRNESS_RESCORE`, `ATS_MATCHING_ROLLOUT` and `ATS_RESUME_ON_STARTUP` to `0`, before seeding or starting.

## Automated

```powershell
pytest
pytest tests/test_design.py
```

Expected: everything passes, offline.

## In the browser, at 1440 by 900

1. **Dashboard**: figures in one even group, all numbers; job table visible; demo reset at the bottom.
2. **Job 1**: one filter bar; at least 7 candidates visible. Pick a skill, apply, switch tab: the filter stays.
3. **An automatically shortlisted candidate**: score, skills, experience and the full decision panel visible without scrolling. Open Resume and scroll: the panel stays. Overturn, then check the audit log shows the same entry as before.
4. **An automatically rejected candidate**: notice says it was automatic and why, with Confirm and Overturn together.

## At 375 pixels

1. **Careers**: open a role and apply with a test resume. Nothing scrolls sideways.
2. **Workspace**: the menu button opens every destination and Sign out, also with scripting off.
3. **Interview room**: notice, a question and the finished step.

## Every page

At 375, 768, 1024 and 1440 pixels: no sideways scrolling, no contrast or missing-name problems, focus always visible with Tab. Compare with [contracts/ui-contract.md](./contracts/ui-contract.md) and the checklist in the design guide.
