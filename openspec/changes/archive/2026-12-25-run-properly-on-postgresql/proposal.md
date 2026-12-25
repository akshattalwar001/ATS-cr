# Proposal

## Why

PostgreSQL is the database that goes live, and a trial on 25 December 2026 found that the app does not recover when it
restarts, stops on a null character in a resume, and shows an error page for text that is too long (US-04, US-05).

## What Changes

- After the database restarts, pages and resume processing work again without restarting the app.
- While the database is down, pages show a plain message, and the app says plainly why it cannot start.
- Error messages in the log no longer include the values that were being saved.
- Null characters are removed from resume and email text.
- A form field that is too long is refused beside the field, nothing is saved and the typed text is kept.
- A name or subject read from a resume or email is shortened to fit. A too-long email address counts as no address.
- One command runs the whole test suite, and a restart check, against a throwaway PostgreSQL in Docker.
- SQLite keeps working with no new setup, with the same length limits.

No database structure changes, so no update step.

## Capabilities

### New Capabilities
- `database-availability`: how the app behaves when its database restarts or is down, and that it is tested on PostgreSQL.
- `input-handling`: how text that is too long or holds a null character is dealt with.

### Modified Capabilities

None.

## Impact

- `app/db.py`, `app/orchestration/checkpoints.py`, `app/schema.py`, `app/parser.py`, `app/email_intake.py`,
  `app/bulk_upload.py`, the careers, job, interview and skill forms (a monitoring waiver has a column but no form) and their handlers.
- New `tools/test_postgres.py`; `tests/conftest.py` can point the tests at PostgreSQL.
- No new packages.

## Project principles

- **I:** resume text is cleaned of null characters before masking; masking is unchanged and still comes before any AI call.
- **II, III:** no change to scores or decisions. A resume that failed only because of a null character is now scored.
- **IV:** not touched.
- **V:** not touched; interview grading stays resume-blind.
- **VI:** refused forms save nothing. Existing actions stay audited.
- **Data protection:** logs stop carrying saved values; the error page shows no details; a resume file whose application
  could not be saved is deleted. Tests use made-up data only.

Approved by the owner: 25 December 2026
