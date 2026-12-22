# Data Model: Fetch Email Resumes by Job (spec 009)

No new tables. Each new column gets an `_ensure_schema` line in `app/main.py`.

## Application (existing, `applications`)

| Field | Type | Default | Set by | Meaning |
|---|---|---|---|---|
| `job_match` | String(8) | `''` | email intake | `exact` or `close`. Empty for careers-form applications and for older rows. |
| `match_subject` | String(255) | `''` | email intake | The email subject the job was matched from, cut to 255 characters. |

Rule: the candidate page shows "Matched by close subject: `match_subject`" only when `job_match == "close"`.

## ProcessingRun (existing, `processing_runs`)

These fields go into the existing JSON columns, so no schema change is needed:

- `retrieve` gains:
  - `job_id` (int or null = all open jobs)
  - `job_title` (shown text)
  - `limit` (int or null for the CLI)
  - `scanned` (emails read)
  - `ceiling_hit` (bool)
- `tally` gains these outcomes:
  - `other_job`: matched a different open job, left unread
  - `left_at_limit`: in scope but not handled because the count was reached. Only the in-scope emails already read are counted; the fetch does not read further to count more.
- `items` rows gain `match` (`exact`/`close`) for ingested and duplicate rows.

## Fetch request (form, not stored)

| Field | Rule |
|---|---|
| `job` | `"all"` or the id of a job with `is_open`. Anything else is rejected (FR-012). |
| `limit` | Whole number from 1 to 100, default 10. Anything else is rejected (FR-012). |

## Match result (in memory, `app/job_match.py`)

`MatchResult(job, kind, exact, close)` holds:
- `kind`: `exact` when the winner had the strictly highest exact word count, otherwise `close`
- `exact`, `close`: the winner's exact and close word counts
