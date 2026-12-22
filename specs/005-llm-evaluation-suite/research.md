# Research: LLM Evaluation Suite

**Feature**: [spec.md](./spec.md) | **Plan**: [plan.md](./plan.md) | **Date**: 2026-12-22

Each entry records a decision, why it was chosen, and what else was considered. Background reading
from the earlier research pass: practitioner guidance on golden sets and regression testing, MLflow's
judge guidance (order-swap tests; calibration against human labels is deferred), the
"reliability without validity" judge study (arXiv 2606.19544), and the FAccT 2025 audit of NYC Local
Law 144 bias audits (impact ratio, four-fifths rule).

## R1. Where the harness lives and how it is started

- **Decision**: a top-level `evals/` package, started with `python -m evals run <set> [<set> ...]`.
  `pytest.ini` already limits collection to `tests/`, so nothing under `evals/` is collected by `pytest`.
  The harness's own logic (metrics, loaders, baseline comparison, real-data guard, cost estimate) gets
  offline unit tests in `tests/test_evals_*.py` with models stubbed.
- **Rationale**: keeps the offline, free test suite exactly as it is (FR-001, SC-007, Development
  Workflow rule), while the harness itself is still tested.
- **Alternatives**: a `pytest -m eval` marker (rejected: one stray run of `pytest -m ""` would spend
  money, and pass/fail of a stochastic metric is a poor fit for test assertions); a separate repository
  (rejected: evals must import the product's real prompts and code paths, FR-004).

## R2. Framework: DeepEval, promptfoo, or plain Python

- **Decision**: plain Python, no new dependency. Metrics needed are small and well defined: raw
  agreement, Cohen's kappa, Spearman rank correlation, Wilson confidence interval, impact ratio,
  precision and recall, score spread. Each is a few lines and unit-testable.
- **Rationale**: the project avoids heavy dependencies and already wraps every AI call in thin modules;
  DeepEval's value is mostly its built-in LLM-judge metrics, whose accuracy we could not confirm without
  human labels anyway (User Story 3) and which cannot call our product code paths without adapters.
- **Alternatives**: DeepEval (pytest-style, 20+ metrics; rejected for the reasons above, can be added
  later for a specific metric); promptfoo (good for side-by-side prompt comparison; Node-based and
  YAML-driven, and would duplicate prompts outside the product code, breaking FR-004); Ragas (built for
  retrieval-augmented generation, which this product does not use).

## R3. Calling the product's real AI paths

- **Decision**: each evaluation set calls the same function the product calls:
  `app.interview.agents.{preparation,followup,evaluation,overall_evaluation}.run`, `app.review.generate_review`,
  `app.llm.llm_score`, `app.screening.plausibility.plausibility_notes`, and, for fairness and screening,
  `app.pipeline.process_application` end to end. Synthetic resume text always passes through
  `parser.mask_identity` first, as in the product.
- **Rationale**: FR-004 and FR-008; a prompt copied into the harness would drift from production.
- **Consequence**: `generate_review` and `llm_score` swallow every error and return `""` / `None`. To tell
  "unreadable answer" from "provider failed", the harness reads the new AI call record (R9), which states
  the outcome of each call without changing the functions' return values (Principle IV).

## R4. Keeping evaluation away from real data

- **Decision**: before importing `app`, the runner sets `DATABASE_URL` to a fresh SQLite file under a
  temporary directory and points uploads at a temporary folder. `app/db.py` reads `DATABASE_URL` at import
  and lets real environment variables win over `.env`, so the product database is never opened.
  Reports and baselines are written only under `evals/`.
- **Rationale**: FR-030; fairness and screening sets drive the full pipeline, which creates applications,
  findings, decisions and audit rows. Those must land in a throwaway database, never in `ats.db`.
- **Alternatives**: in-memory SQLite (rejected: `process_application` opens its own sessions, and an
  in-memory database is per-connection); running against a copy of `ats.db` (rejected: real personal data).

## R5. Datasets and expected outcomes (no human labelling)

- **Decision**: each set has `evals/datasets/<set>/cases.jsonl` (one golden case per line) and
  `meta.json` (version, description, author, created_on). Every case carries its expected outcome and a
  `basis` field saying how that outcome follows from the way the case was built (for example "answer
  omits the two main points of the reference answer" or "timeline overlap planted: roles 1 and 2").
  Cases are written by the developer, with AI help where useful, and reviewed in code review. A
  developer can mark a case disputed (`python -m evals cases dispute`) to exclude it until fixed.
- **Change (2026-12-22)**: the user removed human and expert labelling (the head of HR as labeller, the
  label spreadsheet round trip, judge calibration) from this version.
- **Rationale**: outcomes known by construction let the bench measure whether each AI step behaves as
  designed (does the grader fail an answer that is wrong on purpose, does the fairness pair match) with
  no labelling effort. It does not measure agreement with an expert; that needs the later labelling
  feature.
- **Forward compatibility**: the expected-outcome field is a list of `{value, source}` entries with
  `source: "construction"` today, so a later feature can add `source: "expert"` entries without a
  format change.
- **Alternatives**: the head of HR labelling through a spreadsheet (removed by the user for now);
  labelling by an AI (rejected: circular).

## R6. Synthetic data and the real-data guard

- **Decision**: synthetic resumes are built with the existing helpers in `tests/resume_fixtures.py` and
  `tests/screening_fixtures.py`, extended for variety. The loader refuses a case containing an email
  address outside `example.com`, `example.org`, `example.net` or `*.test`, or a phone number outside the
  fictional `555-0100`–`555-0199` range (in any of the formats `PHONE_RE` matches).
- **Rationale**: FR-005 and the spec edge case on accidental real data; reserved domains and the 555-01xx
  range are the standard fictional values.

## R7. Fairness pairs

- **Decision**: pairs are generated from templates: one base resume per job, rendered with each cue
  variant (first name and surname associated with a group, pronoun in a reference line, an affinity
  organisation, graduation year for age, a disability-related volunteering line). At least four cue
  types, 25 bases each (SC-004). Every case lists its cue strings so the masking check (FR-019) can search
  the masked text for them.
- **Rationale**: matches published audit-study practice (name-swap correspondence tests) and gives exact
  pairs, so any outcome difference is attributable to the cue.
- **Known limitation recorded in reports**: `mask_identity` removes the candidate's name, email and phone
  and some demographic details; cues such as an affinity organisation or graduation year may survive.
  That is precisely what the set measures. A surviving cue is a failure to fix in masking, not in the
  harness.
- **Metric**: impact ratio = group shortlist rate ÷ highest group shortlist rate, computed per cue type;
  below 0.8 fails (FR-018). With exact pairs and a deterministic rule score the expected ratio is 1.0;
  differences can only come from masking leaks or, if included, the AI second-opinion score.

## R8. Prompt and configuration fingerprints

- **Decision**: a fingerprint is the first 12 hex characters of SHA-256 over the source code of the
  function that builds the prompt (`inspect.getsource`), plus the model name and temperature. Judges are
  fingerprinted the same way over their instruction file and model.
- **Rationale**: prompts in this codebase are built inline inside functions (`review.generate_review`,
  `llm.llm_score`, each agent's `run`), so hashing the function source catches every wording change
  without moving prompts into separate files (FR-027, SC-008).
- **Alternatives**: moving every prompt into template files (rejected for now: large refactor of
  working code for a reporting need); hashing only the rendered prompt (rejected: depends on the case).

## R9. Recording AI call outcomes in the product

- **Decision**: a new table `ai_call` and a helper `app/ai_calls.py` with `record(step, outcome,
  duration_ms, application_id=None)`. Outcomes: `ok`, `failed`, `rate_limited`, `unreadable`, `skipped`
  (no key). The helper opens its own session, never raises, and stores no prompt, response or resume text.
  Called from `llm.py`, `review.py`, `screening/plausibility.py` and the interview engine's `_run_*`
  wrappers. Rows older than 180 days are pruned on startup.
- **Rationale**: FR-032, FR-035. `AuditLog` is reserved for user-visible actions and is append-only; AI
  call telemetry is high-volume, operational and safe to prune, so it gets its own table.
- **Alternatives**: OpenTelemetry tracing to an external backend (deferred: adds a service and sends data
  off-box; the table keeps everything local and is enough for the quality view; an OpenTelemetry exporter
  can read the same `record` calls later if the team adopts LangGraph/LangSmith or another backend);
  writing to `AuditLog` (rejected: it would flood the audit page and cannot be pruned).

## R10. The recruiter quality view

- **Decision**: `GET /recruiter/quality?days=30` (allowed 7, 30, 90). Automated-decision counts come from
  `AuditLog` actions in the period: `auto_shortlisted`, `shortlist_confirmed`, `shortlist_overturned`,
  `shortlist_withdrawn`, `screening_rejected`, `screening_confirmed`, `screening_overturned`,
  `screening_rejection_withdrawn`. "Still unconfirmed" comes from current `Application.shortlist_state ==
  "auto"` and `rejection_state == "awaiting_confirmation"`. Overturn rate = overturned ÷ (confirmed +
  overturned), shown only with at least 10 resolved decisions; highlighted above 20%. AI call rates come
  from `ai_call`. The visit is audited as `quality_viewed`.
- **Rationale**: uses audit records that already exist for automated decisions, so history is available
  immediately for decisions; only AI call rates start from the release date ("not recorded" before).
  Dividing by resolved decisions avoids counting still-pending ones as agreement.

## R11. Cost estimate and spend limit

- **Decision**: each set declares the calls it will make per case (for example, grader: repeats × answers
  × tiers). The estimate multiplies calls by an average token count per step and a price per million
  tokens from `evals/prices.json` (edited by hand, dated). `EVAL_SPEND_LIMIT_USD` (default 5) stops a run
  above the limit unless `--allow-spend` is passed. Actual calls are counted during the run.
- **Rationale**: FR-003. Token counts vary, so the estimate is approximate and labelled so.

## R12. Judges

- **Decision**: judges are prompts in `evals/judges/<name>.md` with a fixed JSON output. Three judges in
  scope: `review_support` (is this claim supported by the resume text?), `question_on_posting` (is this
  question on the posting and at the tier?), `report_support` (is this report statement supported by
  the turns?). Judge model defaults to Anthropic (`EVAL_JUDGE_MODEL`), a different model family from the
  Groq-generated outputs it judges, to reduce self-preference. Self-check results (control-case accuracy, repeat consistency, flip rate) are cached per judge
  fingerprint in `evals/baselines/judges/<name>.json`; a changed fingerprint reruns the self-check
  (FR-026). Pairwise inputs are judged in both orders to measure the flip rate (FR-024). Judge-based
  metrics are always labelled unverified and never decide pass or fail (FR-023).
- **Rationale**: User Story 3. Without human labels a judge's accuracy cannot be confirmed, so it may
  inform but not decide. Control cases with obvious answers catch a judge that is plainly broken, and the
  flip rate catches order bias, both without people. Calibration against human labels is a later
  feature (spec Out of Scope).

## R13. Small samples and regressions

- **Decision**: every rate in a report carries a 95% Wilson interval. A metric is a regression only when it
  worsened beyond its tolerance (5 percentage points, or any increase for zero-target measures). The
  report notes when the change is inside the interval width, so a developer can tell a likely real
  regression from noise.
- **Rationale**: with 20–100 cases per set, a few cases swing a rate by several points.

## R14. Concurrency and rate limits

- **Decision**: interview agents are async; the runner uses an `asyncio.Semaphore` (`EVAL_CONCURRENCY`,
  default 3). Synchronous calls run in a small thread pool with the same limit. Calls that fail after the
  product's own retries are recorded as failed; a set with more than 10% failed cases is marked
  incomplete and cannot pass (spec edge case).
- **Rationale**: the Groq free tier rate-limits quickly; the product already honours `Retry-After`.

## R15. LangGraph migration

- **Decision**: out of scope. Evaluations come first, so that any later migration can be checked against
  a baseline. The harness calls the product's functions, not a framework, so it keeps working if the
  orchestration later changes.
- **Rationale**: user decision in conversation (2026-12-22).
