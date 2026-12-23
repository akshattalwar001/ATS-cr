# UI contract: spec 014

## GET /recruiter/jobs/{id}
Existing `view` and `upload_error`, plus (all optional, all combine):

| Parameter | Values |
|---|---|
| `sort` | by score: `desc` (default), `asc` |
| `exp` | between equal scores, by experience: `most` (default), `least` |
| `min_score`, `max_score` | 0-100 |
| `skill` | repeatable; a skill key listed by the job (required or nice-to-have) |
| `match` | `any` (default), `all` |

The filter form submits by GET and keeps `view`. Tab links keep the filters. "Clear filters" keeps only `view`.
Always 200 for an existing job, whatever the parameter values.

## GET /recruiter/applications/{id}?tab=…
Same tab keys and audit entries as today. `timeline` and `skill_history` always render their data plus the check
status and findings. All POST routes and their form fields are unchanged.

## New job page
The "Fill the form" button still posts to `/recruiter/jobs/autofill` with `formaction`. With scripting on, the click
shows a spinner and "Reading the posting…", disables the button and blocks further submits until the page changes.
