# Feature Specification: Upload Resumes for a Job

**Feature Branch**: `010-upload-resumes-for-job`

**Created**: 2026-12-22

**Status**: Implemented

**Input**: User description: "A new way to bring resumes in. The inputs are a job post (an existing open job) and a folder of resumes or a single resume file, picked in the browser on the recruiter page. Once given, every resume is run through the ATS, just like the resumes we pull from the shared mailbox; only instead of pulling from the mailbox, we give them directly."

## Clarifications

### Session 2026-12-22

- Q: Uploaded resumes don't come from the candidate directly; what counts as consent? → A: The recruiter confirms they have the right to process the resumes; that confirmation and the recruiter are recorded as the basis, and the upload won't start without it.
- Q: When a resume has no email address, how is a duplicate detected? → A: It isn't needed: a resume with no email address is skipped, listed as "no email address" and not stored.
- Q: How many files may one upload hold? → A: At most 200.
- Q: Which file types should an upload accept? → A: PDF, DOCX and TXT as today, plus JPEG images (.jpg, .jpeg). Text is read from a JPEG on the server by local text recognition (OCR); the image is never sent to an AI or any outside service.
- Q: Where does the Upload resumes button live? → A: On the dashboard next to Fetch email resumes (job picked in the panel), and on each open job's page with that job already chosen.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Upload a folder of resumes for one job (Priority: P1)

A recruiter has a folder of resumes on their computer for one role (for example, collected at a job fair or sent by an agency). On the recruiter dashboard (or on the job's own page) they click **Upload resumes**. A panel opens with a choice of open job and a file picker. They pick the job, then pick the whole folder. They confirm they have the right to process these resumes and start the upload. Every resume in the folder becomes a candidate and an application for that job and goes through the same steps as a resume from the hiring mailbox: reading the text, hiding identity details, scoring against the job, integrity screening and automatic shortlisting.

**Why this priority**: This is the feature. It lets resumes that never reached the mailbox enter the same pipeline.

**Independent Test**: Upload a folder of 3 readable resumes for one job and check that 3 applications for that job are created and scored, exactly as if they had come from the mailbox.

**Acceptance Scenarios**:

1. **Given** an open job and a folder of 3 PDF, DOCX, TXT or JPEG resumes, **When** the recruiter uploads the folder for that job, **Then** 3 applications for that job are created and each is scored, screened and checked for automatic shortlisting.
2. **Given** a folder that also holds files of other types (PNG images, spreadsheets, hidden system files), **When** it is uploaded, **Then** those files are skipped and listed as "unsupported file type" (hidden system files are skipped without a row), and the resumes are processed.
5. **Given** a JPEG photo or scan of a resume that shows an email address, **When** it is uploaded, **Then** its text is read on the server and it is processed like any other resume.
3. **Given** a folder with sub-folders, **When** it is uploaded, **Then** resumes in the sub-folders are included as well.
4. **Given** the panel is open, **When** the recruiter closes it without starting, **Then** nothing is uploaded.

---

### User Story 2 - Upload a single resume for a job (Priority: P1)

A recruiter receives one resume outside the mailbox (a referral, a hand-delivered CV) and wants it in the system for a specific job. In the same panel they pick the job and pick one file instead of a folder. The resume goes through the same steps as in Story 1.

**Why this priority**: The user named both inputs, a folder or a file. One file is the simplest case of the same flow.

**Independent Test**: Upload one PDF resume for a job and check that one application is created and scored.

**Acceptance Scenarios**:

1. **Given** an open job and one PDF resume, **When** the recruiter uploads it, **Then** one application for that job is created and processed.
2. **Given** a single file of an unsupported type, **When** the recruiter tries to start, **Then** nothing is processed and the result shows the file as "unsupported file type".

---

### User Story 3 - See what happened to each file (Priority: P1)

After starting the upload the recruiter is taken to a progress page, like the one for a mailbox fetch. It lists every file with its outcome and, for each new application, a link to the candidate page once it exists. A one-line result sums it up (for example "Data Scientist, 12 files: 9 new, 1 duplicate, 1 unsupported file type, 1 no readable text").

**Why this priority**: Without per-file outcomes the recruiter cannot tell which resumes made it in and which need attention.

**Independent Test**: Upload a folder with one good resume, one duplicate, one image and one empty PDF, and check the page shows the four expected outcomes and the right summary.

**Acceptance Scenarios**:

1. **Given** a finished upload, **When** the recruiter views the progress page, **Then** every file appears once with one outcome: new, duplicate, no email address, unsupported file type, too large or error.
4. **Given** a resume with no email address in its text, **When** it is uploaded, **Then** it is listed as "no email address" and no candidate or application is created.
2. **Given** a resume whose candidate already applied to the same job, **When** it is uploaded, **Then** it is listed as "duplicate" and no second application is created.
3. **Given** a file that fails to process, **When** the upload continues, **Then** that file is listed as "error" and the other files are still processed.

---

### User Story 4 - Audit trail for uploads (Priority: P2)

The audit log records who uploaded, for which job, how many files and the outcome tally, and one entry per application created, marked as coming from a recruiter upload.

**Why this priority**: Every route into hiring decisions must be reviewable afterwards (constitution Principle VI).

**Independent Test**: Run an upload and check the audit log shows the start, the finish with counts, and one entry per new application.

**Acceptance Scenarios**:

1. **Given** an upload starts, **When** the audit log is opened, **Then** an entry shows the recruiter, the job and the number of files.
2. **Given** an upload finishes, **When** the audit log is opened, **Then** an entry shows the counts by outcome.
3. **Given** a new application from an upload, **When** the recruiter opens the candidate page, **Then** it shows the source "Uploaded by recruiter" and who uploaded it.

---

### Edge Cases

- **No open jobs:** the panel says there are no open jobs to upload resumes for and offers no Start.
- **The chosen job is closed or deleted** between opening the panel and starting: the upload does not start and the recruiter is told why.
- **No files picked, or the folder is empty:** the upload does not start and the panel says so.
- **More files than the per-upload maximum:** the upload does not start; the panel names the maximum.
- **A file is larger than the per-file size limit (5 MB, as for the careers form and mailbox):** listed as "too large", not processed.
- **No email address in the resume text:** the file is skipped, listed as "no email address", and nothing is stored.
- **The same file appears twice in one upload** (for example in two sub-folders): the second copy is listed as "duplicate", because its candidate already has an application for the job.
- **JPEG whose text cannot be recognised** (blurred, rotated, a photo of a person): no email address is found, so it is listed as "no email address".
- **Scanned PDF (pages are images, no text layer):** out of scope for text recognition; its text has no email address, so it is listed as "no email address".
- **Near-empty resume that still holds an email address:** created and sent through the pipeline like any other, where near-empty text routes to review, never to reject (Principle III). It is listed as "new" with a note "no readable text".
- **The recruiter leaves the progress page:** the upload keeps running in the background and the page can be reopened.
- **The browser cannot pick folders:** the file picker still allows picking one or more files.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: An **Upload resumes** action MUST appear on the recruiter dashboard next to **Fetch email resumes**, and on the page of each open job. Opened from a job's page, the panel MUST have that job already chosen. It is visible only to logged-in recruiters.
- **FR-002**: The action MUST open a panel with: a choice of open job (listed by title; exactly one required; default the first open job), a picker for a folder, a picker for one or more files, and a confirmation that the recruiter has the right to process these resumes for this job.
- **FR-003**: Only open jobs MAY be chosen. There is no "All open jobs" choice: an upload always targets one job.
- **FR-004**: Folder upload MUST include files in sub-folders. Files whose names start with "." (hidden or system files) MUST be skipped silently and not counted.
- **FR-005**: Accepted file types MUST be PDF, DOCX, TXT (as the careers form and the mailbox) and JPEG (.jpg, .jpeg). Other files MUST be listed as "unsupported file type" and not stored.
- **FR-005a**: Text MUST be read from a JPEG on the server by local text recognition. The image and its text MUST NOT be sent to any AI or outside service before identity masking; after that the recognised text goes through the pipeline like any resume text. If text recognition is not installed on the server, or fails for a file, that file MUST be listed as "error" with the reason "Could not read text from the image", and the rest of the upload continues. Non-image files are unaffected.
- **FR-005b**: The recruiter MUST be able to view an uploaded JPEG from the candidate page, as with other resume files.
- **FR-006**: The per-file size limit MUST be the same as the careers form and the mailbox (5 MB). Larger files MUST be listed as "too large" and not stored.
- **FR-007**: One upload MUST accept at most 200 files after hidden files are skipped. More than that MUST be refused before anything is stored, with a message naming the maximum.
- **FR-008**: Each accepted file MUST become one candidate (or reuse an existing one, see FR-009) and one application for the chosen job, and MUST be processed by the same pipeline used by the careers form and the mailbox. Scoring, integrity screening, automatic shortlisting and every later step MUST be unchanged.
- **FR-009**: Candidate name and email MUST be taken from the resume text. A resume with no email address MUST be listed as "no email address", and no file, candidate or application is stored. An existing candidate with the same email MUST be reused; otherwise a new candidate is created with the name found (or the file name without its extension when no name is found). An application MUST be listed as "duplicate" and not created when the same candidate already has an application for the chosen job.
- **FR-010**: The upload MUST run in the background as a tracked run, and the recruiter MUST be taken to its progress page straight after starting. The page MUST list every file (by its path inside the folder) with its outcome, and link each new application to its candidate page.
- **FR-011**: File outcomes MUST be one of: `new`, `duplicate`, `no email address`, `unsupported file type`, `too large`, `error`. A new application whose text is near-empty MUST also show the note "no readable text".
- **FR-012**: One file failing MUST NOT stop the rest of the upload.
- **FR-013**: The result line MUST follow this pattern, leaving out parts that are zero: "<Job title>, <n> files: <a> new, <b> duplicate, <f> no email address, <c> unsupported file type, <d> too large, <e> error."
- **FR-014**: Starting an upload MUST be audited with the recruiter, the job and the number of files. Finishing MUST be audited with the counts by outcome. Each application created MUST be audited, naming the job and that it came from a recruiter upload. File names and resume text MUST NOT be written to the audit log.
- **FR-015**: Each application created by an upload MUST record its source as a recruiter upload and which recruiter uploaded it. The candidate page MUST show "Uploaded by recruiter: <recruiter>".
- **FR-016**: The upload MUST record the consent basis for each candidate it creates: the recruiter's confirmation in FR-002 that they have the right to process the resumes. One confirmation covers every file in that upload. Without it the upload MUST NOT start. A candidate reused by email keeps the consent basis recorded when they were first created; the new application still records the uploading recruiter (FR-015).
- **FR-017**: The server MUST refuse a start request with a missing or closed job, no files, more than 200 files or no confirmation, before storing anything. A refused request is not audited. The panel reopens with one of these messages:
  - no open jobs: "There are no open jobs to upload resumes for."
  - closed or unknown job: "That job is no longer open. Pick another job."
  - no files: "Pick a resume file or a folder of resumes."
  - too many files: "Upload at most 200 files at a time."
  - no confirmation: "Confirm you have the right to process these resumes."
- **FR-018**: An upload MUST NOT email, invite or otherwise contact any candidate.
- **FR-019**: Uploaded resume files MUST be stored and deleted the same way as resumes from the careers form and the mailbox (deleted with their application). Unsupported, too large and empty files MUST never be stored; files ending as duplicate, no email address or error MUST be removed as soon as their outcome is known.
- **FR-020**: The upload progress page, including file paths, MUST be visible only to logged-in recruiters. The upload run record is kept like a mailbox fetch run; file paths in it are display only and never written to the audit log.
- **FR-021**: There is no separate limit on the total size of one upload beyond 200 files of at most 5 MB each.

### Key Entities

- **Upload run** (a new kind of the existing tracked run): one recruiter upload with its job, the number of files, per-file outcomes and the outcome tally.
- **Application** (exists): gains a source of "recruiter upload" and the recruiter who uploaded it.
- **Candidate** (exists): created from the resume text; its consent basis is the uploading recruiter's confirmation.
- **Job** (exists): only open jobs can be chosen.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of accepted resumes in an upload become applications for the chosen job, or are listed with the reason they did not.
- **SC-002**: An application created by upload from a PDF, DOCX or TXT file gets the same score, screening result and shortlisting outcome as the same resume would get from the hiring mailbox for the same job. For JPEG files this is best-effort, because text recognition may misread words.
- **SC-003**: A recruiter can pick a job and a folder and start an upload in under 30 seconds, in at most four interactions after clicking the button.
- **SC-004**: An upload of 50 resumes shows every file on the progress page, and the recruiter is on that page within 5 seconds of starting.
- **SC-005**: Uploading the same folder twice for the same job creates no new applications the second time.
- **SC-006**: No candidate receives any message as a result of an upload.

## Assumptions

- **Job post means an existing open job.** Creating a job from pasted posting text is out of scope (the job form autofill in spec 008 already covers drafting a job).
- **Folder means a folder picked in the browser.** Reading a folder path on the server and a command-line upload are out of scope.
- **Consent basis.** A resume a recruiter uploads did not come from the candidate directly, so neither the careers-form consent nor the mailbox's implied consent applies. The recruiter's confirmation that they have the right to process the resumes is recorded as the basis. The wording is a draft pending data-protection review, like the interview notice.
- **Limits.** 200 files per upload (confirmed) and 5 MB per file. 200 keeps one upload to a manageable batch for scoring and AI cost.
- **Every resume needs an email address.** Duplicates are detected by email, so a resume without one is skipped rather than risk duplicate candidates.
- **JPEG is for uploads only.** The careers form and the hiring mailbox keep accepting PDF, DOCX and TXT. Text recognition for scanned PDFs and for other image types (PNG, HEIC) is out of scope.
- **Text recognition is approximate.** A recognised JPEG may score a little lower than the same resume as a PDF if words are misread; the recruiter sees the score and decides as usual. Integrity screening's hidden-text check does not apply to images (there is no hidden layer).
- **No job matching.** The job is chosen up front, so no subject or resume-text matching is used.
- **Only logged-in recruiters can upload,** like the mailbox fetch.
