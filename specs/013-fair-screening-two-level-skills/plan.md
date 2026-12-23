# Implementation Plan: Fair screening and a two-level skill model

**Branch**: `013-fair-screening-two-level-skills` | **Date**: 2026-12-23 | **Spec**: [spec.md](./spec.md)

## Summary

Four changes, all inside the existing modules:

1. **Overlap rule removed** (`app/screening/timeline.py`): `find_issues` stops producing overlap findings. Title regression and jump stay. A second one-time background re-score (`pipeline.fairness_rescore`, modelled on `rollout_rescore`) re-runs `process_application` for every application of every job, so screening re-runs, the stored overlap findings are replaced and the existing `_withdraw_if_basis_gone` withdraws unconfirmed screening rejections with no factual basis left. Switch: `ATS_FAIRNESS_RESCORE` (default on; tests set 0).
2. **Two-level library** (`app/skill_library.py`): one pure validator, `check_two_levels(entries, change)`, used by every write path (gate 1 `_apply`, `update`, `merge`, the job-form panel save in `main.py`, the seed build). Gate 1 no longer asks Claude for components: an unknown skill becomes an individual skill, and seeded entries are no longer "filled" with components (`_needs_components` and the fill branch removed). Matching reads the library through `composites_for`, which flattens any remaining chain (a part that is itself a family is treated as an individual skill, FR-016).
3. **No double counting** (`app/skill_library.effective_job_skills`, `app/skill_matching.py`): per job, a family whose parts are listed separately is narrowed to its remaining parts (or dropped when none remain), unless the recruiter kept it whole (`Job.whole_skills`, a new JSON column). Matching uses the effective lists and narrowed components. After verification, a family's quotes that are also the quotes of a separately listed part are discarded with the reason "counted for <part>", so one line credits one skill. An individual skill reported as `components` is recorded as `direct` (FR-009); credit is unchanged because both earn full credit.
4. **Clean-up page** (`/recruiter/skills/cleanup`): proposals are computed from the library on each view (chains: remove the inner family from the outer one; AI-invented parts: entries with parts and `reviewed=False` become individual skills). Approve and Reject are POSTs, audited; an approval applies one change and re-scores the open jobs that use the entry in the background.

## Technical Context

**Language/Version**: Python 3.11+ (existing)

**Primary Dependencies**: FastAPI, SQLAlchemy, Jinja2, Pydantic, Anthropic SDK through `app/claude_client.py` (existing; nothing new)

**Storage**: SQLite / Postgres via SQLAlchemy; one new column `jobs.whole_skills` (JSON list), added in `_ensure_schema`. No new table: clean-up decisions live in `AuditLog`.

**Testing**: pytest, offline (`fake_claude` fixture, Graph stubbed)

**Target Platform**: single-worker FastAPI server

**Project Type**: server-rendered web application

**Performance Goals**: no change to per-resume time; the one-time re-score costs one normal re-score per application (demo: about 77 applications)

**Constraints**: masked text only for AI; score stays deterministic from stored matches; never block saving a job or scoring on an AI failure

**Scale/Scope**: library about 120 entries, a handful of jobs; validator is O(entries)

## Constitution Check

| Principle | Check | Result |
|---|---|---|
| I. Masked data only | No new AI input; gate 1 sends skill names only, matching still gets masked text | Pass |
| II. Automated decisions limited and overturnable | Removes one rejection reason; withdrawal of unconfirmed rejections uses the existing audited path; confirmed or human decisions untouched | Pass |
| III. Explainable, safe scoring | Score still fixed rules over quote-verified stored matches; "through components" now only for families; dropped quotes keep a reason shown on the candidate page | Pass |
| Audit | `job_whole_skill_kept`, `skill_cleanup_approved`, `skill_cleanup_rejected`, `fairness_rescore_job`, `fairness_rescore`, existing `screening_rejection_withdrawn` | Pass |
| Offline tests, thin network modules | No new network calls | Pass |

Post-design re-check: Pass (no new principle touched by the design).

## Project Structure

### Documentation (this feature)

```text
specs/013-fair-screening-two-level-skills/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── library-rules.md
│   └── routes.md
└── checklists/requirements.md
```

### Source Code (repository root)

```text
app/
├── screening/timeline.py        # overlap rule removed
├── skill_library.py             # check_two_levels, effective_job_skills, cleanup_proposals, gate 1 without components
├── skill_matching.py            # effective lists, narrowed components, one-line-one-skill, individual -> direct
├── pipeline.py                  # fairness_rescore (one-time, resumable)
├── models.py                    # Job.whole_skills
├── main.py                      # _ensure_schema line, startup switch, cleanup routes, panel validation, keep-whole
└── templates/
    ├── job_form.html            # narrowing notes + "Count all its parts" toggle in "Skills as matched"
    ├── skills.html              # wording: families and individual skills; link to clean-up
    └── skills_cleanup.html      # new
tools/build_skill_seed.py        # refuses a seed that breaks the two-level rule
tests/                           # test_timeline_overlap, test_skill_levels, test_double_count, test_skill_cleanup, test_fairness_rescore
evals/                           # skill_matching and screening cases updated
```

**Structure Decision**: existing single-project layout; no new module (the rules belong with the library).

## Complexity Tracking

None.
