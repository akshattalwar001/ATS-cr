# Contracts: Fetch Email Resumes by Job (spec 009)

## HTTP: `POST /recruiter/fetch-email` (changed)

Login required, as today. Form fields:

| Field | Values | Default when missing |
|---|---|---|
| `job` | `all` or an open job id | `all` (the panel always sends one; its select defaults to the first open job) |
| `limit` | integer 1–100 | 10 |

Responses:
- **303 → `/recruiter/runs/{id}`**: the run started. If a run is already going, this redirects to that run and starts nothing new.
- **303 → `/recruiter?fetch_error=<code>`**: rejected before any mailbox access. The codes are:
  - `no_open_jobs`
  - `job_closed`: the job is closed, deleted or not a number
  - `bad_limit`: not a whole number from 1 to 100

## HTTP: `GET /recruiter` (changed)

- Renders the fetch panel with the open jobs and "All open jobs".
- With `fetch_error` set, the panel renders open and shows the matching message.

## Python: `app.job_match`

```text
normalise(text) -> list[str]                     # raw words after stopwords; folding done separately
match(subject: str, jobs: list[Job]) -> MatchResult | None
```

- Pure, no DB and no network.
- Ranking is by exact words, then close words, then lowest job id.

## Python: `app.email_intake`

```text
match_job(db, subject) -> Job | None              # unchanged signature; uses job_match
match_job_detail(db, subject) -> MatchResult | None
ingest_message(db, msg, attachments, run_id=None, on_created=None, match=None) -> dict
poll_mailbox(mark_read=True, run_id=None, on_retrieved=None, on_created=None, on_result=None,
             job_id=None, limit=None, scan=None) -> list[dict]
```

- With `job_id=None, limit=None, scan=None`, it behaves as today for every matched email. The exception is the R3 order change: subject matching now happens before the resume check, and no-match emails are not downloaded.
- New result statuses are `other_job` and `left_at_limit`. Neither is marked read.

## Python: `app.graph_client`

```text
iter_unread(max_items: int) -> Iterator[dict]    # newest first, lazily paged; group mode supported
```

## CLI

`python -m app.email_intake poll` is unchanged: all open jobs, no limit, reading `GRAPH_FETCH_LIMIT`.
