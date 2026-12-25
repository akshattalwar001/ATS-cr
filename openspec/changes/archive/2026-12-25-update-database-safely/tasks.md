# Tasks

## 1. Fixed versions

- [x] 1.1 Write `requirements.in` and `requirements-dev.in` (add `psycopg-pool` and `alembic`), generate the two fixed lists
  for Python 3.12 on any system, and add `.python-version`; verify every line has `==` and direct packages keep today's
  versions.
- [x] 1.2 Install both lists into a new environment outside the project; verify `pytest` passes there and that the live list
  alone installs no test tool.
- [x] 1.3 Add the Python 3.12 check and its message; verify with a test that fakes another version, and by running it on the
  installed 3.10.

## 2. Update steps

- [x] 2.1 Add the step folder and step 0001 (base tables, missing columns and indexes), with one transaction for each step;
  verify on an empty database and on test copies of older structures built from the old `ALTER` list.
- [x] 2.2 Add step 0002 (fill empty values, make columns required, drop defaults); verify an updated old database matches a
  new one, keeps every row and keeps unknown columns.
- [x] 2.3 Add step 0003 (shortlisting off, one audit entry); verify no status changes and a later choice survives a second run.
- [x] 2.4 Verify a model change without a step fails a test, and that a step made to fail leaves the database as before.

## 3. Update command

- [x] 3.1 `python -m app.db_update`: update, "nothing to do", newer database and locked database messages; verify each in
  tests.
- [x] 3.2 Backup before changes, checked; verify a failed copy changes nothing and no backup is made when nothing is pending.
- [x] 3.3 `check` and `trial`; verify the original file is unchanged, the copy is deleted, and no made-up name or email
  appears in any output, including a failing step's.

## 4. Refuse an outdated database

- [x] 4.1 Remove `create_all` and `_ensure_schema`; refuse in the web app, login script, email intake and demo data script.
  Verify with tests that nothing is written on refusal, and that reloading demo data keeps the database up to date.
- [x] 4.2 Update the tests' setup (`conftest.py`, the login-key subprocess test) and the evaluator's throwaway copy; verify
  the whole suite passes and `python .claude/evaluator/sandbox.py` starts the app.

## 5. PostgreSQL check

- [x] 5.1 On a throwaway PostgreSQL in Docker (ask before starting or downloading): update an empty database and one made by
  the earlier version with made-up data, start the app, and record the result here.
  Result, 25 December 2026, PostgreSQL 17: both updated, the structures match, the older one kept all rows (3 jobs, 49
  candidates, 49 applications), shortlisting went off with one audit entry, and the pages open.

## 6. Evaluator

- [x] 6.1 Run the evaluator (the change touches candidate data) and record each round here.
  Evaluator round 1: FAIL (requirements 3 and 18)
  Evaluator round 2: FAIL (no defect found; PostgreSQL could not be tested by the evaluator, see 5.1)
  The owner accepted the builder's PostgreSQL and clean install checks instead, 25 December 2026. No third round.

## 7. Documentation

- [x] 7.1 `CLAUDE.md` (commands, the rule that changes go through steps) and `openspec/config.yaml` (rule text, version
  4.0.0); verify `CLAUDE.md` stays under 200 lines.
- [x] 7.2 `README.md` (Python 3.12, setup, update, trial, undo), `.claude/rules/data-model.md`; verify the guide's commands
  run as written on a fresh copy.
- [x] 7.3 `docs/backlog.md` and `docs/roadmap.md` (local only).

## Workflow follow-up

- You run `python -m app.db_update trial` on your database, then the update and a restart, each on your yes.
