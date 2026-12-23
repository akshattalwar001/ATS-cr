# Contract: two-level library rules and effective job skills

## check_two_levels(entries) -> list[str]
- `entries`: `{key: {"name": str, "alt_names": [...], "components": [...]}}`: the library, or the library with a proposed change applied.
- Returns plain-language problems, empty when valid:
  - "<Name> lists <part>, which has its own parts (<p1>, <p2>). A part must be a single skill."
  - "<Name> lists itself as a part."
  - "<Name> is a part of <Family>, so it cannot have parts of its own."
- Pure; no database access. Used by gate 1 `_apply` (new entries never have parts), `update`, `merge` (on the merged result), the job-form panel save, clean-up approval and `tools/build_skill_seed.py` (refuses to write the seed).
- Validation is about the change being made: a writer refuses only when its change adds a problem; problems already in the library (before the clean-up) do not block unrelated edits.
- Writers on recruiter screens show the first problem as the page notice and save nothing (audited `skill_change_refused`).

## effective_job_skills(db, job) -> dict
- Input: the job's three lists (library keys), `job.whole_skills`, the library.
- For each family F in any list: `listed` = the parts of F that resolve to a key listed anywhere in the job. If `listed` is non-empty and F is not in `whole_skills`: `components[F] = F.components - listed`; if that is empty, F is dropped from its list and recorded in `dropped`.
- A component resolving to a family is passed to matching as a plain name (never expanded).
- Deterministic for the same job and library.

## Matching changes (skill_matching)
- `match_application`, `keyword_match` and `verify_skills` take their skill lists and components from `effective_job_skills`.
- An individual skill (effective components empty) reported as `components` is stored as `direct`; `ai_type` keeps the AI's answer.
- One line, one skill: for each narrowed family, quotes (normalised) equal to a kept quote of a separately listed part of it are discarded with reason `counted for <part name>`; the type falls to `inferred` if verified inference lines remain, else `none`.
- `match_data.narrowed` records the narrowing used.

## Gate 1 (normalize_fields)
- Claude schema: `raw`, `existing_key`, `new_name`, `new_alt_names` (no components). Prompt: "If none means the same skill, propose it as one new skill; do not break it into parts."
- No component filling for seeded entries.
