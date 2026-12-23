# Tasks: Semantic Composite-Skill Matching

**Input**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/](./contracts/), [quickstart.md](./quickstart.md)
**Tests**: included (spec success criteria and quickstart name them); all offline with `fake_claude`.

## Phase 1: Setup

- [X] T001 Write `tools/build_skill_seed.py`: query the public ESCO API (no key) for today's `SKILL_ALIASES` keys, the skills in `seed.py` jobs and the eval datasets, and a curated list of common ICT and business skills; take preferred label, alternative labels, narrower skills (as components, at most 12) and URI; write `app/data/skill_seed.json` with an ESCO attribution line. Run it once and commit the output (research R2)
- [X] T002 Add `skill_normalize` and `skill_match` to `ai_calls.STEPS` in `app/ai_calls.py`

## Phase 2: Foundational

- [X] T003 Add `CompositeSkill` per data-model.md `CompositeSkill` (all fields), `Application.match_data` per data-model.md `Application.match_data`, and `Candidate.consider_other_roles` / `Candidate.consider_other_roles_at` per data-model.md `Candidate` in `app/models.py`; `_ensure_schema` lines for the three columns in `app/main.py` (the new table comes from `create_all`)
- [X] T004 Create `app/skill_library.py`: name folding, `seed_if_empty`, `lookup`, `composites_for`, `update`, `merge`, `remove` (audited), per contracts/matching.md; call `seed_if_empty` at startup
- [X] T005 Create `app/scoring.py` `score_from_matches(match_data, job, parsed)` per research R5 and spec FR-017, FR-010 (inferred 0.5), FR-015 (recency 1.0 to 2 years, -0.1/year, floor 0.5), FR-019 (5 per verified outcome, max 10), FR-020 (severity = points, max 5 each, verified only), FR-012 (fallback 90 -> 100), knockouts; same return shape as `rule_score`; explanation lists every part
- [X] T006 [P] Write `tests/test_scoring_matches.py`: weights and totals, half credit, recency curve values, outcomes cap, deduction only when verified, fallback rescaling, knockout miss -> knocked_out, determinism (same input, same output), parts add up to the score

## Phase 3: User Story 1 - Skills matched by meaning, with proof (P1)

- [X] T007 [US1] Create `app/skill_matching.py`: `match_application` (one `claude_client.structured("skill_match", ...)` call with masked text, job composites, must-haves, title, description; Pydantic output per contracts/matching.md), `verify_quotes` (FR-008 rule: folded case, whitespace and punctuation, at least 3 words or 12 chars; unverified -> "discarded"), FR-010 (no inference from school or employer names alone, stated in the prompt), FR-012a (skills missing from the answer matched by keyword), `keyword_match` fallback (method "keyword"), `ai_calls.record`, `ai_span`
- [X] T008 [US1] Add the `matching` node between `read` and `scoring` in `app/orchestration/processing.py`; `scoring` uses `score_from_matches` with the stored `match_data`; add stage "matching" ("Skill matching") after "read" in `app/progress.py`; audit `skills_matched`
- [X] T009 [P] [US1] Write `tests/test_skill_matching.py` with `fake_claude`: owner's Salesforce example matched through components with quotes; direct match; inferred match at half credit; quote not in the resume discarded; inference from a school name only rejected; skill missing from the answer falls back to keyword; ClaudeError -> keyword method; knockout by meaning; masked text only in the prompt
- [X] T010 [US1] Re-record `tests/data/processing_baseline.json` with `tests/processing_snapshot.py` (stub now returns `skill_match` answers) and update `tests/test_processing_graph.py` for the new node (resume after `matching` re-runs no AI call); update `tests/test_pipeline_failures.py` and other tests that read breakdown keys or weights

## Phase 4: User Story 2 - Job skills normalised to the library (P1)

- [X] T011 [US2] `skill_library.normalize` (gate 1): code lookup first; unknown names -> one `claude_client.structured("skill_normalize", ...)` call with up to 20 string-similar library candidates per name; new composites stored `source=job, reviewed=False`; AI failure keeps names as typed; audit `skills_normalized`
- [X] T012 [US2] Run gate 1 after autofill extraction (`app/job_autofill.py` / autofill route) and in `job_save` (`app/main.py`); jobs saved before the feature are normalised on their next save or re-score (FR-006)
- [X] T013 [US2] "Skills as matched" panel in `app/templates/job_form.html` (composite, components, "new" marker, link to the library)
- [X] T014 [US2] Skills library page: `GET /recruiter/skills`, `POST /recruiter/skills/{key}`, `/merge`, `/{key}/remove` in `app/main.py` and new `app/templates/skills.html`; nav link in `app/templates/app.html`; edits mark reviewed; merges rewrite jobs' lists
- [X] T015 [P] [US2] Write `tests/test_skill_library.py`: seed loads once; lookup by alternative name; normalize merges wordings; unknown name creates a new composite via `fake_claude`; AI failure keeps names; merge rewrites jobs; remove keeps stored matches; audit rows

## Phase 5: User Story 3 - Relevant experience with recency (P1)

- [X] T016 [US3] In `app/skill_matching.py`: roles from the AI answer, dates parsed with `screening.timeline` tokens (`_parse_tok`, `RANGE_RE`), relevant roles' months summed overall and per skill with overlaps once, `last_used` and recency weight per skill; no dates -> stated relevant years, marked (FR-013 to FR-016)
- [X] T017 [P] [US3] Tests in `tests/test_skill_matching.py`: support 6 yrs + data engineer 2 yrs -> about 2 relevant years; overlap once; skill last used 4 years ago -> 0.8; 7+ years -> 0.5; no dates fallback

## Phase 6: User Story 4 - Detailed explanation (P1)

- [X] T018 [US4] Rewrite the score card in `app/templates/application/_overview.html`: parts 50/10/20/10/10 and the deduction adding up to the score; Skills list (match type, component, quotes, inferred-from, half credit); Relevant experience per skill (years, last used, recency weight) with roles counted and not counted; Outcomes; Profile signals; collapsed "not counted" list; keyword-matching note; old applications (no `match_data`) keep today's card with "scored with keyword matching"; bump `?v=` in `app/templates/_head.html` if `style.css` changes
- [X] T019 [P] [US4] Tests in `tests/test_skills_pages.py`: overview shows every part and they add up; not found and discarded shown; fallback note; old application renders

## Phase 7: User Story 5 - Outcomes and profile signals (P2)

- [X] T020 [US5] Outcomes and signals from the AI answer, verified quotes only, stored in `match_data` (in `app/skill_matching.py`); never integrity findings, never reject (FR-019, FR-020)
- [X] T021 [P] [US5] Tests: two verified outcomes -> 10 points; unverified outcome ignored; stuffing severity 3 with verified quote -> -3; signal without verified quote -> 0; no rejection from signals

## Phase 8: User Story 6 - Past applicants with consent (P3)

- [X] T022 [US6] Consent checkbox on `app/templates/job.html` (draft wording, optional, unticked) and `apply` in `app/main.py` stores `consider_other_roles` and time; a later unticked application withdraws it; recruiter "withdraw" action on the candidate page (audited) (FR-024a)
- [X] T023 [US6] "Past applicants who fit" on the recruiter job page (`job_candidates` in `app/main.py`, `app/templates/candidates.html`): consenting candidates only, other jobs, AI-matched, ranked by matched required composites then nice-to-have, top 20 (FR-024, research R7)
- [X] T024 [P] [US6] Tests: only consenting candidates listed; email/upload candidates never; withdrawal removes; deleted candidate never; ranking order

## Phase 9: User Story 7 - Evaluation (P2)

- [X] T025 [US7] Dataset `evals/datasets/skill_matching/v1/` (labelled per job skill: direct, components-only, inferable, absent; fairness pairs; at least 40 resumes, 200 skill labels) with a builder script, and set `evals/sets/skill_matching.py` (metrics `recall_ai`, `recall_keyword`, `recall_gain`, `invented_matches`, `match_stability` over 3 repeats, `fairness_score_gap`), registered in the bench (FR-028)
- [X] T026 [P] [US7] Tests in `tests/test_evals_skill_matching.py` with stubbed calls: metrics computed correctly; dataset validates (`python -m evals cases check`)

## Phase 10: Rollout and polish

- [X] T027 Go-live re-score: in the startup hook in `app/main.py`, once (audit `matching_rollout_rescore`), re-score every open job's applications in the background; skipped with `ATS_RESUME_ON_STARTUP=0`; threshold-review notice on job pages until the job is next saved (FR-024b, FR-021a)
- [X] T028 Run `pytest` (all pass offline); quickstart steps 3-6 live on a throwaway database; record results
  - 2026-12-23: 507 tests pass offline. Live (throwaway DB, real key): the owner's example resume never says "Salesforce"; Salesforce matched through components (record-triggered Flows, permission sets, approval processes) with 3 verified quotes; SQL direct; REST API through components; EU work permit by meaning; 6 relevant years (support role not counted); 1 outcome credited; no signals; score 95, shortlisted automatically. Processing 19 s, AI cost $0.0017 per application (SC-007 met). Gate 1 took 47 s for one unknown skill name (EU work permit) on Save; noted. Fallback, consent and past applicants verified offline only.
- [X] T029 Paid eval run of `skill_matching` (estimate first; owner's OK for the cost); compare with keyword matching against SC-001 to SC-004

## Dependencies

- Phase 1 -> 2 -> US1 -> (US2, US3, US4, US5 in any order) -> US6 -> US7 -> Phase 10.
- T005 before T008; T007 before T016 and T020 (same module, sequential); T010 after T008.

## Parallel opportunities

T006 with T004; T009 with T008; T015 with T013/T014; T017, T019, T021, T024, T026 alongside their stories' code.

## Implementation strategy

MVP: Phases 1-3 (matching with proof and the new score) plus US4's overview, so nothing is scored without being
explained. Then US2 (gate 1 and library), US3, US5, US6, US7, rollout.
  - 2026-12-23: three runs. Run 1 found a dataset bug (job title leaked skill names) and a loose components/inferred rule; run 2 after fixes: recall +54%, stability 83%; run 3 with 3-vote majority matching (after the convergence fixes): recall gain +51%, invented 3.8%, unverified counted 0, stability 90.8%, fairness 90%. Owner accepted the result and the baseline; SC-003/SC-004 recorded as known gaps in spec.md.

## Phase 11: Convergence (ultracode review, 2026-12-23)

- [X] T030 Adversarial review (5 reviewers, 5 verifiers, completeness critic): 48 confirmed findings, 12 requirement gaps (`review012.json` in the session scratchpad)
- [X] T031 Fix workflow in four file-disjoint groups with a verifier each: all findings fixed or justified; majority voting (`ATS_MATCH_VOTES`), verified role dates, stated-years fallback limited to matched skills, keyword path by composite names, word-boundary quotes, discard reasons, breakdown parts that add up, stored use_llm opinion, editable components on the job form, '/' keys on the Skills page, resumable go-live re-score (`ATS_MATCHING_ROLLOUT`), consent audits and withdrawal on repeat applications, past applicants exclude this job's applicants and keyword matches
- [X] T032 Leftovers after verification: gate-1 read lock released before the Claude call (cause of the 47 s save), '.NET' alias no longer matches 'Net revenue', title/employer-only lines rejected as inference evidence, 'sqlite' moved from SQL alias to component, rollout re-scores runs left mid-way; processing baseline re-recorded; 569 tests pass

