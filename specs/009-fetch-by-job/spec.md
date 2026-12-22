# Feature Specification: Fetch Email Resumes by Job

**Feature Branch**: `009-fetch-by-job`

**Created**: 2026-12-22

**Status**: Implemented

**Input**: User description: "Filter the Fetch email resumes button: before fetching, the recruiter selects which job to fetch applicants for and how many applicants they want. Job matching stays subject-only, as today."

## Clarifications

### Session 2026-12-22

- Q: Should the panel also offer an "All open jobs" choice? → A: Yes, as an option. One job is the usual pick; "All open jobs" keeps today's behaviour one click away.
- Q: Does the applicant count mean new applications created or emails read? → A: New applications created.
- Q: If the newest unread emails don't hold enough applicants for the chosen job, should the fetch keep reading older unread mail? → A: Yes. It keeps reading older unread mail until the count is met, the mailbox runs out, or 500 emails have been checked.
- Q: Should jobs be ranked by title terms covered (short forms and phrases counting as one term), even if a few of today's exact matches move? → A: Yes. Rank by terms covered, then exactly-matched terms, then job age.
- Q: Should recruiters see when an applicant was filed by a close match? → A: Yes. The fetch result marks it "close match", and the candidate page shows "Matched by close subject: <subject>".

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Fetch applicants for one chosen job (Priority: P1)

A recruiter is working on one role (for example "AI/ML Engineer") and wants only that role's new applicants from the hiring mailbox, not every role's. On the Jobs page they click **Fetch email resumes**. Instead of fetching straight away, a small panel opens. It lists the open jobs and an "All open jobs" choice. They pick one job and start the fetch. Only emails whose subject matches that job (by the subject rules, including close matching from Story 4) become applications. Emails meant for other jobs are left in the mailbox untouched, so a later fetch for those jobs still finds them.

**Why this priority**: This is the core of the request: the recruiter controls which job the fetch works for.

**Independent Test**: Put unread emails for two different jobs in a stubbed mailbox, fetch for one job, and check that only that job gets new applications and that the other job's emails are still unread.

**Acceptance Scenarios**:

1. **Given** unread emails for "AI/ML Engineer" and "Full Stack Developer", **When** the recruiter fetches for "AI/ML Engineer", **Then** only "AI/ML Engineer" applications are created and the "Full Stack Developer" emails stay unread.
2. **Given** the panel is open, **When** the recruiter looks at the job list, **Then** it shows the open jobs by title, plus "All open jobs".
5. **Given** the recruiter picks "All open jobs", **When** the fetch runs, **Then** every email is filed under its matched open job, as today, still up to the chosen count.
3. **Given** an email whose subject matches no job, **When** a fetch for any job runs, **Then** it is handled as today (`no job match`, left unread).
4. **Given** the panel is open, **When** the recruiter closes it without starting, **Then** nothing is fetched.

---

### User Story 2 - Limit how many applicants one fetch brings in (Priority: P1)

The recruiter wants to bring in a manageable batch, say 10 applicants, rather than everything waiting in the mailbox. In the same panel they enter how many applicants they want. The fetch stops once that many new applications have been created for the chosen job. Emails it did not get to stay unread for the next fetch.

**Why this priority**: The user asked for it explicitly, together with the job choice. It controls workload and AI cost per fetch.

**Independent Test**: Put 8 unread matching emails in a stubbed mailbox, fetch with a limit of 3, and check that exactly 3 applications are created and the other 5 emails are still unread.

**Acceptance Scenarios**:

1. **Given** 8 matching unread emails, **When** the recruiter fetches with a limit of 3, **Then** 3 new applications are created and the remaining 5 matching emails stay unread.
2. **Given** a limit of 5 and only 2 matching emails, **When** the fetch runs, **Then** 2 applications are created and the result says so plainly.
3. **Given** matching emails that are duplicates or have no resume, **When** the fetch runs, **Then** they do not count toward the limit and are handled as today.
4. **Given** only 2 matching emails among the newest 100 unread but 5 more among older unread mail, **When** the recruiter fetches with a limit of 5, **Then** the fetch reads further back and creates 5 applications.
5. **Given** a number outside the allowed range (0, negative, not a number, above the cap), **When** the recruiter submits, **Then** the fetch does not start and the panel explains the allowed range.

---

### User Story 3 - See and audit what the filtered fetch did (Priority: P2)

After the fetch, the recruiter sees the usual progress page and one-line result, now naming the chosen job and the limit (for example "AI/ML Engineer, up to 10: 3 new, 1 duplicate; 4 emails for other jobs left unread"). The audit log records who fetched, for which job and with what limit.

**Why this priority**: Without it the recruiter cannot tell why emails were left in the mailbox, and the audit trail would miss the filter.

**Independent Test**: Run a filtered fetch and check the result line and the audit entry include the job and limit.

**Acceptance Scenarios**:

1. **Given** a finished filtered fetch, **When** the recruiter views the result, **Then** it names the job, the limit, the counts by outcome and how many emails were left for other jobs or because the limit was reached.
2. **Given** a filtered fetch starts, **When** the audit log is opened, **Then** an entry shows the recruiter, the job and the limit.

---

### User Story 4 - Match subjects that are close to a job title (Priority: P1)

Applicants rarely copy the job title exactly. One writes "ML Engg" for "Machine Learning Engineer", another "Fullstack dev" for "Full Stack Developer", another misspells "Data Scientst". Today such an email shares no exact word with the title, so it is left as `no job match` even though a person would see at once which job it is for. The system should treat subjects that are close to a job title as matching that job. Only the subject is used, as today.

**Why this priority**: With the job filter, an applicant whose subject is close but not exact would never be fetched for the right job. Close matching makes the filter useful on real mail.

**Independent Test**: Put unread emails with close-but-not-exact subjects in a stubbed mailbox, fetch for the intended job, and check that each one becomes an application for that job.

**Acceptance Scenarios**:

1. **Given** an open job "Machine Learning Engineer", **When** an email arrives with subject "ML Engg application", **Then** it is matched to that job.
2. **Given** an open job "Full Stack Developer", **When** the subject is "Fullstack dev resume", **Then** it is matched to that job.
3. **Given** an open job "Data Scientist", **When** the subject is "Data Scientst", **Then** it is matched to that job.
4. **Given** an open job "AI/ML Intern", **When** the subject is "AI intern", **Then** it is matched to that job (as today).
5. **Given** open jobs "Data Scientist" and "Data Engineer", **When** the subject is "Data Scientst", **Then** it is matched to "Data Scientist": a closer match always beats a looser one.
6. **Given** an applicant matched by a close match, **When** the recruiter opens the candidate page, **Then** it shows "Matched by close subject: <subject>", and the fetch result marks that email "close match".
7. **Given** a subject that is close to no open job title, **When** it is fetched, **Then** it is `no job match` and left unread, as today.

---

### Edge Cases

- **No open jobs:** the panel says there are no open jobs to fetch for and offers no Start.
- **The chosen job is closed or deleted** between opening the panel and starting: the fetch does not start and the recruiter is told why.
- **A fetch is already running:** the recruiter is taken to that running fetch, as today, and no second fetch starts.
- **Matching emails sit deep in the mailbox:** a fetch reads unread mail newest first, page by page, and stops when the count is met, unread mail runs out, or 500 emails have been checked. If it stops at 500, the result says so, so the recruiter knows to fetch again.
- **A subject ties between two jobs:** the tie rule (FR-004b) picks one job. If it is not the chosen job, the email is left unread.
- **The mailbox can't be reached:** reported as today, and nothing is created.
- **Group-inbox mode:** posts have no read flag, so "left unread" means "not turned into an application". A later fetch for the right job still picks them up because they were never recorded.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Clicking **Fetch email resumes** MUST open a panel before any mailbox access. The panel has a job choice and an applicant count.
- **FR-002**: The job choice MUST list the open jobs by title, plus "All open jobs". Exactly one choice is required. It defaults to the first open job.
- **FR-003**: The applicant count MUST be a whole number from 1 to 100. It MUST default to 10.
- **FR-004**: Every fetch MUST choose each email's job from the email subject only. No job codes, no per-job addresses and no reading of body or resume text to pick the job.
- **FR-004a**: Subject matching MUST treat these as the same word as the job title's:
  - common short forms: "ML" for "machine learning", "AI" for "artificial intelligence", "dev" for "developer", "engg" or "eng" for "engineer", "mgr" for "manager", "sr"/"jr" ignored like "senior"/"junior", and similar
  - words joined or split differently: "fullstack" for "full stack", "frontend" for "front end"
  - small spelling mistakes in words of 5 or more letters: one wrong, missing or extra letter, or two swapped letters
- **FR-004b**: Jobs MUST be ranked by how many of the job title's terms the subject covers, exactly or closely. A phrase and its short form count as one term ("machine learning" = "ML"). Ties go to more exactly-matched terms, then to the job created first. At least one covered term is needed to match.
- **FR-004c**: Matching MUST be fixed rules that give the same answer for the same subject and job titles, with no AI call. Each email's result MUST record whether it matched exactly or closely.
- **FR-004d**: Close matching applies to every fetch, filtered or not, including the command-line poll. A subject that matches a job exactly today MAY move to another job only when that job covers more of the subject's terms once short forms, phrases and typos count (for example "Machine Learning Intern" moves from "Machine Learning Engineer" to "AI/ML Intern").
- **FR-004e**: An application created from a close match MUST show "Matched by close subject: <subject>" on the candidate page. The fetch progress page MUST mark that email "close match". A match is "close" when the winning job had no exact word in common with the subject, or when close words broke a tie on exact words. Otherwise it is "exact". The note is visible only to logged-in recruiters, the same people who can already see the subject in the audit log.
- **FR-005**: A filtered fetch MUST create applications only for emails whose matched job is the chosen job.
- **FR-006**: An email whose matched job is another open job MUST NOT be changed. No application is created, it is not marked read, and no resume is stored.
- **FR-007**: The count MUST limit new applications created. Duplicates, already-seen emails, emails without a resume and errors MUST NOT count toward it.
- **FR-008**: Once the count is reached, the fetch MUST stop handling further emails and leave them unread.
- **FR-008a**: When too few applicants have been found, a fetch MUST keep reading older unread mail, newest first. It stops at whichever comes first: the count is met, unread mail runs out, or 500 emails have been checked. The 500 counts every email read, whatever its outcome (already seen, other job, no match and so on).
- **FR-008b**: "Left at limit" counts the in-scope emails the fetch had already read but did not handle because the count was reached. The fetch MUST NOT read further just to count leftovers. This applies to one job and to "All open jobs".
- **FR-009**: An email with no job match MUST stay unread for a person. This now holds even when it has no resume: the subject is checked first. In-scope emails with no resume, and duplicates, MUST be handled as today.
- **FR-010**: The fetch progress page and result line MUST name the chosen job (or "All open jobs") and the limit. The progress page lists one row per in-scope email handled; emails for other jobs, with no job match or already seen appear only as counts, not rows. They MUST report three counts: emails left for other jobs, emails left because the limit was reached, and whether the 500-email ceiling stopped the fetch.
- **FR-010a**: The result line MUST follow this pattern, leaving out parts that are zero: "<Job title | All open jobs>, up to <N>: <a> new, <b> duplicate, <c> no resume, <d> already seen, <e> no job match, <f> error. Left unread: <g> for other jobs, <h> after reaching the limit. Stopped after checking 500 emails; fetch again for more." The last sentence appears only when the ceiling was hit. If nothing at all was found: "<Job>, up to <N>: no new applicants in the mailbox." 
- **FR-011**: Starting a fetch MUST be audited with the recruiter, the job (or all jobs) and the limit. Finishing a fetch MUST be audited with the counts by outcome, emails read and whether the ceiling was hit. Each ingested email's audit entry MUST include the match kind. Each application created MUST record whether its job was matched exactly or closely.
- **FR-012**: The server MUST reject a start request with a missing or closed job or a count outside the allowed range, without touching the mailbox. A rejected request is not audited, because nothing happened. The panel reopens with one of these messages:
  - no open jobs: "There are no open jobs to fetch applicants for."
  - closed or unknown job: "That job is no longer open. Pick another job."
  - bad count: "Enter a whole number of applicants from 1 to 100."
- **FR-013**: The command-line poll MUST keep working with today's behaviour (all open jobs, no applicant limit) when given no options. It reads up to the configured per-fetch read limit, as today. The web fetch ignores that setting and uses the 1–100 count and the 500-email ceiling.
- **FR-014**: Scoring, screening, automatic shortlisting and every other step after intake MUST be unchanged for applications the filtered fetch creates.
- **FR-015**: The stored match subject MUST be deleted with its application, like every other part of an application.

### Key Entities

- **Fetch run** (exists today): one mailbox fetch with its progress and outcome tally. It gains the chosen job (or all jobs), the applicant limit, the counts of emails left for other jobs or left at the limit, and whether the 500 ceiling was hit.
- **Application** (exists): gains how its job was matched (exact or close) and, for email intake, the subject it was matched from.
- **Job** (exists): only open jobs can be chosen.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In a fetch for one job, 100% of new applications belong to that job.
- **SC-002**: 100% of emails matched to other jobs are still unread after a filtered fetch, and a later fetch for their job picks them up.
- **SC-003**: The number of new applications never exceeds the number the recruiter entered.
- **SC-004**: A recruiter can choose a job and count and start a fetch in under 15 seconds, in at most three interactions after clicking the button.
- **SC-005**: The result line alone lets the recruiter tell how many applicants came in and why other emails were left in the mailbox.
- **SC-006**: On a test set of at least 20 close-but-not-exact subjects, with at least 5 each of short forms, joined or split words and one-letter typos, at least 90% are matched to the intended job. A subject that matches exactly today changes job only when the new job covers more of its terms.

## Assumptions

- **Default count is 10.** The count can be 1 to 100. The 500-email ceiling is how far back one fetch reads.
- **Emails are taken newest first, as today.** The limit takes the newest matching emails.
- **Close matching is rule-based, not AI.** It is repeatable and explainable, it costs nothing, and the subject (which may hold the applicant's name) is never sent to a third party. The list of short forms lives in one place so it can grow.
- **Known weak spot.** A single shared or close word is still enough to match, so a vague subject like "Engineer role" can be filed under the wrong engineering job. Stricter matching is out of scope.
- **Only recruiters who are logged in can use the panel.** This is the same as the existing button.
