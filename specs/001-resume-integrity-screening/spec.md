# Feature Specification: Resume Integrity Screening

**Feature Branch**: `001-resume-integrity-screening`

**Created**: 2026-12-15

**Status**: Draft

**Input**: User description: "Build a resume screening feature that runs after the ATS scoring step,
using the concepts in the brief 'AI-Driven Resume Fraud Detection & Coherence Verification':
internal coherence and semantic reasoning (skill-to-role temporal alignment, outcome-to-action
plausibility, timeline and progression continuity, cross-application template clustering),
multi-signal checks (document forensics, identity signals), and a neutral human verification
checklist rather than automated rejection."

> **Changed by specs/013**: overlapping roles are no longer a finding, and title drops or jumps are only compared between roles that follow one another.

## Clarifications

### Session 2026-12-15

- Q: Should any screening finding change the system's suggestion or the decision for a candidate?
  → A: Yes. Factual findings move a "shortlist" suggestion to "review", and findings can also
  reject the candidate automatically as a final decision; a recruiter can overturn it.
  (The shortlist-to-review rule is superseded by the next answer: any factual finding rejects.)
- Q: Which findings should reject a candidate automatically? → A: Any one factual finding (hidden
  text, duplicate resume, timeline, skill history, or shared contact); AI plausibility notes never.
- Q: How should a candidate find out they were rejected by automated screening? → A: By email,
  sent only after a recruiter confirms the rejection; the rejection takes effect immediately.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Timeline and skill-history checks (Priority: P1)

After a resume is scored, the system checks whether the candidate's history adds up: dated roles
that overlap as full-time jobs, unexplained drops in title, implausible jumps in seniority, and
claims of more years with a tool than the tool has existed (for example, six years with a library
released two years ago) or than the dated roles allow. Each finding appears on the candidate page
as a neutral item to check, with the dates or facts involved.

**Why this priority**: These checks rest on verifiable facts and date arithmetic, which the brief
identifies as the most reliable signals, and they need no outside services.

**Independent Test**: Apply with a seeded resume that has two overlapping full-time roles and claims
eight years of a tool first released four years ago. The candidate page lists both findings with
the dates involved; a clean seeded resume shows no findings.

**Acceptance Scenarios**:

1. **Given** a scored resume with two full-time roles whose dates overlap by more than one month,
   **When** screening runs, **Then** the candidate page shows an overlap finding naming both roles
   and their dates.
2. **Given** a resume claiming more years with a tool than the time since the tool's first release,
   **When** screening runs, **Then** a skill-history finding shows the claimed years and the
   release year.
3. **Given** a resume whose stated total experience exceeds the span of its dated roles by more than
   two years, **When** screening runs, **Then** a finding shows both figures.
4. **Given** a resume with missing or year-only dates, **When** screening runs, **Then** no finding is
   raised for missing dates, and checks run only on what can be calculated.
5. **Given** any factual finding from this or another check, **When** screening completes, **Then**
   the application is rejected automatically, marked as automated, with the finding as the reason.

---

### User Story 2 - Hidden-text and document checks (Priority: P2)

The system inspects the uploaded resume file for keyword stuffing that a human reader would not see:
white or near-invisible text, text in very small fonts, and text placed off the page. It also
records basic file details (authoring tool, creation date) for the recruiter. Hidden text found is
listed as a finding and is not counted toward the skills score.

**Why this priority**: Hidden keyword stuffing directly games keyword-based scoring, which is what
the ATS score relies on, so it affects score fairness.

**Independent Test**: Upload a PDF containing white-on-white skill keywords; the candidate page shows
a hidden-text finding quoting the hidden words, and the score is the same as for the same resume
without the hidden text.

**Acceptance Scenarios**:

1. **Given** a PDF or Word resume with text a reader cannot see (white or near-white colour, tiny
   font, off-page), **When** screening runs, **Then** a hidden-text finding lists that text.
2. **Given** hidden text that contains skills, **When** the resume is scored, **Then** those hidden
   skills do not raise the score.
3. **Given** a plain-text resume, **When** screening runs, **Then** document checks are skipped and
   the page says they do not apply.

---

### User Story 3 - Duplicate and shared-detail checks across applicants (Priority: P2)

The system compares each new resume with other applications in the system to spot resumes whose work
history is near-identical to another candidate's (template reuse or resume farms), and contact
details (phone or email) shared by different candidates. Matches appear as findings that link to the
other application, for a recruiter to review.

**Why this priority**: Coordinated or proxy applications cannot be seen from one resume alone, and
the brief names cross-application clustering as a core signal.

**Independent Test**: Submit two applications from different candidates whose experience sections
are lightly paraphrased copies; both candidate pages show a similarity finding linking to each
other. Two unrelated resumes for the same role show none.

**Acceptance Scenarios**:

1. **Given** two applications from different candidates whose work-history text is highly similar,
   **When** the second is screened, **Then** both show a similarity finding linking to the other.
2. **Given** two different candidates with the same phone number, **When** the second is screened,
   **Then** both show a shared-contact finding.
3. **Given** the same candidate applying to two jobs, **When** screened, **Then** no duplicate
   finding is raised between their own applications.

---

### User Story 4 - Plausibility review of claimed results (Priority: P3)

An AI reviewer reads the masked resume and notes claims whose scale looks out of line with the role
described: for example, an entry-level individual contributor claiming sole credit for
company-wide revenue growth. Each note quotes the claim and explains in one sentence why it may need
checking.

**Why this priority**: Useful context, but it is a judgement rather than a fact, so it ranks below
the factual checks.

**Independent Test**: Screen a seeded junior resume claiming sole ownership of a large
organisation-wide result; the page shows a plausibility note quoting it. With the AI service
unavailable, screening still completes with the other checks.

**Acceptance Scenarios**:

1. **Given** a masked resume with an out-of-scale claim, **When** screening runs, **Then** a
   plausibility note quotes the claim and gives a one-sentence reason.
2. **Given** the AI reviewer fails or times out, **When** screening runs, **Then** the other
   findings still appear and the page says the plausibility review is unavailable.

---

### User Story 5 - Recruiter verification checklist (Priority: P1)

On the candidate page, the recruiter sees an "Items to verify" panel that gathers every finding,
grouped by type, worded neutrally, each with its evidence, and can mark each item as checked with
a short note. When screening has rejected a candidate automatically, the panel says so, shows
the findings behind it, and offers the recruiter a way to overturn it.

**Why this priority**: This is how every check reaches a person; without it the checks have no
effect. It ships with Story 1.

**Independent Test**: Open a candidate with findings; each appears with its evidence; mark one as
checked with a note; reload and the state persists and appears in the audit log.

**Acceptance Scenarios**:

1. **Given** a candidate with findings, **When** the recruiter opens the candidate page, **Then** an
   "Items to verify" panel lists each finding with its type and evidence.
2. **Given** a finding, **When** the recruiter marks it as checked with a note, **Then** the state and
   note are saved and recorded in the audit log.
3. **Given** a candidate with no findings, **When** the page is opened, **Then** the panel says
   nothing needs verifying.
4. **Given** a candidate rejected automatically by screening, **When** the recruiter opens the
   page, **Then** it shows the rejection as automated, lists the findings behind it, and lets the
   recruiter confirm or overturn it; both are recorded in the audit log, and confirming sends the
   candidate notice.
5. **Given** a candidate with only AI plausibility notes, **When** screening completes, **Then** the
   suggestion and decision are unchanged.

### Edge Cases

- Resume text too short to analyse: screening records that checks could not run, and the existing
  near-empty rule (route to review) is unchanged, with one exception: a hidden-text finding still
  rejects, because a file that is almost entirely hidden keywords is the evasion itself, not an
  extraction failure (decided in convergence, T042).
- Tool not in the reference list of release years: no skill-history check for that tool.
- Part-time, contract or freelance roles overlapping a full-time role: not flagged as an overlap
  when the resume marks them as such. Because one factual finding rejects, each check MUST avoid
  flagging cases with common honest explanations (see SC-008).
- Shared contact between two candidates: both are rejected; a recruiter overturning one does not
  overturn the other.
- Rescoring an application: screening re-runs and replaces automated findings, keeping recruiter
  notes on findings that still apply.
- Deleting an application: its findings are deleted with it.
- A recruiter overturns an automated rejection, then the application is rescored: screening may
  refresh findings but MUST NOT reject it again.
- A recruiter already made a decision before screening finishes: screening does not overwrite a
  recruiter's decision.
- Email-intake and careers-form applications: both go through the same screening.
- The candidate never sees findings, the panel, or that screening happened beyond the existing
  application notice.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Screening MUST run automatically after scoring for every application, from both the
  careers form and the hiring mailbox.
- **FR-002**: The system MUST detect overlapping full-time roles, title regressions, and seniority
  jumps from dated roles using fixed date calculations.
- **FR-003**: The system MUST compare claimed years with a tool against a maintained reference list
  of first-release years, and against the span of the candidate's dated roles.
- **FR-004**: The system MUST detect text in PDF and Word resumes that a reader cannot see (white or
  near-white colour, very small font, off-page) and list it as a finding.
- **FR-005**: Skills found only in hidden text MUST NOT count toward the rule score.
- **FR-006**: The system MUST record the resume file's authoring tool and creation date where
  available, shown as information, not as a finding on its own.
- **FR-007**: The system MUST flag work-history text highly similar to another candidate's
  application, linking both applications, and MUST NOT flag a candidate's own other applications.
- **FR-008**: The system MUST flag a phone number or email address shared by different candidates.
- **FR-009**: An AI plausibility review MAY run on the identity-masked resume only, returning notes
  that quote a claim and give a reason; on any failure it MUST return no notes without blocking
  screening.
- **FR-010**: All findings MUST be worded neutrally as items to verify, each with its evidence.
- **FR-011**: Findings MUST NOT produce a fraud score or an
  "AI-written" judgement.
- **FR-011a**: Screening MUST set the decision to rejected automatically when at least one factual
  finding is raised (timeline, skill history, hidden text, duplicate, or shared contact). AI
  plausibility notes MUST NOT trigger it, alone or combined.
- **FR-011b**: An automated rejection MUST be marked as automated, recorded in the audit log with the
  findings behind it, and overturnable by a recruiter; an overturn MUST be audited and MUST stop
  screening from re-rejecting that application on rescoring.
- **FR-011c**: An automated rejection MUST take effect immediately but MUST NOT notify the
  candidate until a recruiter confirms it. On confirmation, the candidate MUST be emailed that the
  decision was made with automated screening and reviewed by a person, and how to ask for a further
  review. The email MUST NOT include findings, scores or resume text. Confirmation and the email
  MUST be audited; when real sending is switched off, the email is written to the outbox instead.
- **FR-011d**: Recruiters MUST be able to see a list of automated rejections awaiting confirmation.
- **FR-012**: The system MUST NOT use stylometric or AI-writing detection.
- **FR-013**: Recruiters MUST be able to mark each finding as checked with a note; screening runs,
  views of findings and recruiter marks MUST be recorded in the audit log.
- **FR-014**: Findings MUST be stored with the application, re-generated on rescoring, and deleted
  with the application.
- **FR-015**: Candidates MUST NOT see findings or screening results.
- **FR-016**: Screening MUST NOT send candidate identity or resume content to any outside service
  other than the existing AI provider, which receives masked text only.

### Key Entities

- **Screening finding**: one item to verify for an application: type (timeline, skill history,
  hidden text, duplicate, shared contact, plausibility), neutral description, evidence, optional
  link to another application, recruiter status (open or checked), note, and who checked it when.
- **Decision record**: on an application, whether the decision was made by a recruiter or by
  automated screening, which findings caused it, whether a recruiter confirmed or overturned it and
  when, and when the candidate notice was sent.
- **Tool release reference**: a tool or framework name with its first public release year, used for
  skill-history checks.
- **Document details**: authoring tool and creation date of an uploaded resume file.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On a seeded test set, 100% of planted timeline overlaps, skill-year overstatements and
  hidden-text blocks are reported, and clean resumes produce 0 findings of those types.
- **SC-002**: On a seeded set of paraphrased duplicate resumes, at least 90% of duplicate pairs are
  linked, with no more than 5% of unrelated pairs flagged.
- **SC-003**: Hidden keywords change the rule score by 0 points in 100% of test cases.
- **SC-004**: 100% of automated rejections are marked as automated, audited, and overturnable; 0
  applications are rejected on AI plausibility notes alone.
- **SC-005**: Findings are visible on the candidate page within 1 minute of the application arriving.
- **SC-006**: A recruiter can review and mark all findings for a candidate in under 2 minutes.
- **SC-007**: With the AI provider unavailable, 100% of non-AI checks still complete.
- **SC-008**: On a seeded set of genuine resumes (including contract overlaps, career breaks and
  year-only dates), no more than 2% are rejected automatically.
- **SC-009**: 0 candidate notices are sent for automated rejections a recruiter has not confirmed.

## Assumptions

- Automated rejection reverses the project's earlier "people make every decision" rule; the
  constitution (v2.0.0, Principle II) and CLAUDE.md were amended on 2026-12-15 to allow it for
  integrity screening only, overturnable by a recruiter. The careers site currently tells candidates
  that people make every decision; that wording must change when this ships.
- Automated hiring decisions are regulated in many places (for example, a right to human review and
  notice); legal review of the rejection rule and candidate notice is expected before release.
- Runs as a new step after scoring in the existing pipeline; the interview feature is unaffected.
- Uploaded resume files are retained (as today), so document checks can read them.
- Duplicate detection compares against all applications in this system's database, not outside
  data.
- The tool release-year reference list is maintained by the team in the codebase.
- Out of scope for this version, as they would send identity data to outside services or collect
  new data: public profile and code-host lookups (OSINT), credential-verification services, IP,
  device and phone-carrier telemetry, and disposable-email lookups against outside lists.
- Out of scope: candidate-facing pre-screening questions and stylometry; the brief warns that
  AI-text detection gives false positives for non-native speakers and neurodivergent applicants.
