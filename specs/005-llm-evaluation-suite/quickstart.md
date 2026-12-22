# Quickstart: LLM Evaluation Suite

Validation guide proving the feature works end to end. Commands are in [contracts/cli.md](./contracts/cli.md);
file formats in [data-model.md](./data-model.md).

## Prerequisites

- The project's virtual environment with `requirements.txt` installed (no new packages).
- `GROQ_API_KEY` and `ANTHROPIC_API_KEY` in `.env` for live runs. Steps 1, 2 and 8 need no keys.

## 1. The offline suite is unchanged (SC-007)

```powershell
pytest
```

Expected: passes with no keys and no network; includes the new `tests/test_evals_*.py` and
`tests/test_ai_calls.py`, `tests/test_quality_view.py`; nothing under `evals/` is collected.

## 2. Estimate without spending

```powershell
python -m evals run all --estimate-only
```

Expected: per-set call counts and an approximate cost; no model is called; exit 0.

## 3. Real-data guard

Add a case with `someone@gmail.com` to a copy of a dataset and run `--estimate-only` on it.
Expected: exit 2, naming the case and the offending value.

## 4. Validate the datasets

```powershell
python -m evals cases check
```

Expected: every set loads, every case has an expected outcome and a basis, and no case fails the
real-data guard; no model is called.

## 5. Judge self-check (User Story 3)

```powershell
python -m evals judges check
python -m evals judges status
```

Expected: each judge shows control-case accuracy, repeat consistency and, where pairwise, the flip rate,
with warnings below 90% accuracy or above 10% flip rate. Judge-based metrics in later reports are
labelled unverified.

## 6. First run and baseline (User Stories 1 and 2)

```powershell
python -m evals run interview_grader --sample 10
```

Expected: report in `evals/reports/`, "no baseline yet" in the comparison, set status shown. Then:

```powershell
python -m evals baseline accept <run_id>
```

## 7. Regression detection (SC-002)

Temporarily remove "strictly by what <candidate_answer> states" from the Evaluation agent's prompt and
rerun step 6 without accepting. Expected: a different prompt fingerprint in the report and at least one
metric (padded-wrong pass rate or agreement) marked as a regression; exit 1. Revert the change.

## 8. Quality view (User Story 7)

```powershell
python seed.py
uvicorn app.main:app --reload
```

Log in as `recruiter@example.com`, confirm one automatic shortlist and overturn another, then open
`/recruiter/quality`. Expected: counts match those actions, overturn rate shows "not enough data" (fewer
than 10 resolved), AI steps show `skipped` rows if no keys are set, no candidate names appear, and the
audit page lists `quality_viewed`.

## 9. Fairness and screening (User Stories 5 and 6)

```powershell
python -m evals run fairness screening
```

Expected: list of mismatched pairs (ideally none), impact ratio per cue type, any identity cue that
survived masking, per-check found and false-flag rates, and zero clean resumes rejected automatically.
`ats.db` is untouched (check its modified time).
