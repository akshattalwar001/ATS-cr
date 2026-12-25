# Design

## Context

- `app/db.py` builds one engine with no check of its pooled connections.
- `app/orchestration/checkpoints.py` holds one PostgreSQL connection for the life of the process. Once it dies, processing
  never recovers.
- Column lengths are declared in `app/models.py`. SQLite ignores them; PostgreSQL refuses longer text.
- Forms answer bad input with a bare 400, except the job form, which already redisplays with the typed values.
- The trial proved the fixes for restart and null characters (`docs/design/trial.md`, local).

## Goals / Non-Goals

**Goals:** the behaviour in `specs/`.

**Non-Goals:** many applications at once (a later change), finishing work interrupted by an outage (the "Resume processing"
button does), moving data to PostgreSQL, schema changes.

## Decisions

1. **Engine:** `pool_pre_ping=True` on PostgreSQL, and `hide_parameters=True` on both databases.
2. **Checkpoints:** a `psycopg_pool.ConnectionPool` with `check=ConnectionPool.check_connection` replaces the single
   connection. Retrying on error instead would need every caller to know about it.
3. **Outage page:** one exception handler for the database's operational and interface errors returns a static 503 page
   that touches no database. SQLite's "database is locked" lands there too, which reads correctly.
4. **Start during an outage:** `app/schema.py` turns a connection error into one plain line.
5. **One module for limits** (`app/textlimits.py`): the limits, `clean()` (null characters) and `shorten()`. Forms and
   intake use it, and a test compares its limits with the column lengths so they cannot drift.
6. **No `maxlength` in the HTML.** A browser would silently cut pasted text, which loses what was typed. The server checks.
7. **Message identifiers** over 255 characters are shortened the same way when stored and when looked up, so fetching
   again still recognises them.
8. **PostgreSQL run:** `tools/test_postgres.py` starts `postgres:17` on a free local port, sets `ATS_TEST_DATABASE_URL`
   (read by `tests/conftest.py`), runs the suite, runs the restart and outage checks, and removes the container. The
   restart checks skip unless the script names its container.

9. **Found by review during the build:** the interviewer ends its transaction before each AI call, so a restart cannot
   strand it; PostgreSQL error messages are cut to their main sentence before anything logs them; typed null
   characters are removed from addresses and plain forms by one ASGI layer; ids too large for PostgreSQL answer 404;
   related rows are ordered by id. An outage that is still going when an interview step saves stays for change 13
   (nothing lost in a restart), as do interrupted uploads.

## Risks / Trade-offs

- [A connection check before each use adds a round trip] → negligible next to an AI call or a page.
- [A candidate must pick the resume file again after a refused form] → browsers cannot refill it; stated in the message.
- [Tests sharing one PostgreSQL database could interfere] → the trial passed this way; a failure is fixed in the test.

## Migration Plan

No database change. Restart the app after the update. Undo by going back to the earlier code.

## Project rules check

- **I:** cleaning happens before `mask_identity()`; every AI call still receives masked text only.
- **II, III:** no rule or weight changes.
- **V:** no interview grading change.
- **VI:** existing audit calls stay; refused forms change nothing.
- **Data protection:** no values in logs or on the error page; an orphaned resume file is deleted.
- **Offline tests:** `pytest` stays offline. The PostgreSQL run needs Docker on this laptop only.
