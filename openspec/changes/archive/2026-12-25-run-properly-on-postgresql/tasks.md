# Tasks

## 1. Database availability

- [x] 1.1 Add `pool_pre_ping` and `hide_parameters`, and give checkpoints a checked connection pool; verify with offline
  tests of the settings and that a failed save logs no saved value.
- [x] 1.2 Add the 503 page, the plain start-up message and removal of an orphaned resume file; verify with tests that raise
  the database's errors.
- [x] 1.3 Add `tools/test_postgres.py`, the `ATS_TEST_DATABASE_URL` switch and the restart and outage checks; verify the
  command passes (start Docker first; asked already for this kind of run) and leaves no container.

## 2. Null characters and limits from resumes and emails

- [x] 2.1 Add `app/textlimits.py` and clean resume and email text; verify a resume with a null character is scored.
- [x] 2.2 Shorten names, subjects and message identifiers, and treat too-long addresses as absent, in mailbox and upload;
  verify with tests, including that a second fetch ingests nothing, and that the limits match the columns.

## 3. Forms

- [x] 3.1 Careers form: refuse beside the field and keep the typed values; verify nothing is saved and no file is left.
- [x] 3.2 Job, interview and skill forms: the same; verify each at the limit and one over, and without a
  login. Check the pages at 375 pixels wide on a copy with made-up data.

## 4. Evaluator

- [x] 4.1 Run the evaluator (candidate data) and record each round here.
  Evaluator round 1: FAIL (requirement: null characters in typed text; PostgreSQL not testable by the evaluator)
  Evaluator round 2: FAIL (no defect found; PostgreSQL and Docker cases could not be run by the evaluator)
  The owner accepted the builder's checks instead, 25 December 2026: 831 tests and 4 restart, outage and error-text
  checks on PostgreSQL 17, missing Docker and start during an outage tried by hand, all four refused forms viewed at
  375 pixels. No third round.

## 5. Documentation

- [x] 5.1 `CLAUDE.md` (the PostgreSQL test command); verify it stays under 200 lines.
- [x] 5.2 `README.md` and the guides in `.claude/rules/` (database, intake, screens); verify the documented command runs.
- [x] 5.3 `docs/backlog.md` and `docs/roadmap.md` (local only).
