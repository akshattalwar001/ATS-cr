# Feature Specification: Automatic Shortlisting and Shortlisted Tab

**Feature Branch**: `002-auto-shortlist-and-tab`

**Created**: 2026-12-15

**Status**: Draft

**Input**: User description: "add shortlisted tab here, now the final say also goes to ats system so it can shortlist candidates too"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See every shortlisted candidate in one place (Priority: P1)

A recruiter opens the Jobs workspace and wants to know who is shortlisted across all roles without
opening each job. The workspace gets a Shortlisted tab next to the Jobs view that lists every
shortlisted candidate, with the role, score, and whether the shortlist came from the system or from
a person.

**Why this priority**: Today nobody can find shortlisted candidates quickly, and the dashboard shows
only "to review" and "reject queue" counts. This is the part the recruiter asked to see first and it
is useful even if automatic shortlisting is never switched on.

**Independent Test**: With several candidates shortlisted by hand in different jobs, open the
Shortlisted tab; every one is listed with role and score, and no one else appears.

**Acceptance Scenarios**:

1. **Given** candidates shortlisted in two different jobs, **When** the recruiter opens the
   Shortlisted tab, **Then** all of them are listed, newest first, each linking to the candidate
   page.
2. **Given** a candidate whose shortlist is later changed to on hold, rejected or undecided,
   **When** the tab is reopened, **Then** the candidate no longer appears.
3. **Given** no shortlisted candidates, **When** the tab is opened, **Then** a clear empty message is
   shown instead of a blank page.
4. **Given** the dashboard, **When** it loads, **Then** it shows a count of shortlisted candidates
   that links to the tab.

---

### User Story 2 - The system shortlists strong candidates automatically (Priority: P1)

When a resume is scored at or above the job's shortlist threshold and nothing in the application
calls for a person's attention, the system shortlists the candidate itself. The recruiter no longer
has to click Shortlist on every strong candidate, and can still overturn any automatic shortlist.

**Why this priority**: This is the second half of the request, "the final say also goes to the ATS
system", and it removes the main manual step for clear-cut candidates.

**Independent Test**: Apply with a resume that scores above the threshold, has no findings and meets
all job requirements; the candidate appears as shortlisted, marked as shortlisted by the system,
without any recruiter action.

**Acceptance Scenarios**:

1. **Given** a scored application at or above the job's shortlist threshold with no missed knockout,
   no integrity findings and enough resume text, **When** scoring finishes, **Then** the status
   becomes shortlisted, marked as decided by the system, and the action is written to the audit log
   with the score and threshold.
2. **Given** an application that meets the score but has any integrity finding (factual or AI
   note), a missed knockout, or near-empty text, **When** scoring finishes, **Then** it is not
   shortlisted automatically and stays for a person.
3. **Given** a candidate a recruiter already decided (shortlisted, on hold or rejected), **When** the
   application is re-scored, **Then** the recruiter's decision is never changed.
4. **Given** an automatic shortlist, **When** a recruiter changes the status to on hold, rejected or
   undecided, **Then** the change is recorded as an overturn, the system never shortlists that
   application again, and the candidate leaves the Shortlisted tab.
5. **Given** a job whose shortlist threshold is raised after candidates were shortlisted
   automatically, **When** the job's applications are re-scored, **Then** existing automatic
   shortlists that no longer qualify and have not been confirmed by a person return to undecided.
6. **Given** a recruiter turns automatic shortlisting off for a job, **When** new applications
   arrive, **Then** none of them is shortlisted automatically and the existing behaviour (the system
   only suggests) applies.

---

### User Story 3 - Recruiter confirms or overturns automatic shortlists (Priority: P2)

Automatic shortlists are marked clearly and can be confirmed or overturned in one click, so that the
system's decision can always be reviewed by a person. Confirming records that a person agreed and
stops the system from withdrawing it on a re-score.

**Why this priority**: Keeps a person able to review and override, in line with the rule that the
system's decisions are overturnable, but the feature works without confirmation.

**Independent Test**: Open an automatically shortlisted candidate; the page says it was shortlisted
by the system, shows the score and threshold, and offers Confirm and Overturn.

**Acceptance Scenarios**:

1. **Given** an automatic shortlist, **When** the candidate page opens, **Then** a banner says the
   system shortlisted the candidate, shows score against threshold, and offers Confirm and
   Overturn.
2. **Given** the recruiter clicks Confirm, **When** the page reloads, **Then** the shortlist is
   marked as confirmed by that person and is not withdrawn by later re-scoring.
3. **Given** the Shortlisted tab, **When** it is viewed, **Then** each row shows System or Person as
   the source and a filter shows only automatic shortlists not yet confirmed.

---

### Edge Cases

- A candidate qualifies for automatic shortlist and also triggers an automatic rejection from
  integrity screening: rejection wins and no shortlist is made.
- A candidate is the duplicate of an earlier candidate: the later finding rejects both, so neither
  stays shortlisted; an automatic shortlist on the earlier application is withdrawn when it is
  rejected, unless a person had confirmed it.
- Scoring uses the optional AI score and the AI service is down: the rule score alone decides.
- An application with no job threshold set uses the standard default threshold of 70.
- Interview invitations remain a recruiter action; an automatic shortlist does not send any email
  or invitation to the candidate.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The recruiter workspace MUST have a Shortlisted tab listing every application whose
  status is shortlisted across all jobs, with candidate, role, score, source (system or person) and
  date, each linking to the candidate page.
- **FR-002**: The Shortlisted tab MUST support filtering by job and by "system, not yet confirmed".
- **FR-003**: The dashboard MUST show the number of shortlisted candidates and link to the tab.
- **FR-004**: After scoring and integrity screening, the system MUST shortlist an application
  automatically when all of these hold: the score is at or above the job's shortlist threshold, no
  knockout was missed, the resume has enough text to score, no integrity finding of any kind exists,
  no person has decided it, and it is not locked by an earlier overturn.
- **FR-005**: An automatic shortlist MUST be marked as decided by the system, recorded in the audit
  log with the score and threshold, and MUST NOT notify or email the candidate.
- **FR-006**: A recruiter MUST be able to overturn an automatic shortlist by setting any other
  status; the overturn MUST be audited and MUST stop the system from shortlisting that application
  again.
- **FR-007**: A recruiter MUST be able to confirm an automatic shortlist; confirmation MUST be
  audited and MUST prevent the system from withdrawing it.
- **FR-008**: On re-scoring, an automatic shortlist that has not been confirmed and no longer
  qualifies (for example a raised threshold or a new finding) MUST return to undecided and be
  audited. A person's decision or a confirmed shortlist MUST never be changed by the system.
- **FR-009**: A job MUST have a setting to turn automatic shortlisting on or off; the default for
  new jobs is on, and existing jobs are on after this ships.
- **FR-010**: The candidate page MUST show a banner for an automatic shortlist with score,
  threshold, who decided, and the Confirm and Overturn actions.
- **FR-011**: Automatic shortlisting MUST NOT send interview invitations; those stay a recruiter
  action.
- **FR-012**: The system MUST NOT shortlist automatically from an AI plausibility note, an AI score
  alone, or any attribute other than the job-defined score and findings rules.
- **FR-013**: Candidates MUST NOT see shortlist status, the score or the system-decided marker.
- **FR-014**: Where automatic integrity rejection and automatic shortlisting both apply, the
  rejection MUST win.

### Key Entities

- **Application**: gains a record of who shortlisted it (system or person), when, and whether a
  person confirmed it. Its existing status and automated-decision markers are reused.
- **Job**: gains an on/off setting for automatic shortlisting.
- **Audit entry**: new actions for automatic shortlist, confirmation, overturn and withdrawal.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A recruiter can reach the list of all shortlisted candidates in one click from the
  workspace and see every one of them on a single page.
- **SC-002**: 100% of applications that meet FR-004 are shortlisted without any recruiter action
  within 1 minute of scoring finishing.
- **SC-003**: 0 applications with an integrity finding, a missed knockout or near-empty text are
  shortlisted automatically.
- **SC-004**: 100% of automatic shortlists are marked as system-decided, audited with score and
  threshold, and overturnable in one click.
- **SC-005**: 0 recruiter decisions or confirmed shortlists are changed by re-scoring.
- **SC-006**: 0 emails or invitations are sent to a candidate because of an automatic shortlist.

## Assumptions

- "Here" in the request means the Jobs workspace page; the Shortlisted tab sits beside the Jobs
  view in the recruiter navigation and on the dashboard.
- "Final say goes to the ATS" extends the 2026-12-15 amendment (automated decisions only from
  integrity screening, always overturnable) to automatic shortlisting. The constitution (Principle
  II) and CLAUDE.md invariants therefore need a second amendment before this is built, and the
  careers-site wording must be reviewed again. Automatic shortlisting is favourable to the
  candidate, so it is lower risk than automatic rejection, but it is still an automated decision.
- Only shortlisting is automated. A low score still goes to the reject queue for a person; only
  integrity screening rejects automatically.
- The existing job shortlist threshold (default 70) is the qualifying score; no new scoring rules.
- Interviews, invitations and all candidate emails are out of scope.
- Re-ordering, bulk actions and exporting the shortlist are out of scope.
