---
paths:
  - "app/email_intake.py"
  - "app/graph_client.py"
  - "app/job_match.py"
  - "app/runs.py"
---

# Email intake

- `graph_client.py` holds every live Graph call. It supports app-only auth (default) or delegated device-code auth, and returns plain dicts.
- `ingest_message()` works on those dicts plus downloaded attachments, so it is unit-tested offline (`tests/test_email_intake.py`). `poll_mailbox()` is the only function that talks to Graph.
- Outcomes per message: `ingested`, `no_resume`, `no_job_match`, `duplicate`, `already_seen`, `error`, plus `other_job` and `left_at_limit` (specs/009, both left unread). Emailing a resume counts as implied consent.
- `graph_client.iter_unread_pages(max_items)` reads unread mail lazily, one page of 50 at a time. `poll_mailbox(job_id, limit, scan, summary)` uses it; tests stub it (and `tests/conftest.py` clears the Graph settings so an unstubbed call can never reach the real mailbox).
- `GRAPH_MAILBOX_TYPE=mailbox` (default) reads `/users/{mailbox}/mailFolders/...`. `group` is for a Microsoft 365 Group inbox:
  - It reads `/groups/{id}/threads?$expand=posts` and needs delegated `Group.Read.All`.
  - Posts have no read flag, so `mark_read()` does nothing and repeat fetches are prevented only by the `source_message_id` dedup.
  - Post ids are `"{thread_id}:{post_id}"`.
- The dashboard panel starts a tracked background run (`app/runs.py`) and redirects to `/recruiter/runs/{id}`. A bad job or count redirects to `/recruiter?fetch_error=<no_open_jobs|job_closed|bad_limit>` before the mailbox is touched, and is not audited.
- Audit: `run_started` (`mailbox job=<id|all> limit=<n>`), `email_fetched` (counts, `other_job`, `left_at_limit`, `scanned`, `ceiling_hit`) and `ingested` (with `match=exact|close`).
- Long values: names and subjects are shortened, a message id is cut the same way when stored and looked up
  (`_stored_id`), an address over 255 characters counts as none (`app/textlimits.py`). The saved resume is deleted if the
  application cannot be saved.
