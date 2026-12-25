---
paths:
  - "app/skill_library.py"
  - "app/skill_matching.py"
  - "app/scoring.py"
  - "tools/build_skill_seed.py"
  - "app/data/**"
---

# Skill library and matching (`app/skill_library.py`, `app/skill_matching.py`, specs/012)

- **Two levels only** (specs/013): an entry is a family (has parts) or one single skill; a part is never a family (`check_two_levels`, used by edit, merge, the job form and the seed build; refusals audited `skill_change_refused`). Gate 1 adds an unknown skill with no parts. `job_composites` narrows a family whose parts the job lists separately (undo: `Job.whole_skills`), and one resume line counts for one skill. `/recruiter/skills/cleanup` proposes fixes for older entries; nothing changes until approved.
- **Library**: table `composite_skills` (key, name, alternative names, components, source `seed|job|recruiter`, ESCO URI, reviewed). Seeded from `app/data/skill_seed.json` (built by `tools/build_skill_seed.py` from ESCO plus our aliases; ESCO lacks vendor products such as Salesforce). Jobs store library keys in `required_skills`, `nice_skills`, `knockouts`. Page `/recruiter/skills`: search, edit, merge, remove (audited).
- **Gate 1** `skill_library.normalize`: code lookup first; one Claude call (step `skill_normalize`) only for unknown names, which become new single skills (`reviewed=False`). AI failure keeps names as typed.
- **Gate 2** `skill_matching.match_application`: one Claude call (step `skill_match`) on the whole masked resume returns per job skill `direct|components|inferred|none` with quotes, dated roles and the skills each shows, outcomes and stuffing/incoherence signals. Code verifies every quote (lower-cased, punctuation folded, at least 3 words or 12 chars) and discards unverified ones; months per skill from dated roles with recency (full to 2 years, then -10%/year, floor 50%). Stored as `Application.match_data`. AI failure: `keyword_match` (method `keyword`); a skill the AI leaves out is matched by keywords.
- **Score** `scoring.score_from_matches` (deterministic from stored matches): required 50, nice-to-have 10, relevant experience 20, education 10, outcomes 10 (5 per verified outcome), minus up to 10 (signal severity, verified only); inferred matches half credit; keyword fallback rescales the 90 assessed points to 100. `rule_score` stays for comparison.
- **Past applicants**: the recruiter job page lists applicants to other jobs who ticked "consider me for other roles" on the careers form and whose stored AI matches cover the job (`past_applicants_who_fit`); recruiters can withdraw that consent (audited).
- **Fairness re-score** (specs/013): once (`fairness_rescore`), every application of every job is re-scored at startup so overlap-only rejections are withdrawn; `ATS_FAIRNESS_RESCORE=0` turns it off (tests set 0).
- **Go-live**: once (`matching_rollout_rescore`), open jobs are normalised, re-scored and flagged `threshold_review_due` until saved.
