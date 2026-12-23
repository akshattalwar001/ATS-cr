# Implementation Plan: Screening Stops Rejecting Normal Careers

**Branch**: `016-fair-auto-rejection` | **Date**: 2026-12-23 | **Spec**: [spec.md](./spec.md)

## Summary

One small pure rule decides whether a finding is **serious** (may reject) or a **note to check**, from what the finding already stores (its kind and evidence). The rejection rule uses serious findings only, and only when the application's job has the new `auto_reject` setting on (off by default). A one-time correction at startup withdraws waiting rejections that no serious finding supports. The checks themselves do not change.

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: FastAPI, SQLAlchemy, Jinja2 (no new dependency)

**Storage**: SQLite by default, Postgres supported. One new column, `jobs.auto_reject`

**Testing**: pytest, offline

**Target Platform**: single server process (uvicorn)

**Project Type**: server-rendered web application

**Performance Goals**: the correction is one query and one transaction; no noticeable delay to startup

**Constraints**: no AI calls, no contact with candidates, decisions made or confirmed by a person untouched

**Scale/Scope**: about 131 stored applications, 21 waiting rejections on 2026-12-23

## Constitution Check

| Principle | Result |
|---|---|
| I. Masked text only | Pass. No new text reaches any AI. |
| II. Automated decisions limited, rule-based, overturnable | Pass. Screening may still only set `rejected`, from factual findings, and does so less often. Withdrawals are audited. Automatic shortlisting stays blocked by any finding. Confirmed and human decisions are untouched. |
| III. Deterministic, explainable scoring | Pass. Scoring does not change. The correction reuses `scoring.decide` on the stored score. |
| Near-empty resumes go to a person | Pass. The hidden-text exception stays, and now also needs the job's setting. |
| Feature workflow, offline tests, audit | Pass. |

No amendment is needed. Re-checked after design: still passes.

## Design

1. **Serious or note** (`app/screening/base.py`): `is_serious(kind, evidence)`. `hidden_text` and `duplicate` are serious; `shared_contact` only for `field == "email"`; `skill_history` only for `type == "tool_age"`; everything else, including anything unknown, is a note. `Finding.serious` and `ScreeningFinding.serious` are read-only properties over it, so stored findings get the right label with no data change (FR-015). `factual` keeps its meaning: found by code, not by AI.
2. **Rejection rule** (`app/screening/__init__.py`): `apply_rejection_rule` takes the serious kinds and does nothing when `app.job.auto_reject` is off. The audit detail names serious findings only. `_mirror` applies the same rule to the other application, using that application's own job (FR-007).
3. **Withdrawal on re-score**: a waiting rejection is withdrawn when no serious finding remains or the job's setting is off, with the reason in the audit entry (FR-009). A mirror finding from another application never withdraws anything.
4. **One-time correction** (`app/pipeline.py`, `correct_unfair_rejections()`): called from the startup hook before unfinished runs resume. One transaction holds every withdrawal and the marker `auto_reject_correction`, so an interrupted run leaves nothing half done. The suggestion becomes `decide(score, knocked_out, job)`, or `review` with no score or near-empty text.
5. **Setting**: `Job.auto_reject` (default false), a tick box on the job form, kept through Fill the form and the refused-save path. A change is audited as `job_auto_reject_changed`.
6. **Screens**: each finding is labelled "Serious" or "Note to check"; the decision panel shows "A person needs to decide" for a serious finding on an undecided application; the rejection banner and the waiting list count serious findings only; the check descriptions say what can reject.
7. **Evaluation bench**: its jobs turn `auto_reject` on, so the screening set still measures false rejections.

## Project Structure

### Documentation (this feature)

```text
specs/016-fair-auto-rejection/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md
├── contracts/screens-and-audit.md
├── checklists/
└── tasks.md
```

### Source Code (repository root)

```text
app/screening/base.py, app/screening/__init__.py    # the rule, withdrawal, summary
app/models.py                                       # Job.auto_reject, ScreeningFinding.serious
app/pipeline.py                                     # one-time correction
app/main.py                                         # column, startup hook, job form routes
app/templates/job_form.html, screening_queue.html
app/templates/application/_decision.html, _macros.html, _overview.html
evals/sets/_resume.py                               # bench jobs allow rejection
tests/test_auto_reject.py                           # new
tests/test_screening_*.py and other tests that relied on the old rule
```

**Structure Decision**: extend the existing screening package; no new module.
