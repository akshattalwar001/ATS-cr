# database-updates Specification

## Purpose

Changes the database structure and stored data in numbered, checked steps, so that a release cannot damage data silently.

## Requirements

### Requirement: Updates are a separate command
The system SHALL change the database structure only through an update command that runs numbered steps in order, each once,
and records which have run. Starting the app SHALL NOT change the structure of the application's tables.

#### Scenario: New setup
- **WHEN** the update command runs where no database exists yet
- **THEN** it creates one that is up to date, and the app starts

#### Scenario: Run twice
- **WHEN** the update command runs again on an up-to-date database
- **THEN** it says there is nothing to do, changes nothing and makes no backup

### Requirement: An existing database ends up like a new one
Updating a database made by an earlier version SHALL give the same application tables, columns, column types, required
values, indexes and links as a new database, and SHALL keep every row. Tables and columns the app no longer knows SHALL be
left in place and named in the output.

#### Scenario: Database from today
- **WHEN** a database whose later columns were added at startup is updated
- **THEN** its structure matches a new database, and every table has the same number of rows as before, apart from the one
  audit entry of the shortlisting step

#### Scenario: Empty values in old rows
- **WHEN** an old row has no value in a column that now requires one
- **THEN** it is given that column's usual starting value

#### Scenario: Unknown column
- **WHEN** the database has a column the app does not use
- **THEN** the column and its contents are kept, and the output names it

### Requirement: A failed step changes nothing further
A step that fails SHALL stop the update with a message naming the step and the reason, with a non-zero exit code, and SHALL
leave the database exactly as it was after the last successful step.

#### Scenario: Step fails part way
- **WHEN** a step changes something and then fails
- **THEN** none of that step's changes remain, earlier steps stay recorded, and later steps do not run

#### Scenario: Fixed and run again
- **WHEN** the cause is fixed and the command runs again
- **THEN** it continues from the failed step

#### Scenario: Database in use
- **WHEN** the database is locked by another program
- **THEN** the command stops with a message saying to stop the app, and changes nothing

### Requirement: A backup comes first
Before changing an existing SQLite database, the command SHALL save a dated, checked copy beside it and print its name. If
the copy cannot be made or checked, nothing SHALL be changed. For PostgreSQL the command SHALL NOT copy; the guide SHALL say
to back up first.

#### Scenario: Pending steps
- **WHEN** an existing SQLite database has steps to run
- **THEN** the copy exists and opens before the first step runs

#### Scenario: Backup fails
- **WHEN** the copy cannot be written
- **THEN** the command stops with the reason and the database is unchanged

### Requirement: The app refuses an outdated database
The web app, the email intake command, the login script and the demo data script SHALL refuse to start when the database is
not at the version the code expects, and SHALL name the command to run.

#### Scenario: Steps not run
- **WHEN** the app starts on a database with steps still to run, including a new empty one
- **THEN** it stops with a message naming the update command, and writes nothing to the database

#### Scenario: Database is newer than the app
- **WHEN** older code starts on a database updated by newer code
- **THEN** it stops and says to use the newer code or restore the backup

#### Scenario: Demo data
- **WHEN** the demo data is reloaded on an up-to-date database
- **THEN** the database is still up to date afterwards

### Requirement: An update can be tried on a copy
A trial command SHALL run the update on a temporary copy of a SQLite database, compare the result with a new database,
report differences and row counts before and after, and delete the copy. The original SHALL NOT be changed, and the output
SHALL hold no stored values.

#### Scenario: Trial succeeds
- **WHEN** the trial runs on an existing database
- **THEN** it reports that the structure matches, with row counts, and the original file is unchanged

#### Scenario: Trial fails
- **WHEN** a step fails on the copy
- **THEN** it names the step and the kind of error without stored values, deletes the copy and exits non-zero

### Requirement: PostgreSQL
The same steps SHALL work on PostgreSQL.

#### Scenario: New PostgreSQL database
- **WHEN** the update command runs on an empty PostgreSQL database
- **THEN** it becomes up to date and the app starts

#### Scenario: PostgreSQL made by the earlier version
- **WHEN** it runs on a PostgreSQL database that the earlier version created
- **THEN** it becomes up to date and keeps every row

### Requirement: A written guide
The README SHALL describe first setup, updating and undoing an update by restoring the backup, including that anything
added after the backup is lost.

#### Scenario: Following the guide
- **WHEN** the guide's commands are followed on a fresh copy of the project
- **THEN** the app starts
