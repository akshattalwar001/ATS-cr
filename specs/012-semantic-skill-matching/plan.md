# Implementation Plan: Semantic Composite-Skill Matching

**Branch**: `012-semantic-skill-matching` | **Date**: 2026-12-23 | **Spec**: [spec.md](./spec.md)

## Summary

A shared composite-skill library (seeded once from ESCO, grown by jobs, editable on a new Skills page) becomes the
vocabulary of every job: gate 1 normalises job skills to library keys on Fill the form and Save (code lookup
first, one Claude call only for unknown names). Gate 2 is a new **Skill matching** step in the processing graph:
one Claude call reads the whole masked resume and returns, per job skill, direct / through components / inferred
/ none with quotes, plus role relevance, outcomes and profile signals. Code verifies every quote, computes months
and recency from dated roles, stores it all as `Application.match_data`, and a new deterministic
`score_from_matches` applies the amended weights (50/10/20/10/10, deduction ≤ 10, inferred half credit). Keyword
matching is the fallback. The candidate overview explains every point; the job page lists consenting past
applicants who fit; a careers checkbox records that consent; open jobs are re-scored once at go-live; a new eval
set measures recall, invented matches, stability and fairness. See [research.md](./research.md).

## Technical Context

**Language/Version**: Python 3.12
**Primary Dependencies**: FastAPI, SQLAlchemy, Jinja2, `anthropic` via `app/claude_client.py`, LangGraph
(processing graph from spec 011). No new runtime dependency; `tools/build_skill_seed.py` uses `httpx` (present).
**Storage**: SQLite/Postgres; new table `composite_skills`; new columns `Application.match_data`,
`Candidate.consider_other_roles`, `Candidate.consider_other_roles_at` ([data-model.md](./data-model.md)).
**Testing**: pytest offline (`fake_claude` fixture); seed file committed; eval set for live quality.
**Target Platform**: single-worker FastAPI server.
**Project Type**: server-rendered web app.
**Performance Goals**: median processing under 1 minute; under 1 cent of AI per application (SC-007).
**Constraints**: masked text only; quotes verified in code; deterministic score from stored matches; AI failure
falls back to keywords; tests offline; only `app/claude_client.py` imports `anthropic`.
**Scale/Scope**: thousands of applications per job; library of a few hundred to a few thousand composites.

## Constitution Check (3.3.0)

| Principle | Design | Result |
|---|---|---|
| I. Masked data only | `skill_match` gets `mask_identity()` text; `skill_normalize` gets job skill names only; quotes stored are masked text | Pass |
| II. Automated decisions | Shortlist and integrity rejection rules unchanged, applied to the new score; marked, audited, overturnable; signals never reject | Pass |
| III. Explainable, safe scoring (amended) | Every match stored with code-verified quotes; unverified discarded; `score_from_matches` deterministic; weights 50/10/20/10/10/−10; keyword fallback; knockout miss → review | Pass |
| IV. Failures never block | `ClaudeError` → keyword fallback in matching; gate 1 failure keeps names as typed; thin module `claude_client` | Pass |
| V. Resume-blind interviews | Untouched (interview grading never sees match data) | Pass |
| VI. Audited | New audit actions for normalisation, library edits, matching, rollout | Pass |
| Data protection | Past-applicant reuse only with explicit opt-in consent; deleted candidates never shown | Pass |

No violations.

## Project Structure

```text
specs/012-semantic-skill-matching/  plan.md research.md data-model.md quickstart.md contracts/ checklists/ tasks.md
app/
├── data/skill_seed.json            # NEW, generated from ESCO by tools/build_skill_seed.py, committed
├── skill_library.py                # NEW: seed, lookup, normalize (gate 1), merge/update/remove
├── skill_matching.py               # NEW: match_application (gate 2), verify quotes, roles/months/recency, keyword fallback
├── scoring.py                      # score_from_matches (new weights); rule_score kept
├── orchestration/processing.py     # new "matching" node; scoring node uses match_data
├── progress.py                     # "matching" stage
├── job_autofill.py / main.py       # gate 1 on autofill and save; Skills page routes; past applicants; consent; go-live re-score
├── ai_calls.py                     # steps skill_normalize, skill_match
├── models.py                       # CompositeSkill; Application.match_data; Candidate consent fields
└── templates/                      # job_form.html (panel), skills.html (new), job.html (past applicants),
                                    # careers job page (checkbox), application/_overview.html (breakdown)
tools/build_skill_seed.py           # NEW (network, run by hand)
evals/sets/skill_matching.py + evals/datasets/skill_matching/v1/   # NEW eval set
tests/ test_skill_library.py, test_skill_matching.py, test_scoring_matches.py, test_skills_pages.py (new)
```

**Structure Decision**: two new thin modules next to the existing pipeline modules; no new packages.

## Complexity Tracking

None.
