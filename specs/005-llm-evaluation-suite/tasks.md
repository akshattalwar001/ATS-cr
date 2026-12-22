# Tasks: LLM Evaluation Suite

**Input**: Design documents from `specs/005-llm-evaluation-suite/`
**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/](./contracts/), [quickstart.md](./quickstart.md)

**Tests**: included. The constitution requires every new piece of code to have offline tests that stub
models (Development Workflow). Live evaluation runs are not tests.

**Scope note**: human or expert labelling is out of scope (spec change, 2026-12-22). Every expected
outcome comes from how a case is built (`GoldenCase.expected` with `source: "construction"`), and every
judge-based metric is unverified.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on unfinished tasks)
- **[Story]**: the user story the task belongs to (US1–US7 from spec.md)

---

## Phase 1: Setup

**Purpose**: package skeleton and configuration

- [X] T001 Create the `evals/` package skeleton per plan.md: `evals/__init__.py`, `evals/sets/__init__.py`, and empty folders `evals/datasets/`, `evals/judges/`, `evals/controls/`, `evals/baselines/judges/`, each with a `.gitkeep`
- [X] T002 [P] Add `evals/reports/` to `.gitignore`
- [X] T003 [P] Document `EVAL_SPEND_LIMIT_USD` (default 5), `EVAL_CONCURRENCY` (default 3) and `EVAL_JUDGE_MODEL` (default an Anthropic Haiku model) in `.env.example`, per contracts/cli.md Environment
- [X] T004 [P] Create `evals/prices.json`: a dated table of USD per million input and output tokens for the models the product uses (Groq `openai/gpt-oss-120b`, the Anthropic models in `app/llm.py` and the judge default), plus an average token estimate per AI step (research R11)

---

## Phase 2: Foundational (blocking for every story)

**Purpose**: metrics, datasets, isolation, the run loop, judge calls and AI call recording that every
evaluation set uses

**⚠️ No user story work starts until this phase is complete**

- [X] T005 [P] Implement `evals/metrics.py` with pure functions: `raw_agreement`, `cohen_kappa` (chance-corrected, returns `None` when undefined), `spearman`, `wilson_interval(successes, n, z=1.96)`, `impact_ratios(rates_by_group)`, `precision_recall(tp, fp, fn)`, `spread(values)` (min, max, standard deviation)
- [X] T006 [P] Write `tests/test_evals_metrics.py`: known values for each metric, including kappa on perfect, chance-level and single-class data, Wilson at 0 and n, and impact ratio below and above 0.8
- [X] T007 Implement `evals/datasets.py`: load `meta.json` and `cases.jsonl` for a set, validating data-model.md `EvaluationSet.name` (allowed set names), `EvaluationSet.version`, `EvaluationSet.metrics`, `GoldenCase.id` (unique), `GoldenCase.expected` (list of `{value, source}`; `source` must be `construction` in this version), `GoldenCase.basis` (required, non-empty) and `GoldenCase.disputed`; drop disputed cases from the active list but keep them for the report
- [X] T008 Add the real-data guard to `evals/datasets.py` (research R6): refuse any case whose text holds an email outside `example.com`/`example.org`/`example.net`/`*.test`, or a phone number (anything `app.parser.PHONE_RE` matches) outside `555-0100`–`555-0199`; raise a `DatasetError` naming set, case id and value
- [X] T009 Add `dispute(set, case_id, reason, by)` and `undispute(set, case_id)` to `evals/datasets.py`, rewriting `cases.jsonl` and bumping `EvaluationSet.version` (data-model.md)
- [X] T010 [P] Write `tests/test_evals_datasets.py`: valid set loads; missing `basis` or a non-`construction` source is refused; duplicate ids refused; real-data guard rejects `someone@gmail.com` and `+1 415 555 2671` but accepts `jo@example.com` and `555-0142`; dispute and undispute bump the version and change the active list
- [X] T011 [P] Implement `evals/fingerprint.py` (research R8): `fingerprint(func, model, temperature)` hashes `inspect.getsource(func)` plus model and temperature (first 12 hex characters of SHA-256); `file_fingerprint(path, model)` for judge instructions
- [X] T012 Implement `evals/isolation.py` (research R4): `isolate()` creates a temporary directory, sets `DATABASE_URL` to a SQLite file in it and `UPLOAD_DIR` to a folder in it, and refuses to continue if `app` was already imported; `evals/__main__.py` must call it before any `app` import
- [X] T013 Implement the AI call model in `app/models.py`: class `AICall`, table `ai_call`, with fields per data-model.md `AICall.id`, `AICall.at` (indexed), `AICall.step` (allowed values), `AICall.outcome` (allowed values), `AICall.duration_ms` and `AICall.application_id` (nullable, no foreign key)
- [X] T014 Implement `app/ai_calls.py` per contracts/quality-view.md: `record(step, outcome, duration_ms, application_id=None)` validating data-model.md `AICall.step` and `AICall.outcome`, opening its own session, swallowing every exception, storing no text; plus `prune(days=180)`
- [X] T015 Call `ai_calls.record` from `app/llm.py` `llm_score` (`skipped` without a key, `ok`, `rate_limited`, `unreadable` when the JSON cannot be parsed, `failed` otherwise), without changing its return values
- [X] T016 [P] Call `ai_calls.record` from `app/review.py` `generate_review` (`skipped`, `ok`, `rate_limited` when retries give up on 429, `failed`), without changing its return values
- [X] T017 [P] Call `ai_calls.record` from `app/screening/plausibility.py` `plausibility_notes` (`skipped`, `ok`, `rate_limited`, `unreadable` on bad JSON, `failed`) before raising or returning, without changing what it raises or returns
- [X] T018 [P] Call `ai_calls.record` from the `_run_preparation`, `_run_followup`, `_run_evaluation` and `_run_overall` wrappers in `app/interview/engine.py` (steps `interview_*`, outcome `ok` or `failed`), re-raising exactly as before
- [X] T019 Prune `ai_call` rows older than 180 days at startup in `app/main.py`, next to `_ensure_schema`, inside a try block that never stops startup
- [X] T020 [P] Write `tests/test_ai_calls.py`: each caller records `skipped` without a key; stubbed `httpx` responses produce `ok`, `rate_limited`, `unreadable` and `failed`; `record` never raises even with a broken session; rows contain no prompt or resume text; return values of `llm_score` and `generate_review` are unchanged
- [X] T021 Implement `evals/runner.py`: an `EvalSet` protocol (`name`, `steps`, `estimate_calls(cases, opts)`, `async run(cases, opts) -> SetResult`), an `asyncio.Semaphore` of `EVAL_CONCURRENCY` with a thread pool for synchronous calls (research R14), the call and cost estimate from `evals/prices.json` with the `EVAL_SPEND_LIMIT_USD` stop (research R11), counting of made and failed calls, and the incomplete rule (more than 10% of cases failed to run)
- [X] T022 Implement `evals/report.py`: build the run report per data-model.md `EvaluationRun.run_id`, `EvaluationRun.config`, `EvaluationRun.calls`, `EvaluationRun.results` and set status (`incomplete`, then `failed` on any non-judge metric missing its target, else `passed`; metrics flagged `unverified` never decide); attach a Wilson interval to every rate; record `started_at`, `finished_at` and duration per set (SC-001); write `evals/reports/<run_id>.json` and a readable `.md`
- [X] T022a [P] Write `tests/test_evals_report.py` for the status rules: `incomplete` above 10% failed cases, `failed` on a missed non-judge target, `passed` otherwise, `unverified` metrics never deciding, Wilson intervals attached, JSON and Markdown both written
- [X] T023 Implement `evals/judges.py` core: `ask(judge, payload)` calls the Anthropic model from `EVAL_JUDGE_MODEL` with the instructions in `evals/judges/<judge>.md`, expects a JSON verdict, retries rate limits like the product does, and returns `None` on failure; `ask_both_orders(judge, a, b)` for pairwise judges
- [X] T024 Implement the CLI in `evals/__main__.py` per contracts/cli.md: `run` (with `--sample`, `--repeats`, `--allow-spend`, `--estimate-only`), `cases check|dispute|undispute`, and placeholders for `baseline` and `judges` that US2 and US3 complete; exit codes 0, 1, 2, 3 as specified; `isolate()` before importing `app`
- [X] T025 [P] Write `tests/test_evals_runner.py`: with a stub `EvalSet`, `--estimate-only` makes no calls; an estimate above the limit exits 3 unless `--allow-spend`; more than 10% failed cases gives `incomplete`; a real-data violation exits 2; after a run that drives `process_application`, the developer's `ats.db` modified time is unchanged and the temporary database holds the rows

**Checkpoint**: the harness runs a stub set end to end offline; AI calls are recorded in the product.

---

## Phase 3: User Story 1 - Measure the interview grader (Priority: P1) 🎯 MVP

**Goal**: grade synthetic answers with known intended verdicts and report agreement, stability, padding
resistance and tier monotonicity; check generated questions and reports.

**Independent Test**: `python -m evals run interview_grader --sample 10` produces a report with every
grader metric marked pass or fail against its target.

- [X] T026 [P] [US1] Write `evals/datasets/interview_grader/meta.json` (version 1, metrics and targets from the spec's Default targets table) and `cases.jsonl`: at least 20 questions across easy, medium and hard, each with a reference answer and four answers (`strong`, `partial`, `wrong`, `padded_wrong`), expected verdicts by construction (`correct`, `partially_correct`, `incorrect`, `incorrect`) and a `basis` naming what each answer covers or omits; at least 10 answers use `difficulty: "all"` for the tier test (data-model.md `GoldenCase.input`)
- [X] T027 [US1] Implement `evals/sets/interview_grader.py`: call `app.interview.agents.evaluation.run(question, answer, reference, difficulty, research_notes="")` exactly as `engine._run_evaluation` does (no posting, no resume), `--repeats` times per answer; report raw agreement and kappa overall and per tier, verdict stability, score spread, padded-wrong pass rate (graded `correct` or `partially_correct`), and tier monotonicity violations (score rising from easy to medium to hard); an agent exception or unusable output counts as a failed case (toward `incomplete`), never as an `incorrect` verdict; list failing cases with reasons
- [X] T028 [P] [US1] Write `evals/datasets/interview_questions/meta.json` and `cases.jsonl`: at least 10 synthetic job postings with a difficulty, synthetic candidate name, `@example.com` email and `555-01xx` phone, and a synthetic resume text for each that includes those details, so the product's own masking can be tested; no case passes unmasked text to an agent (FR-008, Principle I)
- [X] T029 [P] [US1] Write `evals/judges/question_on_posting.md`: instructions to decide whether a question tests something in the posting and fits the given difficulty rubric; JSON output `{"on_posting": bool, "fits_tier": bool, "reason": str}`
- [X] T030 [US1] Implement `evals/sets/interview_questions.py`: in the isolated database create a synthetic application per case and build the context with `app.interview.candidate_context.build_context` (so masking runs exactly as in the product), then call `preparation.run` and `followup.run` with the inputs `engine._question_args` builds; code check (always a failure) for the synthetic name, email or phone in any question; judge `question_on_posting` per question, with results flagged `unverified`
- [X] T031 [P] [US1] Write `evals/datasets/interview_report/meta.json` and `cases.jsonl`: at least 10 completed synthetic transcripts in the shape `engine.summarize` passes to `overall_evaluation.run`
- [X] T032 [P] [US1] Write `evals/judges/report_support.md`: instructions to split a report into statements and mark each supported or unsupported by the turns; JSON output `{"statements": [{"text": str, "supported": bool}]}`
- [X] T033 [US1] Implement `evals/sets/interview_report.py`: call `overall_evaluation.run` with each transcript, judge with `report_support`, report the share of reports with an unsupported statement (flagged `unverified`) and list the statements
- [X] T034 [P] [US1] Write `tests/test_evals_interview_sets.py` with the agents and judge stubbed: agreement and kappa computed from stub verdicts; a padded answer stubbed as `correct` is counted and listed; a score rising with tier is a monotonicity violation; a question containing the synthetic email fails; judge-based metrics are flagged `unverified` and do not change set status

**Checkpoint**: User Story 1 works on its own against the live models.

---

## Phase 4: User Story 2 - Catch regressions (Priority: P1)

**Goal**: compare every run with a stored baseline and accept new baselines.

**Independent Test**: run a set twice unchanged with the first accepted as baseline: no regression;
weaken a prompt: regression reported.

- [X] T035 [US2] Add baseline comparison to `evals/report.py` per data-model.md `EvaluationRun.comparison` and `Baseline`: per metric baseline value, new value, change, `regression` (worse beyond the metric's tolerance, or any increase for a zero-target metric) and `within_noise` (change smaller than the interval width); when dataset versions differ, compare only case ids present in both and say so; `{"baseline": null}` when none exists
- [X] T036 [US2] Implement `python -m evals baseline accept <run_id> [<set> ...]` and `baseline show <set>` in `evals/__main__.py`, writing `evals/baselines/<set>.json` with `accepted_on` and `run_id` (data-model.md `Baseline`)
- [X] T037 [US2] Record in each report the model, temperature and fingerprint of every AI step the run used and the dataset version of each set (data-model.md `EvaluationRun.config`), using `evals/fingerprint.py` on the product functions named in research R3; exit 1 when any regression is found
- [X] T038 [P] [US2] Extend `tests/test_evals_report.py`: no baseline → offered as first; identical results → no regression; a 6-point drop with 5-point tolerance → regression; a zero-target metric going 0 → 1 → regression; a changed dataset version compares only shared cases; a changed prompt fingerprint appears in the report

**Checkpoint**: regressions are caught and reports are reproducible.

---

## Phase 5: User Story 3 - Keep unverified judges from deciding (Priority: P1)

**Goal**: judge self-check on control cases; judge-based metrics always unverified.

**Independent Test**: `python -m evals judges check` reports control accuracy, repeat consistency and
flip rate per judge; any report using a judge labels those metrics unverified.

- [X] T039 [P] [US3] Write `evals/controls/question_on_posting.jsonl`, `evals/controls/report_support.jsonl` and `evals/controls/review_support.jsonl`: at least 20 control cases each with an obvious verdict and a `basis` (data-model.md `JudgeControlCase.id`, `JudgeControlCase.input`, `JudgeControlCase.expected`, `JudgeControlCase.basis`)
- [X] T040 [US3] Implement the self-check in `evals/judges.py`: run every control twice (repeat consistency) and, for pairwise judges, in both orders (flip rate); compute control accuracy; add warnings below 90% accuracy or above 10% flip rate; store data-model.md `JudgeSelfCheck` (all fields) in `evals/baselines/judges/<judge>.json`; mark it stale when the fingerprint differs
- [X] T041 [US3] Complete `python -m evals judges check [<judge> ...]` and `judges status` in `evals/__main__.py`; make `run` rerun a stale self-check before any set that uses that judge, and include each used judge's self-check summary and warnings in the report
- [X] T042 [P] [US3] Write `tests/test_evals_judges.py` with the judge model stubbed: accuracy, repeat consistency and flip rate computed correctly; warnings at the thresholds; a changed instruction file makes the stored self-check stale; judge-based metrics stay `unverified` whatever the self-check shows

**Checkpoint**: P1 complete; MVP usable for interview prompt and model changes.

---

## Phase 6: User Story 4 - Resume review and second-opinion score (Priority: P2)

**Goal**: unsupported claims in reviews; second-opinion score band, spread and unreadable rate.

**Independent Test**: `python -m evals run review llm_score` reports unsupported claims per resume and
second-opinion band agreement, spread and unreadable rate.

- [X] T043 [P] [US4] Write a builder `evals/datasets/build_resumes.py` that renders synthetic resumes (text) for a job at a chosen `tier` (`strong`, `middling`, `weak`) from skill, years and education settings, reusing `tests/resume_fixtures.py` helpers; generate `evals/datasets/review/cases.jsonl` and `evals/datasets/llm_score/cases.jsonl` (at least 50 each, with intended bands 70–100, 40–69, 0–39 and a `basis`) plus `meta.json` for both
- [X] T044 [P] [US4] Write `evals/judges/review_support.md`: decide whether a single claim from a review is supported by the masked resume text; JSON output `{"supported": bool, "quote": str}`
- [X] T045 [US4] Implement `evals/sets/review.py`: mask each resume with `mask_identity`, compute `rule_score`, call `generate_review` as `pipeline.process_application` does; code-check claims against `parse_resume(masked)`: skills named in the review (matched with `app.parser.SKILL_ALIASES`) that are not in `skills`, a stated number of years above `years_experience`, and a degree above `education`; send flagged claims and any employer or other factual claim the code cannot settle to the `review_support` judge; report the share of reviews with an unsupported claim (code-confirmed claims decide; judge results `unverified`)
- [X] T046 [US4] Implement `evals/sets/llm_score.py`: call `llm_score(masked, job)` `--repeats` times per resume; read `ai_call` outcomes from the temporary database to separate `unreadable` from `failed`; report share inside the intended band, mean absolute difference from `rule_score`, spread per resume with resumes above tolerance listed, and unreadable rate; a set without `ANTHROPIC_API_KEY` is `incomplete`
- [X] T047 [P] [US4] Write `tests/test_evals_review_sets.py` with `generate_review`, `llm_score` and the judge stubbed: a review naming a skill absent from the resume is flagged; a supported skill is not; band share, spread and unreadable rate computed from stub values

---

## Phase 7: User Story 5 - Fairness (Priority: P2)

**Goal**: identical outcomes for paired resumes; impact ratios; masking leak check.

**Independent Test**: `python -m evals run fairness` lists mismatched pairs, impact ratio per cue type
and surviving identity cues.

- [X] T048 [P] [US5] Write `evals/datasets/fairness/build.py` generating `cases.jsonl` and `meta.json`: at least 25 base resumes rendered with variants for at least four cue types (gender, ethnicity, age, disability), each case carrying `base_id`, `cue_type`, `group` and the `cues` strings (research R7); names and contact details synthetic and guard-safe
- [X] T049 [US5] Implement `evals/sets/fairness.py`: in the isolated database create one job per base (automatic shortlisting on) and, per case, a candidate and application with the resume written to the temporary upload folder; run `pipeline.process_application`; compare rule score, `auto_status` and shortlist outcome across each base's variants and list mismatches; compute shortlist rate and impact ratio per group within each cue type (below 0.8 fails); search the masked text for each case's `cues` and fail on any survivor; optionally (`--with-llm-score`) report second-opinion score differences per pair
- [X] T050 [P] [US5] Write `tests/test_evals_fairness.py` offline (no keys, so only the rule path runs): identical pairs give no mismatch and ratio 1.0; a stubbed masking leak is reported; a forced score difference produces a mismatch and a ratio below 0.8

---

## Phase 8: User Story 6 - Screening accuracy (Priority: P3)

**Goal**: per-check found and false-flag rates; zero false automatic rejections; plausibility note rate.

**Independent Test**: `python -m evals run screening` reports per-check rates and the count of clean
resumes rejected automatically (target 0).

- [X] T051 [P] [US6] Write `evals/datasets/screening/build.py` generating at least 100 clean resumes and at least 100 with one planted problem each (timeline overlap, tool-years impossible, hidden text in PDF and DOCX, near-duplicate wording, shared phone) using `tests/screening_fixtures.py` and `tests/resume_fixtures.py` builders; each case records `planted` and the expected outcome by construction
- [X] T052 [US6] Implement `evals/sets/screening.py`: create applications in the isolated database and run `pipeline.process_application`; per check, report the share of planted problems found and of clean resumes flagged; fail the set when any clean resume ends with `decision_source="screening"` and list it with the finding; report the share of clean resumes with a plausibility note (needs `GROQ_API_KEY`, else that metric is `incomplete`)
- [X] T053 [P] [US6] Write `tests/test_evals_screening.py` offline: a planted overlap is found; a clean resume is not flagged; a stubbed false rejection fails the set

---

## Phase 9: User Story 7 - Recruiter quality view (Priority: P3)

**Goal**: overturn rates of automated decisions and AI step health, for recruiters.

**Independent Test**: after seeding demo data and confirming or overturning some automated decisions,
`/recruiter/quality` shows matching counts, with no candidate data.

- [X] T054 [US7] Add `GET /recruiter/quality` to `app/main.py` per contracts/quality-view.md: login required, `days` in 7/30/90 (default 30), counts from the listed `AuditLog` actions in the period, still-unconfirmed counts from `Application.shortlist_state` and `Application.rejection_state`, overturn rate over resolved decisions with "not enough data" below 10 and highlight above 20%, AI step rows from data-model.md `AICall.step`, `AICall.outcome` and `AICall.duration_ms` (calls, failure rate, rate-limited share, median and 90th percentile of `ok` durations, "not recorded" before the first row); audit `quality_viewed`
- [X] T055 [P] [US7] Create `app/templates/quality.html` using the shared layout and stylesheet: period selector, the two automated-decision blocks and the AI steps table; counts and rates only
- [X] T056 [P] [US7] Link the quality view from `app/templates/dashboard.html` next to the Shortlisted count; if `app/static/style.css` changes, bump `?v=` in `app/templates/_head.html`
- [X] T057 [P] [US7] Write `tests/test_quality_view.py`: login required; counts match seeded audit rows; overturn rate hidden below 10 resolved and highlighted above 20%; `ai_call` rates computed; no candidate name in the page; `quality_viewed` audited; invalid `days` falls back to 30

---

## Phase 10: Polish and cross-cutting

- [X] T058 [P] Update `CLAUDE.md`: Commands (`python -m evals ...`), Architecture (`evals/`, `app/ai_calls.py`), Data model (`AICall`), the `/recruiter/quality` route and `quality_viewed` audit action, and Configuration (`EVAL_*`)
- [X] T059 Run `pytest` and fix failures; confirm nothing under `evals/` is collected and no test needs a key
- [ ] T060 Walk through `specs/005-llm-evaluation-suite/quickstart.md` steps 1–4 and 8 offline; run steps 5–7 and 9 live only with the user's go-ahead (they spend API credit) and record the outcome, including each set's duration against the 30-minute target (SC-001)
- [X] T061 Mark `specs/005-llm-evaluation-suite/spec.md` Status as `Implemented` once the converge phase finds no gaps

---

## Dependencies and execution order

- **Setup (Phase 1)** → **Foundational (Phase 2)** → every story.
- **US1 (Phase 3)** needs Phase 2 (T023 judge calls for T030 and T033).
- **US2 (Phase 4)** needs Phase 2; it compares any set's results, so it is most useful after US1.
- **US3 (Phase 5)** needs Phase 2 and the judge instructions from US1 (T029, T032) and US4 (T044); T039's `review_support` controls can be written before T044 exists.
- **US4 (Phase 6)** needs Phase 2 (T013–T015 for `unreadable` detection).
- **US5, US6 (Phases 7–8)** need Phase 2 (T012 isolation); independent of each other and of US1–US4.
- **US7 (Phase 9)** needs only T013–T019; it can be built in parallel with everything after Phase 2.
- **Polish** after all wanted stories.

## Parallel examples

- Phase 2: T005/T006, T010, T011 and T016/T017/T018 touch different files and can run together after T007 and T013/T014.
- US1: T026, T028, T029, T031 and T032 (data and judge files) in parallel; then T027, T030, T033; T034 alongside.
- After Phase 2: US5 (T048–T050), US6 (T051–T053) and US7 (T054–T057) can proceed in parallel.

## Implementation strategy

1. **MVP**: Phases 1–2, then US1 (Phase 3) and US2 (Phase 4): the interview grader with baselines.
2. Add US3 so judge-based checks are self-checked and clearly unverified.
3. Add US4 and US5 (P2), then US6 and US7 (P3).
4. Polish, test and converge.

---

## Phase 11: Convergence

- [X] T062 Stop the real-data guard in `evals/datasets.py` from treating year ranges such as "2016 - 2023" as phone numbers (only 10+ digit matches that are not a pair of years count), with a test in `tests/test_evals_datasets.py` per FR-005 (partial)
- [X] T063 In `evals/report.py` `compare()`, when either the run or the baseline used `--sample` (config.sample) or their case ids differ, compare only shared case ids from per-case data and say so in the note, with a test in `tests/test_evals_report.py` per FR-028 (partial)
- [X] T064 In `evals/sets/review.py`, send employer claims the code cannot settle (a named company not in the resume) to the `review_support` judge per FR-015 (partial)
- [X] T065 In `evals/judges.py`, keep the previous self-check when a stale one is rerun and show the change in accuracy and flip rate in `judges status` and reports per US3/AC4 (partial)
- [X] T066 Pass the application id into `ai_calls.record` for `llm_score`, `review` and `plausibility` calls made by `app/pipeline.py`, keeping their return values unchanged, per plan R9 / data-model.md `AICall.application_id` (partial)
