# Data model: spec 014

No stored data changes. These are view models built per request by `app/candidate_view.py`.

| View model | Fields |
|---|---|
| Facts | `years` (number or none), `years_source` (`roles`, `stated`, `resume`), `matched` {skill: type}, `required_matched`, `required_total`, `required_missing`, `has_skill_data` |
| Filters | `sort` (`desc`/`asc`/`most_exp`/`least_exp`), `min_score`, `max_score`, `skills` [keys], `match` (`any`/`all`) |
| Timeline row | `title`, `start`, `end` (or present), `months` (or approximate), `skills`, `dates_confirmed`, `overlaps` (bool), `gap_before_months` (only above 3), `findings` |
| Skill row | `skill`, `kind` (required/nice), `type`, `months`, `last_used`, `roles`, `findings` |

## Rules
- A filter value that is not a number, is out of range (score 0-100) or names a skill the job does not
  list is ignored. A minimum above its maximum drops both.
- An application is "hidden for lack of data" when an active filter needs a figure it does not have: no score (score
  filter), no skill data (skill filter).
- Unscored applications sort last in either score direction.
- Experience orders never hide anyone: unknown years come last, and equal years are ordered by higher score.
- A stored entry with no date at all (usually a personal project) is not a timeline row.
- A timeline finding attaches to the rows whose start and end match the roles in its evidence; otherwise it is listed
  above the rows.
- A skill history finding attaches to the skill whose name or alias equals the finding's tool; "total years" findings
  are listed above the list.
