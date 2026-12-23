# Research: Semantic Composite-Skill Matching

## R1. Where composite skills live

- **Decision**: A new table `composite_skills` is the shared library (canonical name, display name, alternative
  names, component skills, source `seed|job|recruiter`, ESCO URI, reviewed flag). Jobs keep their existing
  `required_skills`, `nice_skills` and `knockouts` lists, but each entry becomes a **canonical composite name**.
- **Rationale**: Every existing caller (form CSV fields, interview posting block, evals, rule score) keeps working
  with lists of names; definitions are looked up by name. One library makes matches comparable across jobs, which
  past-applicant matching needs (Assumption 1 of the spec).
- **Alternatives**: per-job composite definitions (no cross-job comparison); a separate job-skill join table
  (larger change for no user-visible gain).

## R2. Seeding from ESCO

- **Decision**: A one-off script `tools/build_skill_seed.py` queries the public ESCO API (no key) for the skills
  this ATS uses (today's 41 `SKILL_ALIASES` keys plus the skills in the demo and eval jobs, plus a curated list of
  common ICT and business skills), and writes `app/data/skill_seed.json`: preferred label, alternative labels,
  narrower skills (as components) and the ESCO URI, with attribution. The file is committed; the app reads it on
  startup when the library is empty. No network at runtime; tests use the file.
- **Rationale**: Industry advice is to start from one standard taxonomy (Lightcast or ESCO); ESCO is free open EU
  data with alternative labels and a skill hierarchy (narrower skills) that maps to "components".
- **Checked 2026-12-23**: the ESCO API answers without a key and returns preferred and alternative labels (e.g.
  "Python (computer programming)" with "Python3", "Py3K") and hierarchy links, but has **no skill for many vendor
  products** (a search for "Salesforce" returns nothing). Vendor composites such as Salesforce are therefore created
  at gate 1 by the normalisation step (R3) when a job first uses them, then reused.
- **Alternatives**: Lightcast Open Skills (free, but its classification API needs an account); importing all of
  ESCO (about 13,000 skills, mostly irrelevant noise); no seed (the library starts empty and inconsistent).

## R3. Gate 1: normalising job skills

- **Decision**: `app/skill_library.py` `normalize(raw_names) -> list[NormalizedSkill]`. Code first: exact match on
  canonical or alternative names (case and punctuation folded). Remaining names go to one Claude call
  (`skill_normalize`, fast tier, structured) with the closest library entries (by string similarity, at most 20 per
  name): the model picks an existing composite or proposes a new one with 3-8 components. New composites are
  stored with `source=job`, `reviewed=False`. Runs after autofill extraction and on job save.
- **Rationale**: Most skills resolve in code with no cost; the AI handles wording the library does not know yet.
- **Alternatives**: always ask the AI (cost and inconsistency); embeddings (no embeddings provider in the stack;
  string candidates plus the AI is enough at this scale).

## R4. Gate 2: matching a resume

- **Decision**: One Claude call per application (`skill_match`, fast tier, structured, masked text only, the whole
  text) with the job's composites (name, alternative names, components), must-haves, and the job's needs (title,
  description). It returns: per job skill `{type: direct|components|inferred|none, quotes[], inferred_from[],
  component}`; per dated role `{title, date_text, relevant, skills[], quote}`; outcomes `{quote, need}`; profile
  signals `{kind: stuffing|incoherence, reason, severity 0-5}`.
  Code then: verifies every quote and inferred-from line against the masked text (normalised whitespace and case;
  a match with no verified quote is discarded and kept as `discarded`); parses role dates with the timeline date
  tokens; sums months per skill and overall (overlaps once); computes recency weights; stores everything as
  `Application.match_data`.
- **Rationale**: One call keeps cost under a cent (Haiku 5.5: about 4k input and 1-2k output tokens is well under
  $0.001). Code-side verification satisfies constitution III. Dates parsed by code keep months exact.
- **Alternatives**: one call per skill (cost, latency); letting the AI compute years (not deterministic,
  arithmetic errors seen in the review eval).

## R5. Score from stored matches

- **Decision**: `scoring.score_from_matches(match_data, job, parsed)`, deterministic:
  - Credit per skill: direct or components 1.0, inferred 0.5, none 0.
  - Required 50 × mean credit; nice-to-have 10 × mean credit (empty lists give full points, as today).
  - Relevant experience 20: for each required skill, `min(1, years × recency_weight / min_years)`; mean over
    required skills; with no required skills, overall relevant years. `recency_weight` = 1.0 if last used within
    2 years, then minus 0.1 per year, floor 0.5. With `min_years` 0, full points.
  - Education 10: unchanged rule.
  - Outcomes 10: 5 per verified outcome, at most 10.
  - Deduction: stuffing severity and incoherence severity, each mapped to 0-5 points, total at most 10; score never
    below 0.
  - Knockout missed: any must-have with type `none` (or only unverified quotes) → `knocked_out=True` (routes to
    review, as today).
- **Keyword fallback** (AI unavailable): match_data built by code with `method=keyword`: skills matched by today's
  `_skill_in_text`, the quote being the resume line that contains the word; every dated role counts as relevant for
  overall years (today's behaviour) with recency from its end date; outcomes and signals `not assessed`. The score
  then rescales the four assessed parts (50+10+20+10 = 90) to 100, so fallback scores are on the same scale as
  today's and are not penalised for missing parts. The page says keyword matching was used.
- **Rationale**: Matches the approved weights and clarifications; every number traceable.

## R6. Processing graph

- **Decision**: New node `matching` between `read` and `scoring` in `app/orchestration/processing.py`, with its own
  progress stage "Skill matching" (added to `progress.STAGES` after "read"). `scoring` reads `match_data` from the
  application. The checkpoint state does not change (match data lives in the database row).
- **Rationale**: Keeps the resumable-graph guarantees of spec 011; a crash after matching resumes at scoring
  without a second AI call.

## R7. Past applicants

- **Decision**: On the job page, a "Past applicants who fit" section computed on view: applications to other jobs
  whose candidate has `consider_other_roles=True` and whose `match_data.method == "ai"`, ranked by the number of
  this job's required composites they matched (verified, direct or components first), then nice-to-have, top 20.
  No AI call.
- **Rationale**: Stored, normalised matches make this a database query; consent limits it (Clarify Q1).

## R8. Consent checkbox

- **Decision**: `Candidate.consider_other_roles` (bool) and `consider_other_roles_at`. Careers form adds an optional,
  unticked checkbox; email and upload candidates stay `False`. A candidate applying again updates the choice.

## R9. Go-live re-score

- **Decision**: In the startup hook (after spec 011's resume), if no `AuditLog` row with action
  `matching_rollout_rescore` exists, write it and re-score every open job's applications in the background thread,
  one at a time, through `pipeline.process_application`. Skipped with `ATS_RESUME_ON_STARTUP=0` (tests).

## R10. Evaluation

- **Decision**: New set `skill_matching` (dataset `evals/datasets/skill_matching/v1`) with labelled resumes per job
  skill: present directly, present through components only, inferable, absent; plus fairness pairs (same resume,
  different name, gender and age signals, already masked) and repeats. Metrics: `recall_ai`, `recall_keyword`,
  `recall_gain`, `invented_matches` (counted only if verified, should be 0), `match_stability` (agreement across 3
  repeats), `fairness_score_gap` (share of pairs within 2 points). Targets from the spec's success criteria.
- **Rationale**: SC-001 to SC-004 need measurement; reuses the bench (spec 005).

## R11. Library page

- **Decision**: `/recruiter/skills`: list composites (search, filter "new, not reviewed"), edit display name,
  alternative names, components; merge two composites (jobs' lists are rewritten to the kept name); remove (jobs
  keep the name as a plain skill). Every change audited (`skill_library_edited`, `skill_library_merged`,
  `skill_library_removed`).
