# Tasks

## 1. The lock

- [x] 1.1 Add `app/fairness_gate.py`: read `app/data/fairness_result.json`, work out the scoring fingerprint, and return the
  state, date and reason. Verify with new tests in `tests/test_fairness_gate.py`: missing, failed, damaged, missing or invalid
  field, outdated and matching results, and the same fingerprint for Windows and Linux line endings.
- [x] 1.2 Show with tests that a changed model, vote count or hashed file changes the fingerprint, and that a job limit or
  skill library edit doesn't.
- [x] 1.3 Add a shared test fixture that opens the lock and marks stubbed matches as AI. Verify it writes only to a temporary
  folder.

## 2. The shortlisting rule

- [x] 2.1 Add the lock, AI second score and matching method to `shortlisting.basis()`, and treat an empty setting as off.
  Verify each condition alone blocks a strong candidate, and that all together allow one.
- [x] 2.2 Test through the whole pipeline: locked, result removed while running, AI second score, AI down, confirmed shortlist
  re-scored, unconfirmed shortlist waiting and then withdrawn with its reason recorded.
- [x] 2.3 Use the fixture in existing tests that expect an automatic shortlist, and open the lock in
  `tests/processing_snapshot.py`. Verify no existing assertion or recorded result is changed or removed.

## 3. The job form

- [x] 3.1 Set new jobs to off in `app/models.py`, the form defaults and `_ensure_schema`. Verify with a test for a new job.
- [x] 3.2 Show the switch off and disabled with the reason while locked, on new, edit and Fill the form. Verify the wording for
  each state, and check the page in a browser at desktop width and 375 pixels.
- [x] 3.3 Refuse a request that turns it on while locked, before anything is written, and record it. Verify that no job, skill
  or AI call results, typed values are kept, and a request without a login is sent to the login page.
- [x] 3.4 Record a saved change to the setting. Verify on, off and unchanged.

## 4. Planted instructions

Taken out after evaluator round 3 (owner's decision, 25 December 2026). Moves to US-28.

## 5. Checks and documents

- [x] 5.1 Run the full test suite offline. Verify every test passes.
- [x] 5.2 Update project rule II in `openspec/config.yaml` to version 3.5.0 and the matching invariant in `CLAUDE.md`. Verify
  both say the same thing.
- [x] 5.3 Update `.claude/rules/shortlisting.md`, `scoring-pipeline.md` and `data-model.md`. Verify against the finished code.
- [x] 5.4 Update `docs/backlog.md` and `docs/roadmap.md` (local only).

## Workflow follow-up

- Evaluator rounds are recorded here.
- Evaluator round 1: FAIL (requirements: changed scoring locks it again; planted instructions earn nothing and the rest still counts; rule III).
- Evaluator round 2: FAIL (requirements: planted instructions earn nothing and the rest still counts; rule III).
- Evaluator round 3: FAIL (requirement: planted instructions earn nothing and other sentences still count). Stopped for the owner to decide.
- Evaluator round 4 (extra, approved by the owner): no defect found. Marked FAIL only because confirm and overturn while locked had no test; test added.
- Evaluator round 5 (extra, approved by the owner): PASS.
- Archive after the evaluator passes and nothing is missing.
