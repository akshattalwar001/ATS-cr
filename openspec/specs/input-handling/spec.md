# input-handling Specification

## Purpose

Makes sure text that is too long or unreadable to the database never loses what a person typed or stops a resume.

## Requirements

### Requirement: Null characters are removed
The system SHALL remove null characters from text read from resumes and emails, and from typed text, before using it.

#### Scenario: Resume holding a null character
- **WHEN** a resume with a null character arrives by any route
- **THEN** it is processed and scored

### Requirement: Too-long form fields are refused beside the field
A form field over its limit SHALL be named with the limit beside it. Nothing SHALL be saved and what was typed SHALL be
kept. Limits: candidate name 200, email 255, phone 50; job title and location 200; interview company and role 200;
skill name 120.

#### Scenario: Careers form
- **WHEN** a candidate sends a name of 201 characters
- **THEN** the form returns with the message beside the name and the other fields filled, and no candidate, application or
  file is saved

#### Scenario: At the limit
- **WHEN** a field holds exactly its limit
- **THEN** it is saved

#### Scenario: Recruiter forms
- **WHEN** a recruiter saves a job, an interview or a skill with a too-long field
- **THEN** nothing is saved, the message is beside that field and the typed values are kept

### Requirement: Text read from resumes and emails is shortened
A candidate name or an email subject read from a resume or email that is over its limit SHALL be shortened to fit, and the
application SHALL be saved.

#### Scenario: Very long sender name
- **WHEN** an email arrives whose sender name is 500 characters
- **THEN** the application is saved with the name shortened to 200

#### Scenario: Very long message identifier
- **WHEN** the same email with a very long identifier is fetched twice
- **THEN** it is ingested once

### Requirement: A too-long email address is no address
An email address over 255 characters SHALL be treated as absent and SHALL never be shortened.

#### Scenario: Uploaded resume
- **WHEN** the only address in an uploaded resume is too long
- **THEN** the file is reported as having no email address

#### Scenario: Emailed resume
- **WHEN** the sender address is too long
- **THEN** the application is saved with no email address
