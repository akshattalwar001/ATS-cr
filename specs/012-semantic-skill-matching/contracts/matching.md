# Contract: skill library and matching modules

## `app/skill_library.py`

```text
seed_if_empty(db) -> int                         # loads app/data/skill_seed.json once
lookup(db, name) -> CompositeSkill | None        # canonical or alternative name, folded
normalize(db, raw_names: list[str]) -> list[str] # gate 1: returns canonical keys; AI only for unknown names
                                                 # (step skill_normalize); AI failure -> names kept as typed
composites_for(db, keys) -> list[dict]           # {key, name, alt_names, components} for matching prompts
merge(db, keep, remove, actor), update(db, key, ..., actor), remove(db, key, actor)   # audited
```

## `app/skill_matching.py`

```text
match_application(db, app, masked_text) -> dict  # gate 2: returns match_data (data-model.md)
    - AI path: one claude_client.structured("skill_match", ...) call, masked text only
    - verify_quotes(match_data, masked_text): drops unverified quotes; a match with none left -> type "none",
      quotes moved to "discarded"
    - roles: dates parsed with screening.timeline date tokens; months summed, overlaps once
    - recency: 1.0 to 2 years since last use, -0.1 per year after, floor 0.5
    - on ClaudeError: keyword_match(...) with method "keyword"
keyword_match(job, masked_text) -> dict          # today's rules, in match_data shape
```

## `app/scoring.py`

```text
score_from_matches(match_data, job, parsed) -> dict   # same return shape as rule_score:
    {score, knocked_out, parsed, breakdown, explanation}
rule_score(masked_text, job)                          # kept for the eval comparison and old callers
```

Weights 50/10/20/10/10, deduction up to 10, keyword fallback rescaled from 90 to 100 (research R5).

## Claude steps

| Step | Tier | Input | Output schema |
|---|---|---|---|
| `skill_normalize` | fast | raw skill names, up to 20 library candidates per name | per name: existing key or new {name, alt_names, components} |
| `skill_match` | fast | masked resume (whole), job composites, must-haves, job title and description | skills, roles, outcomes, signals |

Both: `ai_calls.record` per call, traced with `ai_span`, content recorded only with `ATS_TRACING_CONTENT=1`.
