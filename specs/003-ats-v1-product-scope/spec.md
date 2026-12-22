# Feature Specification: ATS Version 1 Product Scope

**Feature Branch**: `003-ats-v1-product-scope` (no git branch created)

**Created**: 2026-12-17

**Status**: Draft, for leadership review

**Input**: User description: "ATS system. Mention all the features that are already present, and the other features I want in version 1: every factual check gets its own tab on the candidate's profile (score, resume text, and a formatted resume view to industry standard instead of the current unformatted text); for the AI interview, add web proctoring and verification questions, and list all the other AI interview features. Written in business terms so it can be sent to my boss, who will finalize the AI interview features."

## Purpose of This Document

This document describes the Applicant Tracking System (ATS) as it will stand at Version 1. It has three parts:

1. **What the product already does today** (see *Current Capabilities*), so leadership sees the full picture.
2. **What is new in Version 1** (see *User Scenarios & Testing* and *Requirements*): a better candidate profile with a formatted resume, a scorecard that shows the ATS score and the integrity screening results together, and a dedicated tab for each integrity check; a live pipeline view that shows resume processing step by step instead of a loading bar; and two additions to the AI interview, proctoring and verification questions.
3. **Decisions we need from leadership** (see *Decisions for Leadership*), mainly about the AI interview. Each has a recommended default, so work can start even before every decision is made.

## Current Capabilities (Already Delivered)

### Careers site (public)
- Candidates browse open jobs and apply with a resume (PDF, Word or text).
- Candidates must give consent to apply. The same candidate cannot apply to the same job twice.
- Only jobs the recruiter has marked open accept applications.

### Recruiter workspace (login required)
- **Job setup.** Recruiters define each job: title, description, required skills, nice-to-have skills, "knockout" skills, minimum years of experience, education level, the score needed to shortlist or reject, whether AI scoring is used, whether automatic shortlisting is on, and the AI interview difficulty.
- **Hiring mailbox intake.** One click (or a command) pulls resumes from the hiring email inbox. Each email is filed under the open job whose title best matches the email subject. Emails that match no job, have no resume or are duplicates are skipped and counted in a summary. Emailing a resume counts as consent. Today the recruiter sees only a loading indicator while this runs, and a one-line summary at the end; scoring and screening then continue in the background with no visible progress.
- **Dashboard and lists.** Recruiters see all candidates by job and status, a count of shortlisted candidates, a list of automated rejections awaiting confirmation, and a dedicated Shortlisted tab.
- **Audit trail.** Every scoring run, integrity check, decision, rejection notice, resume view, mailbox fetch, interview invitation and deletion is recorded and viewable.
- **Demo data.** The recruiter can reset the system to sample jobs and candidates for demonstrations.

### Resume scoring
- Each resume is scored 0–100 against the job using fixed, explainable rules: required skills (55), nice-to-have skills (15), experience (20) and education (10).
- A missed knockout skill, or a resume with almost no readable text, goes to a person for review instead of being rejected.
- The system gives a suggestion (shortlist, review or reject). The recruiter's decision is kept separately.
- An optional AI second opinion can be averaged into the score, and an AI-written review summarises the candidate. If either AI service is down, scoring still completes.
- Names, contact details and demographic details are removed before anything is scored or sent to an AI service.

### Resume integrity screening
- **Factual checks** run automatically on every application:
  - *Timeline*: overlapping full-time roles, job-title regressions and implausible title jumps.
  - *Skill history*: more years claimed with a tool than the tool has existed, or more total years than the dated work history allows.
  - *Document*: hidden text in the file (white text, tiny text, off-page text).
  - *Duplicates*: wording nearly identical to another person's application, or a phone number or email shared by different people.
- **AI plausibility notes** are prompts for a person to look at. They never reject anyone.
- A factual finding rejects the application automatically. The recruiter confirms the rejection (which sends the candidate a notice that never includes findings or scores) or overturns it, after which the system will not reject that application again.
- Candidates never see findings.

### Automatic shortlisting
- A clean application that scores at or above the job's shortlist threshold, with no missed knockout, enough resume text and no integrity finding of any kind, is shortlisted by the system when the job allows it.
- The recruiter can confirm or overturn it. The system never emails or invites the candidate on its own.

### AI interviews (current)
- A recruiter sets up an interview for a candidate and sends an invitation with a private link. Invitations work only for shortlisted candidates who have an email address.
- The candidate agrees to a notice before starting, and the agreement and its time are stored.
- AI writes the questions from the job posting and, when personalised, a few masked resume snippets. Each question follows from the previous question.
- Difficulty (easy, medium, hard) is set per job, so every candidate for a job is interviewed at the same level.
- AI marks each answer against 3 to 6 criteria. Scores, the verdict and the readiness band are calculated by fixed rules, not by the AI. Grading never sees the resume or the job posting.
- The recruiter reads a report: per-question results, overall tally, average, readiness band and narrative.
- Candidates never see scores, verdicts or reference answers.
- Optional voice (spoken questions and spoken answers) when the speech service is running.
- If a step fails, it can be retried alone. If only the final summary fails, the interview still completes.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Read a Candidate's Resume in a Clean, Standard Format (Priority: P1)

A recruiter opens a candidate and sees, next to the score, the resume laid out the way a professional resume is normally organised: clear sections for summary, work experience (most recent first), education, skills, certifications and projects, with consistent headings, dates and bullet points. Today the resume appears as one block of unformatted text that is hard to scan. The original wording is never changed, and the recruiter can always switch to the original file and plain extracted text.

**Why this priority**: Every recruiter reviews a resume for every candidate. A readable resume saves time on each one and underpins every other tab. It is the most visible improvement in Version 1.

**Independent Test**: Open candidates with PDF, Word and plain-text resumes and confirm each shows a sectioned, readable resume alongside the original text. Delivers value even if no other Version 1 item is built.

**Acceptance Scenarios**:

1. **Given** a candidate with a typical resume, **When** the recruiter opens the Resume tab, **Then** the resume appears in standard sections in a consistent order, with the most recent job first.
2. **Given** a resume that does not follow a standard layout, **When** the sections cannot be identified with confidence, **Then** the unrecognised content is shown in an "Other" section instead of being dropped, and the recruiter is told it could not be fully organised.
3. **Given** any formatted resume, **When** the recruiter compares it with the original, **Then** no words, dates or numbers have been added, removed or changed.
4. **Given** a formatted resume, **When** the recruiter chooses "Original", **Then** the plain extracted text and the original file are available.
5. **Given** the recruiter opens a resume, **When** the page loads, **Then** the view is recorded in the audit trail, as it is today.

---

### User Story 2 - A Candidate Profile with Clear Tabs (Priority: P1)

When a recruiter selects a candidate, the profile is organised into tabs so each kind of information has its own place: an **Overview** (score, score breakdown, machine suggestion, decision and decision controls, automated-decision banners), the **Resume**, one tab per integrity check, and the **Interview** (when one exists). The recruiter always sees the candidate's name, job, score and current decision above the tabs, whichever tab is open.

**Why this priority**: The profile is the recruiter's main working page. Tabs are the structure that Stories 1, 3 and 4 plug into.

**Independent Test**: Open any candidate and confirm the header and every tab appear, each tab opens without leaving the page, and decision controls still work from the Overview.

**Acceptance Scenarios**:

1. **Given** any candidate, **When** the recruiter opens the profile, **Then** the header shows name, job, score and decision, and the Overview tab is selected.
2. **Given** a candidate with no interview, **When** the profile opens, **Then** the Interview tab either does not appear or says no interview has been set up and offers to set one up.
3. **Given** the recruiter confirms or overturns an automated decision, **When** they switch tabs, **Then** the header and every tab show the new state.
4. **Given** a shared link to a profile tab, **When** another signed-in recruiter opens it, **Then** it opens on that tab.

---

### User Story 3 - A Dedicated Tab for Every Factual Check, and Screening Results on the Scorecard (Priority: P1)

When a recruiter clicks on a candidate, the first thing they see is a scorecard, like a mark sheet: the ATS score and its breakdown, and right beside it the integrity screening results. The scorecard lists each screening step (timeline, skill history, document, duplicates, AI plausibility notes) with its result and a count of flagged items, plus the overall screening outcome (clear, items to verify, or rejected automatically). The recruiter does not have to open another page to know whether screening found anything. Each line links to that check's own tab.

For each factual integrity check (timeline, skill history, document, duplicates), and for the AI plausibility notes, the profile has its own tab. Each tab shows: the result (passed, flagged, not run or could not run), a plain-language explanation of what was examined, what was found, the evidence behind it (for example, the two overlapping jobs and their dates, or the other application with matching wording), and a control to mark each finding as checked. Passing checks are shown as passed, so the recruiter can see the check ran and found nothing.

**Why this priority**: An automated rejection is a serious outcome. Recruiters must be able to see exactly why a check flagged someone and judge it. Today findings appear together in one panel, so evidence is hard to follow.

**Independent Test**: Open a candidate flagged by each check type and confirm each tab shows its result, explanation and evidence. Open a clean candidate and confirm every tab shows "passed".

**Acceptance Scenarios**:

1. **Given** a candidate flagged for overlapping jobs, **When** the recruiter opens the Timeline tab, **Then** it lists each overlapping pair with the roles, employers and dates.
2. **Given** a candidate with claimed skill years that exceed what is possible, **When** the recruiter opens the Skill History tab, **Then** it shows each claim next to the limit it breaks.
3. **Given** a candidate whose file contains hidden text, **When** the recruiter opens the Document tab, **Then** it shows what was hidden and how (white, tiny or off-page).
4. **Given** a candidate whose wording matches another application, **When** the recruiter opens the Duplicates tab, **Then** it links to the other application and shows the matching passages.
5. **Given** a check that did not run or failed, **When** the recruiter opens its tab, **Then** it says so clearly and never shows "passed".
6. **Given** a clean candidate, **When** the recruiter opens any check tab, **Then** it says the check ran and found nothing.
7. **Given** the recruiter marks a finding as checked, **When** they return, **Then** it stays marked and the action is recorded in the audit trail.
8. **Given** a tab with flagged findings, **When** the profile is viewed, **Then** the tab label shows a flag count so the recruiter knows which tabs need attention before opening them.
9. **Given** an AI plausibility note, **When** it is shown, **Then** it is labelled as a prompt for a person and not as a fact, and it never counts as grounds for rejection.
10. **Given** any candidate, **When** the recruiter opens the profile, **Then** the scorecard on the first screen shows the ATS score breakdown and a screening summary with one line per check (result and flagged count), without opening any tab.
11. **Given** a scorecard line for a check, **When** the recruiter selects it, **Then** that check's tab opens.
12. **Given** an application that has not finished screening, **When** the profile is opened, **Then** the scorecard shows which checks are still pending and which are done.

---

### User Story 4 - Proctored AI Interviews (Priority: P2)

When a candidate takes an AI interview, the system watches for signs that the candidate is not completing it honestly and independently, and records what it sees for the recruiter. The candidate is told beforehand exactly what is monitored and must agree. During the interview the system can notice, for example: the candidate leaving the interview window or switching tabs, pasting text into answers, the camera showing no face or more than one face, the camera or microphone being turned off, and the interview being opened in a second window. The recruiter's report shows a timeline of these events, each tied to the question it happened on, plus an overall integrity rating (clean, some concerns, serious concerns). Proctoring raises flags for a person to judge. It never rejects a candidate or changes their result by itself.

**Why this priority**: Leadership asked for it, and it protects the credibility of interview results. It is a P2 because it depends on decisions in *Decisions for Leadership* (what is monitored, what is stored, how long).

**Independent Test**: Run an interview and trigger each monitored behaviour, then confirm the recruiter's report shows each event on the right question. Run a clean interview and confirm the report shows a clean rating.

**Acceptance Scenarios**:

1. **Given** an invited candidate, **When** they open the interview link, **Then** they see a plain-language description of what is monitored, what is kept and for how long, and must agree before anything is recorded or the interview starts.
2. **Given** the candidate declines monitoring, **When** they try to proceed, **Then** the interview does not start and they are told how to contact the recruiter (see decision D2).
3. **Given** a candidate who leaves the interview window or switches tabs, **When** the event happens, **Then** it is recorded with the time and question number, and the candidate sees a gentle reminder.
4. **Given** a candidate who pastes text into an answer, **When** it happens, **Then** it is recorded for the recruiter.
5. **Given** the camera shows no face, or more than one face, for longer than a short allowance, **When** it happens, **Then** it is recorded for the recruiter.
6. **Given** the camera or microphone is blocked or unplugged mid-interview, **When** it happens, **Then** the candidate is told how to fix it, the interview pauses where possible, and the event is recorded.
7. **Given** a finished interview, **When** the recruiter opens the Interview tab, **Then** a Proctoring section shows the overall rating and a timeline of events, and any stored snapshots, with the question each belongs to.
8. **Given** any proctoring flags, **When** the interview is graded, **Then** the score and verdict are unchanged. Flags are shown beside them and never alter them.
9. **Given** a technical problem on the candidate's side (for example a camera that never worked), **When** the recruiter reviews the report, **Then** the report shows that monitoring was unavailable and does not treat it as misconduct.
10. **Given** the retention period set by leadership has passed, **When** the cleanup runs, **Then** proctoring recordings are deleted and the deletion is recorded in the audit trail.

---

### User Story 5 - Verification Questions in the AI Interview (Priority: P2)

Inside the interview, the AI asks a small number of verification questions designed to check that the candidate really has the experience on the resume. These are questions only someone who did the work could answer comfortably, for example how a project listed on the resume was set up, what a specific tool was used for in a named role, or what went wrong and how it was fixed. The recruiter's report shows these separately from the job-skill questions, each with the resume claim it tests and a result (consistent, partly consistent, not consistent, or unclear), so a recruiter can follow up. Verification results are signals for a person to weigh. They never reject a candidate or change the interview score by themselves.

**Why this priority**: It closes the gap between what a resume says and what a candidate can discuss, and it complements the factual checks. It is P2 because it builds on the interview and on decisions in *Decisions for Leadership*.

**Independent Test**: Run an interview for a candidate whose resume lists specific projects and tools and confirm the interview includes verification questions tied to those claims and that the report lists them separately.

**Acceptance Scenarios**:

1. **Given** a candidate with a resume, **When** the interview is prepared, **Then** a configured number of verification questions are planned from specific, checkable claims on the resume.
2. **Given** a resume with too few specific claims, **When** the interview is prepared, **Then** fewer verification questions are asked, and the report says why.
3. **Given** the candidate answers a verification question, **When** the report is shown, **Then** it names the claim tested, the answer summary and the result.
4. **Given** the report is shown, **When** the recruiter views verification results, **Then** they are separate from the job-skill score, and the job-skill score is unchanged by them.
5. **Given** a verification question, **When** it is written, **Then** it uses only masked resume content and contains no personal identifiers, and the candidate never sees the claim being tested or the expected answer.
6. **Given** an interview where the verification step fails, **When** the recruiter views the report, **Then** the rest of the interview still completes and the report says verification could not be completed.
7. **Given** the candidate's answer contradicts the resume, **When** the report is shown, **Then** it is flagged for the recruiter and no automatic decision is made.

---

### User Story 6 - Interview Features Leadership Can Choose to Include (Priority: P3)

Leadership will finalize the Version 1 interview feature set. A candidate list of interview features is provided in *Interview Feature Menu*, grouped by area, each with a recommendation. This story is satisfied when leadership has marked each item as in or out for Version 1 and the delivered Version 1 matches that list.

**Why this priority**: It gates scope but needs no build work by itself.

**Independent Test**: Confirm every menu item has a recorded in/out decision and that the delivered interview matches.

**Acceptance Scenarios**:

1. **Given** the menu, **When** leadership reviews it, **Then** each item is marked in or out for Version 1.
2. **Given** an item marked out, **When** Version 1 ships, **Then** the feature is not present, and it is listed as a later release.

---

### User Story 7 - Watch Resume Processing as a Live Pipeline (Priority: P1)

When the recruiter clicks **Fetch email resumes** (and when a candidate applies through the careers form), the screen shows a pipeline instead of a plain loading bar. The pipeline lists the stages in order and shows where each resume is right now:

1. **Retrieve**: reading the inbox and downloading resumes
2. **Read and organise**: extracting the resume text
3. **ATS scoring**: scoring against the job
4. **Integrity screening**, shown as its own sub-steps: timeline, skill history, document, duplicates, AI plausibility notes
5. **Automatic decisions**: automatic rejection or automatic shortlisting, if any applies
6. **Done**: ready for the recruiter, with a link to the candidate

Each stage shows pending, running, done, flagged or failed, and an overall progress bar shows how many resumes and how many steps are complete. The recruiter can watch it run, leave the page and come back, and see the same progress. When it finishes, the recruiter sees the tally (new, duplicate, no job match, no resume, failed) and a list of processed candidates with their score and screening outcome, each linking to the profile.

**Why this priority**: Today the recruiter cannot tell whether the system is working, stuck or finished, and screening runs invisibly afterwards. Showing the pipeline builds trust in automated decisions and helps recruiters spot problems early.

**Independent Test**: Fetch a mailbox containing several resumes (including a duplicate, an unmatched email and a resume that will be flagged) and confirm the pipeline shows each stage moving in order and ends with an accurate tally and candidate list.

**Acceptance Scenarios**:

1. **Given** the recruiter clicks Fetch email resumes, **When** processing starts, **Then** a pipeline of the stages above appears immediately, with the current stage highlighted.
2. **Given** several resumes are processed, **When** each moves through the stages, **Then** the recruiter sees per-resume progress and an overall progress bar showing resumes completed out of the total.
3. **Given** a stage finishes, **When** it succeeds, **Then** it is marked done. If it finds something, it is marked flagged with a count, and if it fails, it is marked failed with a short reason.
4. **Given** one check fails or an AI service is unavailable, **When** processing continues, **Then** the other stages still complete, and the pipeline shows exactly which step failed (as scoring is not blocked today).
5. **Given** processing is under way, **When** the recruiter leaves the page and returns, **Then** the pipeline shows the current real progress and not a restart.
6. **Given** an email is a duplicate, has no resume, or matches no job, **When** the run finishes, **Then** it appears in the tally with its reason, and does not appear as a stuck stage.
7. **Given** processing is complete, **When** the recruiter views the results, **Then** each processed candidate shows score, screening outcome and any automatic decision, and links to the profile.
8. **Given** a candidate applies through the careers form, **When** the recruiter opens that candidate's profile before processing ends, **Then** the profile shows the same pipeline progress for that application.
9. **Given** a pipeline run, **When** it finishes, **Then** the fetch is recorded in the audit trail, as it is today.

---

### Edge Cases

- **Scanned or image-only resumes**: With almost no readable text, the formatted view shows what was readable, says the resume could not be fully read, and the candidate goes to review as today.
- **Very long or multi-column resumes**: Sections stay in a sensible order, and nothing is dropped. Anything uncertain goes to "Other".
- **Resumes in a language the system does not support well**: The formatted view falls back to the original text with a note.
- **Resume replaced or re-scored**: The formatted view and every check tab update to match, and stale results are not shown.
- **Candidate with no findings anywhere**: All check tabs show passed. There is no empty or broken page.
- **Candidate has a person's decision and later findings appear**: Findings show on their tabs, but the decision is not changed by the system (existing rule).
- **Candidate on a shared computer or with a poor connection during proctoring**: Dropped connections are recorded as technical interruptions, not misconduct. The candidate can resume the interview.
- **Candidate with a disability or without a camera**: Leadership decides the alternative route (decision D3). Until decided, the default is that a recruiter can approve an unmonitored interview for that candidate, and that fact is recorded in the report.
- **Candidate uses assistive technology that causes window or focus changes**: The recruiter's report must make clear these are signals to judge, not proof.
- **Proctoring data requested for deletion by the candidate**: Recordings and events are deleted with the application, as other candidate data is today.
- **Verification question asks about something not on the resume**: This must not occur. Questions come only from resume content.
- **Interview already in progress when Version 1 is released**: It completes under the old rules and shows no proctoring or verification section.
- **Large mailbox (for example 100 resumes)**: The pipeline stays readable by summarising per stage and letting the recruiter expand individual resumes.
- **Recruiter closes the browser mid-run**: Processing continues. On return, the pipeline or the finished tally is shown.
- **Two recruiters fetch at the same time**: The same email is not processed twice (as today), and each sees an accurate view.
- **Stage takes unusually long**: The pipeline shows that stage as still running with elapsed time, not as an error, until a time limit is reached, then marks it failed and moves on.

## Requirements *(mandatory)*

### Functional Requirements

#### Candidate profile and formatted resume

- **FR-001**: The candidate profile MUST be organised into tabs: Overview, Resume, one tab for each integrity check, and Interview.
- **FR-002**: A header showing the candidate's name, job, score and current decision MUST remain visible on every tab.
- **FR-003**: The Overview tab MUST show the total score with its breakdown, the machine suggestion, the recruiter's decision and decision controls, and any automated-decision banner (automated rejection or automatic shortlist) with its confirm and overturn actions.
- **FR-003a**: The Overview tab MUST show a scorecard with the ATS score breakdown and, beside it, an integrity screening summary: one line per check (timeline, skill history, document, duplicates, AI plausibility notes) with its status and flagged count, plus the overall screening outcome (clear, items to verify, rejected automatically). Each line MUST open that check's tab.
- **FR-003b**: The scorecard MUST show which screening checks are still pending when screening has not finished.
- **FR-004**: The Resume tab MUST show the resume organised into standard sections (summary, work experience, education, skills, certifications, projects, other), with work experience and education most recent first.
- **FR-005**: The formatted resume MUST NOT add, remove, reword or change any content of the original resume. It changes layout only.
- **FR-006**: Content that cannot be assigned to a section MUST appear in an "Other" section and MUST NOT be dropped.
- **FR-007**: The Resume tab MUST let the recruiter switch to the original extracted text and the original file.
- **FR-008**: The Resume tab MUST tell the recruiter when the resume could not be fully organised or read.
- **FR-009**: Each resume view MUST continue to be recorded in the audit trail.
- **FR-010**: The system MUST keep the existing rules that scoring and all AI services see only identity-masked text. The recruiter's formatted view MAY show the candidate's identity because the recruiter is entitled to see it today.
- **FR-011**: A profile tab MUST be directly linkable so a recruiter can share a link to a specific tab.

#### Factual-check tabs

- **FR-012**: Each factual check (timeline, skill history, document, duplicates) MUST have its own tab.
- **FR-013**: The AI plausibility notes MUST have their own tab, labelled as prompts for a person and not as facts.
- **FR-014**: Every check tab MUST show a status: passed, flagged, not run, or could not run.
- **FR-015**: Every check tab MUST explain in plain language what the check examines.
- **FR-016**: For each finding, the tab MUST show the evidence: for timeline, the roles and dates; for skill history, the claim and the limit it breaks; for document, what was hidden and how; for duplicates, the other application and the matching passages or shared contact detail.
- **FR-017**: A recruiter MUST be able to mark each finding as checked, and the mark MUST persist and be recorded in the audit trail.
- **FR-018**: Each tab label MUST show how many unchecked findings it has.
- **FR-019**: A passed check MUST say the check ran and found nothing. A check that did not run or failed MUST NOT show as passed.
- **FR-020**: For an automated rejection, the profile MUST show which checks produced it and link to those tabs.
- **FR-021**: Findings MUST remain invisible to candidates.
- **FR-022**: Existing screening behaviour (automatic rejection on factual findings, recruiter confirm or overturn, candidate notice, withdrawal on re-score) MUST remain unchanged.

#### Processing pipeline view

- **FR-022a**: Fetching email resumes MUST show a pipeline view, not only a loading bar, with these stages in order: retrieve, read and organise, ATS scoring, integrity screening (timeline, skill history, document, duplicates, AI plausibility notes as separate sub-steps), automatic decisions, done.
- **FR-022b**: Each stage MUST show one of: pending, running, done, flagged (with a count), failed (with a short reason).
- **FR-022c**: The view MUST show an overall progress bar (resumes completed out of the total) and per-resume progress.
- **FR-022d**: The progress shown MUST reflect real processing state, and MUST survive leaving and returning to the page.
- **FR-022e**: A failed stage MUST NOT stop the other stages from running, and the view MUST show exactly which stage failed.
- **FR-022f**: At the end, the view MUST show the tally (new, duplicate, no job match, no resume, failed) and a list of processed candidates with score, screening outcome and any automatic decision, each linking to the profile.
- **FR-022g**: A candidate's profile MUST show the same pipeline progress for that application while processing is unfinished, including applications that came through the careers form.
- **FR-022h**: The pipeline view MUST NOT show findings detail beyond counts to anyone other than signed-in recruiters, and MUST NOT change any scoring, screening or decision behaviour.

#### AI interview: proctoring

- **FR-023**: Before an interview starts, the candidate MUST see a plain-language statement of what is monitored, what is stored, who can see it and how long it is kept, and MUST give explicit agreement. The wording and the time of agreement MUST be stored.
- **FR-024**: The system MUST NOT begin any monitoring before the candidate agrees.
- **FR-025**: Before the first question, the system MUST check the candidate's camera and microphone and tell them how to fix any problem.
- **FR-026**: During the interview the system MUST detect and record: leaving the interview window or switching tabs; pasting into an answer; no face in view; more than one face in view; the camera or microphone being turned off or lost; and the interview being open in more than one window. A missing face, or a second face, counts as an event only after 5 seconds (3 seconds in strict mode); shorter gaps are ignored.
- **FR-027**: Each recorded event MUST include its time, type and the question it occurred on.
- **FR-028**: The candidate MUST be shown a polite reminder when a rule is broken, so they can correct course, and MUST NOT be told how the overall rating is decided.
- **FR-029**: The recruiter's interview report MUST show a proctoring section with an overall integrity rating (clean, some concerns, serious concerns) and an event timeline. The rating MUST be calculated by fixed, documented rules, not by an AI. The weights and thresholds are listed in the interview-proctoring contract, shown on the report, and can be tuned by leadership.
- **FR-030**: Proctoring flags MUST NOT change the interview's score, verdict or readiness band, and MUST NOT reject, shortlist or otherwise change a candidate's status. They are signals for a person only.
- **FR-031**: Technical interruptions (lost connection, device never working) MUST be distinguished from rule-breaking in the report.
- **FR-032**: Stored proctoring material (events and, if leadership approves, snapshots or recordings) MUST be visible only to signed-in recruiters, MUST be kept only for the retention period leadership sets, and MUST be deleted at the end of it or when the application is deleted. Deletion MUST be recorded in the audit trail.
- **FR-033**: Viewing proctoring material MUST be recorded in the audit trail.
- **FR-034**: A recruiter MUST be able to approve an unmonitored interview for a specific candidate (for example for accessibility reasons), and the report MUST state clearly that monitoring was waived and by whom.
- **FR-035**: Proctoring MUST be controllable per job (on or off, and strictness level), so the recruiter can match it to the role.
- **FR-036**: Interview grading MUST remain independent of proctoring data and of resume content.

#### AI interview: verification questions

- **FR-037**: The interview MUST include verification questions that test specific, checkable claims from the candidate's resume.
- **FR-038**: The number of verification questions MUST be configurable per job, with a default set by leadership, and MUST be reduced automatically if the resume has too few specific claims.
- **FR-039**: Verification questions MUST be drawn only from the masked resume content already allowed for question writing, and MUST NOT contain personal identifiers.
- **FR-040**: The report MUST list verification questions separately from job-skill questions, showing for each the resume claim tested, a summary of the answer, and a result (consistent, partly consistent, not consistent, unclear).
- **FR-041**: Verification results MUST NOT change the job-skill score, verdict or readiness band and MUST NOT make or change any decision on their own.
- **FR-042**: The candidate MUST NOT see the claim being tested, the expected answer or the result.
- **FR-043**: If verification cannot be completed, the rest of the interview and report MUST still complete, with a clear note in the report.
- **FR-044**: The grading of verification answers MUST be carried out without access to the job posting, consistent with the existing separation in interview grading.

#### AI interview: existing behaviour that continues

- **FR-045**: All current interview behaviour listed under *Current Capabilities* MUST continue to work in Version 1 unless leadership marks it out in the *Interview Feature Menu*.

#### Governance

- **FR-046**: Every new action in this release (viewing proctoring material, marking a finding checked, waiving proctoring, deleting proctoring data) MUST be recorded in the audit trail.
- **FR-047**: Nothing in this release may let an automated process other than the two already permitted (integrity rejection and automatic shortlisting) change a candidate's decision.

### Interview Feature Menu

Leadership marks each item **In** or **Out** for Version 1. "Rec." is the recommendation.

| # | Area | Feature | Status today | Rec. |
|---|------|---------|--------------|------|
| M1 | Setup | Interview created from a job, with job-wide difficulty (easy, medium, hard) | Delivered | In |
| M2 | Setup | Invitation by email with a private link, shortlisted candidates only | Delivered | In |
| M3 | Setup | Candidate notice and recorded agreement | Delivered | In |
| M4 | Questions | AI-written questions from the job posting, each following the last | Delivered | In |
| M5 | Questions | Personalised scenarios from masked resume snippets | Delivered | In |
| M6 | Questions | Verification questions on resume claims | New | In |
| M7 | Questions | Recruiter can review or edit the question plan before sending | Not available | Later |
| M8 | Questions | Recruiter-written custom questions mixed with AI questions | Not available | Later |
| M9 | Candidate experience | Typed answers | Delivered | In |
| M10 | Candidate experience | Spoken questions and spoken answers (needs the speech service) | Delivered, optional | In, optional |
| M11 | Candidate experience | Device check (camera, microphone) before starting | New | In |
| M12 | Candidate experience | Resume after a dropped connection | Delivered, to be verified | In |
| M13 | Candidate experience | Expiry date on invitations and a reminder email | Not available | Later |
| M14 | Grading | Per-answer marking against 3 to 6 criteria, with fixed-rule scoring | Delivered | In |
| M15 | Grading | Resume-blind and posting-blind grading | Delivered | In |
| M16 | Reporting | Recruiter report: per-question results, tally, average, readiness band, narrative | Delivered | In |
| M17 | Reporting | Proctoring section with rating and event timeline | New | In |
| M18 | Reporting | Verification results section | New | In |
| M19 | Reporting | Side-by-side comparison of interview results across candidates for a job | Not available | Later |
| M20 | Reporting | Downloadable report (PDF) | Not available | Later |
| M21 | Integrity | Window, tab and paste monitoring | New | In |
| M22 | Integrity | Camera monitoring: no face or several faces | New | In |
| M23 | Integrity | Identity match between interview camera and an ID document | Not available | Out for V1 (see D4) |
| M24 | Integrity | Full video or audio recording of the interview | Not available | Out for V1 (see D1) |
| M25 | Integrity | Waive monitoring for a candidate (accessibility) | New | In |
| M26 | Governance | Audit record of invitations, views, waivers and deletions | Delivered, extended | In |
| M27 | Governance | Automatic deletion of proctoring material after the retention period | New | In |
| M28 | Fairness | Candidates never see scores, verdicts, claims tested or reference answers | Delivered | In |
| M29 | Fairness | Interview flags never change a candidate's decision automatically | New | In |

### Key Entities

- **Candidate profile**: The recruiter's single view of one application: header, Overview, Resume, check tabs, Interview.
- **Formatted resume**: A sectioned, standard-layout presentation of the resume's own content, tied to the original file and extracted text. Contains sections, entries (employer, title, dates, bullet points) and an "Other" section.
- **Integrity check result**: For one application and one check type: status, explanation, and zero or more findings.
- **Finding**: One specific issue with its evidence, a factual or AI-note label, and a checked mark with who and when.
- **Interview**: Existing entity, now also carrying proctoring settings, an overall integrity rating, a waiver (who, why) and verification results.
- **Proctoring event**: A time-stamped record of one monitored occurrence (type, question number, whether it was a technical interruption), optionally with a snapshot if leadership approves.
- **Proctoring consent**: The wording shown to the candidate and the time they agreed.
- **Verification question**: A question tied to one resume claim, with the claim, the answer summary and the result.
- **Audit record**: Existing append-only history, extended with the new actions.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A recruiter can find any one section of a candidate's resume (for example current employer or education) in under 10 seconds, compared with scanning an unformatted block today.
- **SC-002**: For at least 95% of readable resumes in a test set of 50 varied resumes, every sentence of the original appears in the formatted view with no content changed, and at least 90% have all sections correctly identified.
- **SC-002a**: A recruiter can see the ATS score and the result of every screening check on the first screen of a candidate's profile, with no extra clicks.
- **SC-002b**: While resumes are being fetched and processed, a recruiter can tell which stage each resume is in within 2 seconds of looking at the screen, and the displayed stage matches reality in at least 99% of spot checks.
- **SC-002c**: After a fetch, 100% of resumes end up either in the finished list with a score and screening outcome, or in the tally with a reason. None is left unaccounted for.
- **SC-003**: A recruiter can reach the evidence behind any automated rejection in at most 2 clicks from the candidate profile.
- **SC-004**: In a usability test, at least 9 of 10 recruiters can correctly say why a flagged candidate was flagged within 1 minute of opening the profile.
- **SC-005**: 100% of integrity check runs are visible as passed, flagged, not run or could not run. None is shown as passed unless it actually ran.
- **SC-006**: In a test where each monitored behaviour is deliberately performed during an interview, at least 95% of those behaviours appear in the recruiter's report on the correct question.
- **SC-007**: In test interviews with honest candidates, no more than 5% receive anything worse than a "clean" rating because of a false alarm.
- **SC-008**: 100% of candidates see and agree to the monitoring notice before any monitoring starts, and 100% of agreements are stored.
- **SC-009**: Across all interviews, proctoring flags and verification results change a candidate's score, verdict or status in 0% of cases.
- **SC-010**: At least 90% of interviews for candidates with a typical resume include the configured number of verification questions, and 100% of those questions refer to something actually on that resume.
- **SC-011**: At least 80% of recruiters in a pilot say the verification results helped them decide what to ask in a follow-up conversation.
- **SC-012**: Proctoring material is deleted within one day of reaching the retention limit in 100% of cases, provided the daily scheduled cleanup is set up.
- **SC-013**: No decrease in the share of candidates who complete an interview they start, beyond 5 percentage points, after proctoring is introduced.

## Decisions for Leadership

Each decision has a recommended default. Work proceeds on the default unless leadership says otherwise.

| # | Decision | Recommended default | Why it matters |
|---|----------|---------------------|----------------|
| D1 | What proctoring material is kept: events only, events plus occasional snapshots, or full video | Events plus occasional snapshots only when a flag is raised | More material helps in disputes, but raises privacy, storage and legal exposure |
| D2 | What happens if a candidate declines monitoring | Interview does not start. Candidate is told to contact the recruiter, who may waive it | Balances integrity against fairness and local law |
| D3 | Alternative for candidates who cannot be monitored (no camera, accessibility) | Recruiter may waive monitoring for that candidate, and the report says so | Avoids excluding candidates unfairly |
| D4 | Whether to verify identity (camera versus a government ID) in Version 1 | Not in Version 1 | Strongest anti-impersonation tool, but brings sensitive ID handling and legal review |
| D5 | How long proctoring material is kept | 30 days after the hiring decision, then deleted | Retention must match company policy and regional law |
| D6 | Number of verification questions per interview | 2 of a typical 8 to 10 | More questions test more claims but lengthen the interview |
| D7 | Proctoring strictness choices per job | Three levels: off, standard, strict | Lets low-risk roles skip monitoring |
| D8 | Legal review of the monitoring notice and the interview consent wording | Required before launch | The current notice wording is a draft pending data-protection review |
| D9 | Whether a "serious concerns" rating should prompt the recruiter to re-interview | Show a prompt, no automatic action | Keeps a person in charge |

## Assumptions

- Recruiters are the only users who see the candidate profile, the check tabs and proctoring material. Candidates see only the careers site and their own interview.
- The formatted resume is produced from the text already extracted from the resume. Version 1 does not promise to reproduce the original visual design of the file, since the original is always available to view.
- Resume formatting follows common industry convention (reverse-chronological sections with standard headings), which is what recruiters expect. No separate style guide is required.
- Version 1 targets desktop browsers for the interview, because camera, microphone and window monitoring are most reliable there. Interviews on phones are out of scope for Version 1.
- Proctoring is a set of flags to support a recruiter's judgment, not proof of misconduct. This matches the company's existing principle that automated processes may not make hiring decisions beyond the two already permitted, and that every automated step is visible and reversible.
- The existing rule that grading is blind to the resume and job posting continues. Verification questions are written using masked resume content only, as personalised questions are today.
- The AI services already in use for questions, marking and summaries continue to be used. If they are unavailable, the system degrades gracefully as it does today.
- The monitoring notice and consent wording must pass data-protection and legal review before launch (decision D8).
- Items marked "Later" or "Out" in the Interview Feature Menu are not part of Version 1 and are candidates for a following release.
- Existing candidates and interviews keep working. Candidates already screened show their results on the new tabs without needing to be re-screened, where the information was stored. Where it was not, the tab says the detail is unavailable for that older application.
