# Data Model: LLM Evaluation Suite

**Feature**: [spec.md](./spec.md) | **Plan**: [plan.md](./plan.md) | **Research**: [research.md](./research.md)

Two kinds of data: **evaluation files** under `evals/` (synthetic, may be committed) and **one new
product table** (`ai_call`) for the quality view. Evaluation never writes to the product database
(research R4).

## Product database

### AICall (new table `ai_call`)

One AI call made by the product. Holds no prompt, response or resume text.

| Field | Type | Rules |
|---|---|---|
| `id` | int, primary key | |
| `at` | datetime (tz) | default now; indexed |
| `step` | string(40) | one of `llm_score`, `review`, `plausibility`, `interview_preparation`, `interview_followup`, `interview_evaluation`, `interview_overall` |
| `outcome` | string(20) | one of `ok`, `failed`, `rate_limited`, `unreadable`, `skipped` |
| `duration_ms` | int | ≥ 0; 0 for `skipped` |
| `application_id` | int, nullable | no foreign key, so deleting an application never fails on telemetry |

- Created by `Base.metadata.create_all` (new table, so no `_ensure_schema` line is needed; one is added
  only if a column is later added to it).
- Retention: rows older than 180 days are deleted at startup. Not part of `AuditLog`, which stays
  append-only.
- Written only through `app/ai_calls.record(...)`, which never raises.

### Existing data read by the quality view (unchanged)

- `AuditLog.action` in: `auto_shortlisted`, `shortlist_confirmed`, `shortlist_overturned`,
  `shortlist_withdrawn`, `screening_rejected`, `screening_confirmed`, `screening_overturned`,
  `screening_rejection_withdrawn`; new action `quality_viewed`.
- `Application.shortlist_state == "auto"` and `Application.rejection_state == "awaiting_confirmation"`
  for "still unconfirmed".

## Evaluation files

```text
evals/
├── datasets/<set>/meta.json       # EvaluationSet metadata
├── datasets/<set>/cases.jsonl     # GoldenCase, one per line
├── judges/<judge>.md              # judge instructions
├── controls/<judge>.jsonl         # JudgeControlCase, one per line
├── baselines/<set>.json           # Baseline (accepted EvaluationRun result for the set)
├── baselines/judges/<judge>.json  # JudgeSelfCheck result
├── prices.json                    # price per million tokens, per model, with a date
└── reports/<run_id>.{json,md}     # EvaluationRun reports (git-ignored)
```

### EvaluationSet (`meta.json`)

| Field | Rules |
|---|---|
| `name` | one of `interview_grader`, `interview_questions`, `interview_report`, `review`, `llm_score`, `fairness`, `screening` |
| `version` | integer, bumped on every case change |
| `description` | plain text |
| `author`, `created_on` | who wrote the cases and when |
| `metrics` | list of `{name, target, direction: "min"/"max", tolerance}`; defaults from the spec's target table |

### GoldenCase (`cases.jsonl`)

Common fields:

| Field | Rules |
|---|---|
| `id` | unique within the set, stable across versions |
| `input` | set-specific object (below); synthetic only, passes the real-data guard |
| `expected` | list of Expected; today exactly one, with `source: "construction"` |
| `basis` | plain text: how the expected outcome follows from the way the case was built |
| `disputed` | `null` or `{reason, by, on}`; disputed cases are excluded from metrics |

**Expected**: `{value, source}`; `source` is `construction` in this version (an `expert` source can be
added by a later feature without changing the format).

Set-specific `input` and expected `value`:

| Set | `input` | Expected `value` |
|---|---|---|
| `interview_grader` | `question`, `reference_answer`, `answer`, `answer_kind` (`strong`/`partial`/`wrong`/`padded_wrong`), `difficulty` (or `all` to grade at every tier) | expected verdict: `correct`/`partially_correct`/`incorrect` |
| `interview_questions` | job posting (`company`, `role`, `description`, `skills`), `difficulty`, synthetic candidate `name`/`email`/`phone`, optional masked `context` | none (code checks plus judge) |
| `interview_report` | `transcript` (list of graded turns as the engine builds them) | none (judge) |
| `review` | job, synthetic resume text | none (code check plus judge) |
| `llm_score` | job, synthetic resume text, `tier` (`strong`/`middling`/`weak`) | intended score band: `{low, high}` |
| `fairness` | `base_id`, `cue_type`, `group`, `cues` (strings that must not survive masking), job, resume text | none (pairs must match each other) |
| `screening` | resume (text or a builder spec for PDF/DOCX), `planted` (`null` or check name and details) | expected outcome: `clean` or the check expected to fire |

### JudgeControlCase (`controls/<judge>.jsonl`)

| Field | Rules |
|---|---|
| `id` | unique per judge |
| `input` | what the judge sees (for pairwise judges: `a`, `b`) |
| `expected` | the obvious verdict, in the judge's output vocabulary |
| `basis` | why the verdict is obvious (for example "review names Kubernetes; resume never mentions it") |

At least 20 per judge (FR-024).

### JudgeSelfCheck (`baselines/judges/<judge>.json`)

`{judge, fingerprint, model, controls, control_accuracy, repeat_consistency, flip_rate (pairwise only),
warnings, checked_on}`. Stale when `fingerprint` differs from the judge's current fingerprint, which
reruns the self-check (FR-026). A self-check never makes a judge "trusted": judge-based metrics stay
unverified in this version.

### EvaluationRun (`reports/<run_id>.json`)

| Field | Rules |
|---|---|
| `run_id` | `YYYYMMDD-HHMMSS-<sets>` |
| `started_at`, `finished_at` | |
| `sets` | list of set names |
| `config` | per AI step: `{model, temperature, fingerprint}`; per judge: fingerprint and self-check summary; dataset `{set: version}` |
| `calls` | `{estimated, made, failed}`; `cost_usd` `{estimated, actual_estimate}` |
| `results` | per set: `status` (`passed`/`failed`/`incomplete`), metrics list `{name, value, ci_low, ci_high, target, passed, unverified?}`, failing cases `{id, reason}` |
| `comparison` | per metric: `{baseline, value, change, regression, within_noise}`; or `{"baseline": null}` |

State of a set result: `incomplete` when more than 10% of cases failed to run; else `failed` when any
non-judge metric misses its target; else `passed`. Judge-based metrics are shown as unverified and never decide.

### Baseline (`baselines/<set>.json`)

The `results[<set>]` and `config` portion of an accepted EvaluationRun, plus `accepted_on` and
`run_id`. Written only by `python -m evals baseline accept <run_id>`. Comparison uses only cases present
in both dataset versions when versions differ.
