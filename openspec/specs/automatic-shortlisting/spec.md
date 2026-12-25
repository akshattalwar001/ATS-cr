# automatic-shortlisting Specification

## Purpose

Decides when the system may shortlist a candidate without a person, and keeps that locked until the scoring in use has passed
a fairness test.

## Requirements

### Requirement: Locked without a current fairness pass
The system SHALL NOT shortlist any candidate automatically unless a stored fairness result says "pass" and belongs to the
scoring in use. This SHALL hold whatever the job's setting says.

#### Scenario: No result stored
- **WHEN** no fairness result is stored and a clean, strong application is scored for a job whose switch is on
- **THEN** the application gets the "shortlist" suggestion and stays Undecided

#### Scenario: Failed result
- **WHEN** the stored result says the test failed
- **THEN** no candidate is shortlisted automatically

#### Scenario: Unreadable result
- **WHEN** the stored result is damaged, or its outcome, date or scoring fingerprint is missing or invalid
- **THEN** no candidate is shortlisted automatically, and scoring still finishes

#### Scenario: Matching pass
- **WHEN** the stored result says "pass" for the scoring in use and an application meets every shortlisting condition
- **THEN** the system shortlists it, marks it as automatic and records the score and limit

### Requirement: Changed scoring locks it again
The system SHALL compare the stored result with the scoring in use each time it would shortlist. A change to the scoring
rules, skill matching, masking, prompts, model or number of AI votes SHALL lock automatic shortlisting. Editing a job's
limits or the skill library SHALL NOT.

#### Scenario: Scoring changes after a pass
- **WHEN** the model used for matching changes after a pass was stored
- **THEN** the next strong application stays Undecided, even for a job switched on earlier

#### Scenario: Result removed while the app runs
- **WHEN** a stored pass is removed or replaced by a failed one while the app is running
- **THEN** the next strong application stays Undecided without a restart

#### Scenario: Job limits change
- **WHEN** a recruiter changes a job's shortlist limit after a pass
- **THEN** automatic shortlisting stays unlocked

### Requirement: Never with the AI second score
The system SHALL NOT shortlist automatically for a job that uses the AI second score, even when automatic shortlisting is
unlocked and switched on.

#### Scenario: Job uses the AI second score
- **WHEN** a strong application is scored for a job with the AI second score and the switch both on
- **THEN** it gets a suggestion and stays Undecided

### Requirement: Never from keyword matching
The system SHALL NOT shortlist automatically when a resume's skills were matched by keywords because the AI was unavailable.

#### Scenario: AI is down
- **WHEN** a strong application is scored by keywords while automatic shortlisting is unlocked and switched on
- **THEN** it gets a score and a suggestion and stays Undecided

### Requirement: Existing shortlists
Locking SHALL NOT change a stored decision. A shortlist a person confirmed SHALL never be changed by the system. An
unconfirmed automatic shortlist SHALL wait for a person until the candidate is re-scored, and SHALL return to Undecided if it
no longer qualifies.

#### Scenario: Confirmed shortlist
- **WHEN** a candidate whose automatic shortlist a person confirmed is re-scored while locked
- **THEN** the candidate stays shortlisted

#### Scenario: Unconfirmed shortlist waits
- **WHEN** automatic shortlisting becomes locked and nobody has answered an automatic shortlist
- **THEN** it stays as it is, and a person can still confirm or overturn it

#### Scenario: Unconfirmed shortlist re-scored
- **WHEN** a candidate with an unconfirmed automatic shortlist is re-scored while locked
- **THEN** the candidate returns to Undecided, and the withdrawal is recorded with the reason

### Requirement: Off by default
A new job SHALL start with automatic shortlisting off, and a job with no stored setting SHALL count as off.

#### Scenario: New job
- **WHEN** a recruiter opens the form for a new job while automatic shortlisting is unlocked
- **THEN** the switch is off and can be turned on

#### Scenario: No stored setting
- **WHEN** a strong application is scored for a job with no stored setting while unlocked
- **THEN** it stays Undecided

### Requirement: The job form shows the lock
While locked, the job form SHALL show "Shortlist automatically" off and disabled, with the reason beside it. When a readable
result exists that failed or is outdated, the reason SHALL give its date.

#### Scenario: No result yet
- **WHEN** a recruiter opens a new or existing job and no result is stored
- **THEN** the switch is off and disabled with "Locked until the fairness test passes."

#### Scenario: Last run failed
- **WHEN** the stored result failed on 23 December 2026
- **THEN** the reason also says "Last run 23 Dec 2026: not passed."

#### Scenario: Scoring changed since the pass
- **WHEN** the stored pass is for older scoring
- **THEN** the reason says scoring has changed since the last run, with its date

#### Scenario: Other edits while locked
- **WHEN** a recruiter saves other changes to a job while locked
- **THEN** they are saved and the job's automatic shortlisting setting is stored as off

### Requirement: Turning it on while locked is refused
A request that turns automatic shortlisting on while it is locked SHALL be refused, SHALL save nothing, and SHALL show why
with the typed values kept. The refusal SHALL be recorded. A change to the setting that is saved SHALL be recorded too.

#### Scenario: Request bypasses the form
- **WHEN** a signed-in recruiter's request to save a job has automatic shortlisting on while it is locked
- **THEN** no job or skill is created or changed, and the form returns with the reason and what was typed

#### Scenario: Not signed in
- **WHEN** the same request comes without a login
- **THEN** it is sent to the login page and nothing is saved

#### Scenario: Unlocked
- **WHEN** a recruiter turns it on after a matching pass is stored
- **THEN** the job is saved with it on, and the change is in the action record

### Requirement: Switched off once for existing jobs
The database upgrade SHALL switch automatic shortlisting off for every job that already exists, once, and record it in the
action record with the number of jobs changed. It SHALL NOT change any application's status or suggestion.

#### Scenario: Jobs with it on
- **WHEN** a database with jobs that have the switch on is updated
- **THEN** every job has it off, and one audit entry states how many changed

#### Scenario: Later choice
- **WHEN** a recruiter turns it on after a fairness pass and the update command runs again
- **THEN** the job stays on
