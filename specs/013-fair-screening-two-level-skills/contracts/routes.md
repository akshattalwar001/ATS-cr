# Contract: routes

All require a recruiter login. Refusals redirect with a notice and change nothing.

| Method | Path | Form | Result | Audit |
|---|---|---|---|---|
| GET | `/recruiter/skills/cleanup` | none | Page listing every proposal (problem, fix, jobs, rejected marker); empty state "The library follows the two-level rule." | none |
| POST | `/recruiter/skills/cleanup/approve` | `key`, `problem` | Applies that one fix if the proposal still exists and the result passes `check_two_levels`; re-scores the open jobs using the entry in the background; redirect `?notice=approved` | `skill_cleanup_approved` |
| POST | `/recruiter/skills/cleanup/reject` | `key`, `problem` | Records the rejection; redirect `?notice=rejected` | `skill_cleanup_rejected` |
| POST | `/recruiter/skills/save` (existing) | as today | Refused with the rule's message when the edit breaks the two-level rule | `skill_change_refused` on refusal |
| POST | `/recruiter/skills/merge` (existing) | as today | Refused when the merged entry breaks the rule | `skill_change_refused` on refusal |
| POST | `/recruiter/jobs/save` (existing) | adds `whole_skills` (one checkbox per narrowed family) | Saves `Job.whole_skills`; panel edits validated by `check_two_levels` (a refused edit re-renders the form with the message) | `job_whole_skill_kept` when it changes |

`/recruiter/skills` gets a link "Library clean-up (N to review)" when proposals exist, and its wording changes from "composite skills / components" to "skill families and their skills".

The job form's "Skills as matched" shows, per narrowed family: "Counted without <parts>, which are listed separately." with a checkbox "Count all its parts anyway"; per dropped family: "Not scored on its own: all its parts are listed separately."
