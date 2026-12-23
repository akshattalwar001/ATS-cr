# Research: Fair screening and a two-level skill model

## R1. How overlap rejections are withdrawn
- **Decision**: Remove the overlap block from `timeline.find_issues` and re-run the full pipeline for every application once (`pipeline.fairness_rescore`). Screening re-stores findings per check, so the old overlap findings disappear; `store_and_decide` already calls `_withdraw_if_basis_gone`, which withdraws an unconfirmed screening rejection (`rejection_state="awaiting_confirmation"`) when no factual finding remains, and audits `screening_rejection_withdrawn`.
- **Rationale**: Reuses the audited, constitution-approved withdrawal path (Principle II); no special-case data surgery.
- **Alternatives**: Delete overlap findings with a SQL clean-up and re-run only screening: faster and cheaper, but bypasses the pipeline, leaves scores computed under the old skill rules, and needs a second withdrawal code path. Rejected.

## R2. Re-score start and cost
- **Decision**: Automatic, once, in the background at the next start, after `resume_unfinished` and `rollout_rescore` (owner, clarify). Resumable per job through audit markers `fairness_rescore_job` / `fairness_rescore`, like spec 012. All jobs, open and closed (spec: "every job"). Switch `ATS_FAIRNESS_RESCORE=0` (tests). Each job is first normalised (`normalize_job_skills`) so it is matched under the new skill rules.
- **Cost**: one normal re-score per application (matching votes, plausibility, review). Demo: about 77 applications.
- **Alternatives**: recruiter button (owner chose automatic).

## R3. Where the two-level rule lives
- **Decision**: One pure function `skill_library.check_two_levels(entries: dict[key, components], change) -> list[str]` returning problems in plain words. Every writer calls it before writing: gate 1 `_apply`, `update`, `merge`, the job-form panel save, cleanup approval, and the seed build (`tools/build_skill_seed.py` imports it and refuses to write).
- A component name "is a family" when it resolves (key or alternative name, via `_index_rows`) to an entry that has components.
- **Rationale**: one rule, unit-testable without a database.

## R4. Gate 1 without invented parts
- **Decision**: Remove `new_components` from the Claude schema and prompt and drop the "fill seeded entries" branch (`_needs_components`). An unknown name is still mapped to an existing entry when Claude says it is the same skill; otherwise it becomes an individual skill (`components=[]`, `source=job`, `reviewed=False`). AI failure: names kept as typed (unchanged).
- **Alternatives**: keep proposing components but call them "concepts" (stored separately as hints): adds a field and prompt surface the owner did not ask for. Concepts are already recognised by Claude from its own knowledge (the matching prompt asks for concrete features of a skill). Rejected for now.

## R5. Individual skills and "through components"
- **Decision**: In `verify_skills`, an entry for a skill whose effective components are empty with type `components` is stored as `direct` (`ai_type` keeps what the AI said). Matching prompt: for a skill with no components, a concrete feature or sub-technology of it counts as direct.
- **Rationale**: FR-009 without changing credit (`CREDIT` gives direct and components full credit), so existing scores move only where double counting is removed.

## R6. No double counting
- **Decision**: `skill_library.effective_job_skills(db, job) -> {kinds: {required/nice/knockout: [keys]}, components: {key: [parts]}, narrowed: {family: [listed parts]}, dropped: {family: [listed parts]}}`. A family is narrowed when any of its parts (resolved through the index) is listed in any of the job's lists, unless the family is in `Job.whole_skills`; dropped when no parts remain. Matching (`match_application`, `keyword_match`, `verify_skills`) and the "Skills as matched" panel use it. After verification, a narrowed family's quotes that equal (normalised) a quote of a separately listed part's entry are discarded with reason `counted for <part name>`; if none remain, its type becomes `none` (or `inferred` if verified inference lines remain).
- **Storage**: only the recruiter's undo (`Job.whole_skills`); narrowing itself is recomputed, so library edits take effect on the next re-score without data migration. The stored `match_data` holds the result, so scoring stays deterministic.
- **Alternatives**: rewrite the job's stored lists at save (narrowing frozen in data): drifts from the library and needs migration on every library edit. Rejected.

## R7. Clean-up proposals
- **Decision**: Computed on each view by `skill_library.cleanup_proposals(db)`:
  - **chain**: family B is a part of a reviewed family A → fix: empty B's components, so B is one indivisible part of A (owner, analyze).
  - **invented parts**: entry with components and `reviewed=False` (job-made, or seeded entries whose parts gate 1 filled) → fix: components emptied.
  Each proposal lists the open jobs using the entry. Approve applies the single change through `update`-style code, audits `skill_cleanup_approved` (key, problem, change), and re-scores the open jobs using the entry (background, same as the Re-score button). Reject audits `skill_cleanup_rejected`; the entry stays listed, marked "rejected on <date> by <login>: fix it by hand".
- **Rationale**: no new table; the proposal is a pure function of the library; decisions are in the append-only audit log.
- **Alternatives**: a `skill_cleanup` table with states: more schema for a one-time job. Rejected.

## R9. Title checks and the seed (analyze)
- Title checks: each ranked role is compared with its predecessor, the latest-ending earlier role that overlaps it by at most one month; a drop is skipped when a role overlapping the later one has a comparable level. A concurrent contract can never trigger.
- Seed: `tools/build_skill_seed.finalize` empties the components of every entry that is a part of another family; `app/data/skill_seed.json` is regenerated offline. Matching still credits a concrete sub-technology (PostgreSQL for SQL) as direct.

## R8. Evaluation sets
- **Decision**: add cases to `evals/datasets/skill_matching` (family + listed part credits once; individual skill never `components`) and `evals/datasets/screening` (overlapping full-time roles → no finding). Run `python -m evals cases check` (no model calls) in tests; a real run is the owner's choice (costs money).
