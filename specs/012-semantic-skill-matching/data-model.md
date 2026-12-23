# Data Model: Semantic Composite-Skill Matching

## CompositeSkill (new table `composite_skills`)

| Field | Type | Rules |
|---|---|---|
| `id` | int PK | |
| `key` | string(120), unique | canonical name, lower-case, punctuation folded; what jobs store |
| `name` | string(120) | display name |
| `alt_names` | JSON list[str] | alternative names (lower-case), deduplicated |
| `components` | JSON list[str] | component skills, 0-20 |
| `source` | string(10) | `seed`, `job` or `recruiter` |
| `esco_uri` | string(200) | empty when not from ESCO |
| `reviewed` | bool | `False` for AI-created entries until a recruiter saves them |
| `created_at`, `updated_at` | datetime | |

- Seeded from `app/data/skill_seed.json` when the table is empty.
- Merge: jobs' skill lists are rewritten to the kept `key`; the removed entry's names join the kept one's `alt_names`.
- Remove: jobs keep the name as a plain skill (matched as its own words); stored matches are never deleted.

## Job (changed meaning, no new column)

- `required_skills`, `nice_skills`, `knockouts`: lists of `CompositeSkill.key` after normalisation (gate 1).
  Names not in the library (AI unavailable at save) stay as typed and are matched as plain skills.

## Candidate (two new columns)

| Field | Type | Default |
|---|---|---|
| `consider_other_roles` | bool | `False` |
| `consider_other_roles_at` | datetime, nullable | `None` |

`_ensure_schema` lines for both.

## Application (one new column)

`match_data` JSON, nullable (None = scored before this feature):

```text
{
  "version": 1,
  "method": "ai" | "keyword",
  "skills": [ { "skill": key, "kind": "required"|"nice"|"knockout",
                "type": "direct"|"components"|"inferred"|"none",
                "component": str, "quotes": [str], "inferred_from": [str],
                "verified": bool, "discarded": [str] } ],
  "roles": [ { "title": str, "date_text": str, "start": [y, m|null], "end": [y, m|null] | null,
               "relevant": bool, "skills": [key], "quote": str, "months": int } ],
  "experience": { "overall_months": int,
                  "per_skill": { key: { "months": int, "last_used": [y, m|null], "recency": float } } },
  "outcomes": [ { "quote": str, "need": str, "verified": bool } ],
  "signals": [ { "kind": "stuffing"|"incoherence", "reason": str, "severity": 0-5, "points": float } ],
  "not_assessed": [ "outcomes", "signals" ]          # keyword fallback only
}
```

- Quotes are from the identity-masked text only. No names, emails or phones.
- `breakdown` (existing JSON) gains `outcomes`, `deduction`, `method` and keeps `required`, `nice`, `experience`,
  `education`, `required_missing`, `knockouts_missing`.

## AICall / tracing (changed lists)

- New steps in `ai_calls.STEPS`: `skill_normalize`, `skill_match` (Quality page shows them).

## AuditLog (new actions)

| Action | Detail |
|---|---|
| `skills_normalized` | job id, counts: matched in library / new composites |
| `skill_library_edited`, `skill_library_merged`, `skill_library_removed` | composite key(s) |
| `matching_rollout_rescore` | number of open jobs queued (written once) |
| `skills_matched` | `method=ai|keyword`, counts per match type, discarded count |

## Progress stages (changed)

`progress.STAGES` gains `matching` ("Skill matching") after `read`.
