# Proposal

## Why

The app changes its database every time it starts and ignores every error, so a failed change goes unnoticed. Most packages
have no fixed version, so the app that was tested may not be the app that runs. Later changes add five tables and move data,
which needs numbered, checked steps first (design decision D2, US-02 and US-03).

## What Changes

- Every package, including the ones they bring in, gets one exact version. Test-only packages are listed apart.
- Python 3.12 is required, and the update command and the app say so on another version.
- Database changes become numbered steps run by a separate command. Each runs once and is recorded.
- The command backs up a SQLite database before changing it, and changes nothing if the backup fails.
- A trial command runs the update on a temporary copy and reports structure and row counts only.
- **BREAKING**: the app, the email intake command and the login script refuse to start on a database that is not up to
  date. A new setup runs the update command once first.
- The column changes made at startup are removed.
- One step switches automatic shortlisting off for every existing job, once.
- Undo is restoring the backup. Steps have no way back.

## Project rule change (needs your approval)

`openspec/config.yaml`, "Development Workflow", says today:

> There is no migrations framework: every new column MUST get a best-effort `ALTER TABLE ... ADD COLUMN` line in
> `_ensure_schema` in `app/main.py`.

It becomes:

> Every change to the database structure, and every one-off change to stored data that a release needs, MUST be a
> numbered update step, run by the update command and never at app startup. A step that has been released MUST NOT be
> edited. The startup tasks that predate this rule stay: filling the skill library, creating the first recruiter login,
> pruning AI call records, and the one-time corrections and re-scores. Nothing new is added to them.

Narrowed with the owner's approval on 25 December 2026, after the evaluator found the first wording untrue of the app.

The rules file goes from 3.5.0 to 4.0.0, because a rule is replaced. `CLAUDE.md` changes with it. Approving this proposal
approves the rule change.

## Capabilities

### New Capabilities
- `database-updates`: how the database structure and stored data are changed, checked, backed up and refused.
- `reproducible-setup`: which Python and package versions the app is installed with.

### Modified Capabilities
- `automatic-shortlisting`: adds that the upgrade switches it off once for jobs that already exist.

## Impact

- New package: Alembic. `requirements.txt` becomes a fixed list; `requirements-dev.txt` is new.
- `app/main.py` loses `create_all` and `_ensure_schema`; new update steps and update command.
- `seed.py`, `create_recruiter.py`, `app/email_intake.py`, the evaluator's throwaway copy and the tests' setup change with it.
- Your laptop database must be updated once before the app starts again. That is asked separately.

## Project principles

- **II:** no new process sets `status`. The one-time step only changes a job setting, towards less automation.
- **VI:** the one-time step writes one audit entry with the number of jobs. Existing audit rows are never changed.
- **Data protection:** backups and trial copies hold personal data. Backups sit beside the database under a name git ignores,
  trial copies are deleted afterwards, and no output shows candidate details.
- **I, III, IV, V:** not touched.

Approved by the owner: 25 December 2026
