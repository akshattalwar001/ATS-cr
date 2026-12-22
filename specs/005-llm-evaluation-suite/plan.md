# Implementation Plan: LLM Evaluation Suite

**Branch**: `005-llm-evaluation-suite` | **Date**: 2026-12-22 | **Spec**: [spec.md](./spec.md)

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

Add an on-demand evaluation harness (`python -m evals`) that runs synthetic golden cases through the
product's real AI code paths and reports quality, consistency and fairness against targets and a stored
baseline. Expected outcomes come from how each synthetic case is built; there is no human or expert
labelling in this version (user change, 2026-12-22), so AI judge results are reported as unverified and
never decide pass or fail, backed by a self-check on control cases. The product gains one telemetry table
(`ai_call`) and a recruiter quality view built from it and the existing audit log. No new dependencies;
the offline `pytest` suite is unchanged. Delivery order follows the spec's priorities: harness core,
reports and baselines, judge self-check and the interview grader first (P1); review, second-opinion
score and fairness next (P2); screening and the quality view last (P3).

## Technical Context

**Language/Version**: Python 3.11+ (same as the app)

**Primary Dependencies**: existing only: FastAPI, SQLAlchemy 2.0, Jinja2, httpx, anthropic, CrewAI +
litellm (interview agents). No evaluation framework (research R2).

**Storage**: product: one new SQLite/Postgres table `ai_call`. Evaluation: JSON/JSONL/CSV files under
`evals/`; runs use a temporary SQLite database (research R4).

**Testing**: `pytest`, offline, for the harness logic, `ai_calls.record` and the quality view. Live
evaluation runs are not tests.

**Target Platform**: developer machine (Windows/PowerShell in practice) for evaluations; the existing
FastAPI server for the quality view.

**Project Type**: web application (server-rendered) plus a command-line tool in the same repository.

**Performance Goals**: a full run of any single set in under 30 minutes at `EVAL_CONCURRENCY=3`
(SC-001); the quality view renders in under 1 second for 90 days of data at demo scale.

**Constraints**: synthetic data only; every AI input masked; no writes to the product database during
evaluation; spend limit per run (default USD 5); no human labelling in this version.

**Scale/Scope**: about 20 questions × 4 answer kinds for the grader, 50 resumes for review and
second-opinion score, at least 100 fairness pairs (4 cue types × 25), at least 200 screening resumes, 3
judges × 20+ control cases. Seven evaluation sets.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | How the design keeps it |
|---|---|---|
| I. Masked data only | Pass | Synthetic resumes go through `mask_identity` before any AI call, exactly as in the product (R3). Judges see only masked text or AI outputs. The fairness set additionally measures masking leaks (FR-019). |
| II. Automated decisions limited and overturnable | Pass | Evaluation drives the pipeline only inside a temporary database (R4); no real application, decision or audit row is touched. The quality view only reads. No new automated decision. |
| III. Explainable, safe scoring | Pass | Rule score, weights and thresholds are unchanged. Evaluation measures, it does not tune. |
| IV. Third-party failures never block | Pass | `ai_calls.record` never raises and leaves every caller's return value unchanged; recording happens after the product's existing retries. |
| V. Consistent, resume-blind interviews | Pass | The grader set calls Evaluation and Overall with exactly the inputs the engine passes (no posting, no resume). Question checks call Preparation/Follow-up with the posting and masked context, as the engine does. |
| VI. Every action audited | Pass | The quality view is audited (`quality_viewed`). `AuditLog` stays append-only; telemetry goes to its own prunable table (R9). Evaluation runs are developer actions on synthetic data in a throwaway database, not product actions, so they are not audited. |
| Data protection | Pass | No personal data in `evals/`; real-data guard on load (R6); reports git-ignored, baselines and datasets committed. |
| Development workflow | Pass | `pytest` stays offline (`testpaths = tests`); new tests stub models. `ai_call` is a new table (created by `create_all`). The quality page uses the shared stylesheet; bump `?v=` if CSS changes. `.env.example` documents the new `EVAL_*` variables. |

**Gate result**: pass, no violations. **Post-design re-check** (after Phase 1): pass; the data model and
contracts add no AI input, decision path or audit change beyond those listed.

## Project Structure

### Documentation (this feature)

```text
specs/005-llm-evaluation-suite/
├── plan.md              # This file
├── research.md          # Phase 0 decisions R1–R15
├── data-model.md        # ai_call table and evaluation file formats
├── quickstart.md        # End-to-end validation guide
├── contracts/
│   ├── cli.md           # python -m evals commands, exit codes, environment
│   └── quality-view.md  # /recruiter/quality and ai_calls.record
├── checklists/
│   └── requirements.md  # Spec quality checklist
└── tasks.md             # Phase 2 output (/speckit-tasks, not created here)
```

### Source Code (repository root)

```text
app/
├── ai_calls.py                 # NEW: record(step, outcome, duration_ms, application_id)
├── models.py                   # + AICall
├── main.py                     # + /recruiter/quality route, ai_call pruning at startup
├── llm.py, review.py           # + ai_calls.record (return values unchanged)
├── screening/plausibility.py   # + ai_calls.record
├── interview/engine.py         # + ai_calls.record in _run_* wrappers
└── templates/
    ├── quality.html            # NEW
    └── dashboard.html          # + link to the quality view

evals/                          # NEW package, not collected by pytest
├── __main__.py                 # CLI: run, baseline, cases, judges
├── isolation.py                # temp DB and upload folder before importing app
├── runner.py                   # estimate, spend limit, concurrency, report assembly
├── metrics.py                  # agreement, kappa, spearman, wilson, impact ratio, precision/recall
├── datasets.py                 # load/validate cases, real-data guard, disputes
├── fingerprint.py              # prompt and judge fingerprints
├── report.py                   # JSON + Markdown report, baseline comparison
├── judges.py                   # judge calls, self-check on control cases
├── sets/
│   ├── interview_grader.py
│   ├── interview_questions.py
│   ├── interview_report.py
│   ├── review.py
│   ├── llm_score.py
│   ├── fairness.py
│   └── screening.py
├── datasets/<set>/{meta.json,cases.jsonl}
├── datasets/build_resumes.py    # synthetic resume builder (review, llm_score)
├── datasets/fairness/build.py   # fairness pair generator
├── datasets/screening/build.py  # planted-problem generator
├── judges/{review_support,question_on_posting,report_support}.md
├── controls/<judge>.jsonl
├── baselines/
├── prices.json
└── reports/                    # git-ignored

tests/
├── test_evals_metrics.py       # NEW
├── test_evals_datasets.py      # NEW: real-data guard, CSV round trip, disputed cases
├── test_evals_report.py        # NEW: status rules, baseline comparison, regressions
├── test_evals_runner.py        # NEW: temp DB isolation, estimate/spend limit, stubbed sets
├── test_evals_judges.py        # NEW: self-check, staleness, unverified flag
├── test_evals_interview_sets.py, test_evals_review_sets.py, test_evals_fairness.py, test_evals_screening.py  # NEW: per-set logic with models stubbed
├── test_ai_calls.py            # NEW: outcomes recorded, never raises, no content stored
└── test_quality_view.py        # NEW: counts, thresholds, audit, no PII
```

**Structure Decision**: single repository; the app stays in `app/`, the harness is a sibling `evals/`
package that imports `app` (after redirecting the database) so it exercises the real code. Synthetic
resume builders are reused from `tests/resume_fixtures.py` and `tests/screening_fixtures.py`.

## Delivery order

1. **Core (P1)**: `evals/metrics.py`, `datasets.py` (guard, disputes), `fingerprint.py`, `report.py`
   (status, baseline), `runner.py` (temp DB, estimate, spend limit), CLI. Offline tests.
2. **Judges (P1)**: `judges.py`, three judge prompts, control cases, self-check, status.
3. **Interview grader (P1)**: grader dataset (20 questions × strong/partial/wrong/padded), consistency,
   tier monotonicity; then question and report sets.
4. **Review and second-opinion score (P2)**.
5. **Fairness (P2)**: pair generator, masking leak check, impact ratios.
6. **Screening (P3)**: planted-problem generator using existing fixtures.
7. **Telemetry and quality view (P3)**: `ai_call`, `ai_calls.record` hooks, `/recruiter/quality`.
   Independent of steps 1–6; can be built in parallel.
8. **Docs**: `CLAUDE.md` (commands, architecture, `ai_call`), `.env.example` (`EVAL_*`), `.gitignore`
   (`evals/reports/`).

## Risks

- **No human labels**: the bench measures behaviour against design, not agreement with experts; judge
  results cannot be confirmed and so never decide. The case format accepts expert labels later (R5).
- **Cost and rate limits**: the Groq free tier may make full runs slow; mitigated by `--sample`,
  the estimate and spend limit, and concurrency control (R11, R14).
- **Small samples**: rates swing with few cases; Wilson intervals and a "within noise" flag (R13).
- **Masking leaks found by fairness**: expected to surface; fixes belong in `mask_identity` under a
  separate change, reviewed against Principle I.

## Complexity Tracking

No constitution violations; nothing to justify.
