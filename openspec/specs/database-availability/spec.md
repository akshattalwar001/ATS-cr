# database-availability Specification

## Purpose

Keeps the hosted system working through database restarts and outages, and checks it on the database that goes live.

## Requirements

### Requirement: Recovers after a database restart
After the database restarts, the next page SHALL open and the next resume SHALL be processed without restarting the app.

#### Scenario: Page after a restart
- **WHEN** PostgreSQL restarts while the app is running and a recruiter then opens a page
- **THEN** the page opens at the first try

#### Scenario: Resume after a restart
- **WHEN** a resume arrives after a restart
- **THEN** it is processed to the end

### Requirement: Plain message while the database is down
While the database cannot be reached, a page SHALL show a short plain message with status 503 and no technical detail, and
no application already saved SHALL be lost.

#### Scenario: Page during an outage
- **WHEN** a page is requested while the database is down
- **THEN** it says the system cannot reach its database and to try again shortly

#### Scenario: Application sent during an outage
- **WHEN** a candidate sends the careers form while the database is down
- **THEN** they see the message, nothing is half saved and no resume file is left behind

#### Scenario: Start during an outage
- **WHEN** the app is started while the database cannot be reached
- **THEN** it stops with one plain line saying so

### Requirement: Logs hold no saved values
A database error SHALL be logged without the values that were being saved or searched for.

#### Scenario: Failed save
- **WHEN** saving a candidate fails in the database
- **THEN** the log does not contain the candidate's name, email or resume text from that statement

### Requirement: Tested on PostgreSQL with one command
One command SHALL run the whole test suite and a restart check against a throwaway PostgreSQL, and remove it afterwards.
The ordinary test run SHALL still need neither PostgreSQL nor Docker.

#### Scenario: PostgreSQL run
- **WHEN** the command is run with Docker available
- **THEN** it reports the results, exits non-zero on any failure, and leaves no container behind

#### Scenario: Docker missing
- **WHEN** the command is run without Docker running
- **THEN** it says so and stops

#### Scenario: Ordinary run
- **WHEN** `pytest` is run on a laptop with no PostgreSQL
- **THEN** the tests run on SQLite and the PostgreSQL-only checks are skipped
