# Spec Delta

## ADDED Requirements

### Requirement: Switched off once for existing jobs
The database upgrade SHALL switch automatic shortlisting off for every job that already exists, once, and record it in the
action record with the number of jobs changed. It SHALL NOT change any application's status or suggestion.

#### Scenario: Jobs with it on
- **WHEN** a database with jobs that have the switch on is updated
- **THEN** every job has it off, and one audit entry states how many changed

#### Scenario: Later choice
- **WHEN** a recruiter turns it on after a fairness pass and the update command runs again
- **THEN** the job stays on
