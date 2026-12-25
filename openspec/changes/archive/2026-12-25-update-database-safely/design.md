# Design

## Context

- `app/main.py` runs `Base.metadata.create_all` and about 60 `ALTER TABLE` lines at import, hiding every error.
- Databases made that way differ from new ones: added columns allow empty values, carry database defaults, and
  `applications.person_key` has no index. So "same structure" needs a real step, not only a baseline mark.
- `app.ai_calls.prune`, the first-recruiter bootstrap and the startup data fixes also write to the database.
- LangGraph creates its own checkpoint tables. They are not ours to manage.
- The current virtual environment holds packages the app no longer uses (CrewAI leftovers), so it cannot be frozen as is.
- The real database is not read by Claude (deny rule). Old structure is rebuilt in tests from the old `ALTER` list.

## Goals / Non-Goals

**Goals:** the behaviour in `specs/`, on SQLite and PostgreSQL.

**Non-Goals:** the PostgreSQL run-time fixes (change 3), new tables for later features, reverse steps, moving the startup
data fixes into steps.

## Decisions

1. **Alembic (D2), wrapped in our own command** `python -m app.db_update` (`check`, `trial`, no argument = update). The
   wrapper owns the Python check, backup, messages and structure report. Bare `alembic upgrade` would skip the backup.
   Steps live in `app/migrations/versions/`.
2. **Step 0001, the base.** Written out in full (frozen; it never reads `app/models.py`). Creates missing tables, and adds
   missing columns and indexes to existing ones. This handles an empty database, today's, and an older one.
3. **Step 0002, make old match new.** Fills empty values in columns that require one with the old `ALTER` default (or an
   empty list or object for JSON), then makes them required and drops database defaults. SQLite rebuilds those tables
   (Alembic batch mode). A new database passes through unchanged.
4. **Step 0003, shortlisting off**, plus one `AuditLog` row (`system`, `auto_shortlist_switched_off`, count) when the count
   is above zero.
5. **One transaction per step.** Python's SQLite driver does not start a transaction for structure changes by itself, so
   the step runner begins it explicitly. Without that, a failed step would leave half its changes. PostgreSQL does this
   already.
6. **Backup** with SQLite's backup function (safe with the write-ahead log), checked with `PRAGMA integrity_check`, named
   `<name>.backup-YYYYMMDD-HHMMSS.db` beside the database (`*.db` is ignored by git). Only when steps are pending and the
   file already exists.
7. **Refusal at import** of `app.main`, before anything writes, and at the start of the email intake command and the demo
   data script. `create_recruiter.py` imports `app.main`, so it is covered. At import rather than at server start, because
   import already writes to the database.
8. **Errors and reports name tables, columns and steps only.** Database errors can quote row values, so only the error type
   and the database's short reason without parameters are printed, and tests check that no stored value appears.
9. **Tests:** `conftest.py` updates the throwaway database once before anything imports the app. A test compares a migrated
   database with `app/models.py`, so a model change without a step fails. Old structures are built from the old `ALTER`
   list, kept as test data. `ats.db` is never opened.
10. **Package lists:** `requirements.in` and `requirements-dev.in` hold what we ask for. `requirements.txt` and
    `requirements-dev.txt` are generated with `uv pip compile --universal` (already in the virtual environment), so
    Windows-only packages are marked and Linux works. Direct packages keep the versions installed today.
11. **Python check** in code, plus `.python-version`. `pip` has no clean way to name the needed version.

## Risks / Trade-offs

- [Step 0002 rebuilds tables with real data] → backup first, one transaction, row counts checked in tests, and you run the
  trial on your data before the real update.
- [Your database differs in a way the tests did not rebuild] → the trial reports it before anything real changes.
- [Restoring a backup loses newer records] → stated in the guide (your choice).
- [Release forgets the update command] → the app refuses to start and names it.
- [PostgreSQL check needs Docker running and maybe an image download] → asked when reached.

## Migration Plan

Stop the app, install the new packages, run `python -m app.db_update trial`, then `python -m app.db_update`, start the app.
Undo: stop the app, put the backup file back, use the previous code. Each of these on the real setup is asked first.

## Project rules check

- **Workflow rule on columns:** replaced, see the proposal. Needs approval.
- **I, III, IV, V:** no scoring, AI or interview behaviour changes.
- **II:** the one-time step changes a job setting only; no application status.
- **VI:** the one-time step is audited; audit rows are only ever added.
- **Data protection:** backups are ignored by git, trial copies are deleted, no stored values are printed, all tests use
  made-up data.
- **Offline tests:** yes. The PostgreSQL check is run by hand and is not part of `pytest`.
