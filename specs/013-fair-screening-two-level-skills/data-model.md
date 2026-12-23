# Data model: Fair screening and a two-level skill model

## Changed

### Job (`jobs`)
| Field | Type | Notes |
|---|---|---|
| `whole_skills` | JSON list of library keys, default `[]` | **New.** Families the recruiter chose to count with all their parts for this job even though some parts are listed separately (FR-011). Added in `_ensure_schema`. |

### CompositeSkill (`composite_skills`): unchanged columns, new rules
- **Family**: `components` non-empty. **Individual skill**: `components == []`.
- Every component must resolve (key or alternative name) to nothing or to an individual skill; never to a family; never to the entry itself (FR-005).
- New entries from gate 1: `components=[]`, `source="job"`, `reviewed=False`.
- "Invented parts" (clean-up): `components` non-empty and `reviewed=False`.

### ScreeningFinding: unchanged schema
- `kind="timeline"` with `evidence.type="overlap"` is no longer created; existing rows are replaced when screening re-runs in the fairness re-score.

### Application.match_data: unchanged shape, new values
- `skills[i].type`: `components` only for families.
- `skills[i].discard_reasons` may contain `counted for <part name>`.
- `match_data.narrowed` (new key, informational): `{family_key: [listed part keys]}` used for this run, shown in the candidate page's score explanation.

## Derived (not stored)

### Effective job skills (`skill_library.effective_job_skills`)
- `kinds`: required / nice / knockout key lists after dropping fully covered families.
- `components`: per key, the parts to match (narrowed for families with listed parts; `[]` for individual skills; a part that is itself a family is passed as a name only, never expanded).
- `narrowed`, `dropped`: for the "Skills as matched" panel and the candidate page.

### Clean-up proposal (`skill_library.cleanup_proposals`)
| Field | Meaning |
|---|---|
| `key`, `name` | the entry |
| `problem` | `chain` (is a family and also a part of a family) or `invented` (AI-made parts, not reviewed) |
| `detail` | plain words, e.g. "is a part of Cloud and has its own parts (BigQuery)" |
| `fix` | the components after the fix (always none: the entry becomes an individual skill) |
| `jobs` | open jobs using the entry |
| `rejected` | last `skill_cleanup_rejected` audit for this key and problem (login, date), if any |

## Audit actions (new)
`job_whole_skill_kept` (job, family, on/off), `skill_cleanup_approved` (key, problem, before → after), `skill_cleanup_rejected` (key, problem), `fairness_rescore_job` (job=id), `fairness_rescore` (counts), `skill_change_refused` (writer, key, reason) for edits refused on recruiter screens.

## State
Fairness re-score: not started → per job done (`fairness_rescore_job`) → done (`fairness_rescore`). A restart continues with the jobs not yet done.
