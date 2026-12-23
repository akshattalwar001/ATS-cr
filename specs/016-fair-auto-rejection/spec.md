# Feature Specification: Screening Stops Rejecting Normal Careers

**Feature Branch**: `016-fair-auto-rejection`

**Created**: 2026-12-23

**Status**: Implemented

**Input**: Approved feature brief (2026-12-23): "Integrity screening: stop auto-rejecting normal careers. Title regression, total-years mismatch and a shared phone should be notes that do not reject. Add a per-job switch for automatic rejection, off by default."

**Changes**: specs/001-resume-integrity-screening (which findings reject). **Follows**: specs/013-fair-screening-two-level-skills (overlapping roles).

## Words used here

- **Serious finding**: a finding that may reject an application automatically when the job allows it.
- **Note to check**: a finding shown to the recruiter that never rejects.
- **Waiting rejection**: an automatic rejection no person has confirmed or overturned yet.

## Clarifications

### Session 2026-12-23

- Q: Where does the setting live? → A: Per job.
- Q: Does automatic rejection start on or off? → A: Off, for new and existing jobs.
- Q: What happens to waiting rejections that rest on a serious finding, now that their job's setting is off? → A: They keep waiting until a person decides or the job is re-scored.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Ordinary careers are never rejected automatically (Priority: P1)

A candidate moved from a manager role back to an engineer role, states more years than their dated roles add up to, or shares a phone number with a family member who also applied. The system points this out to the recruiter as something to check and leaves the decision to a person.

**Why this priority**: qualified people are being rejected today for things that are normal. This is the harm the feature exists to stop.

**Independent Test**: process a resume for each of the four situations, for a job that allows automatic rejection, and confirm none is rejected and each shows a note.

**Acceptance Scenarios**:

1. **Given** a job that allows automatic rejection, **When** a resume whose only finding is a drop in job title is processed, **Then** it is not rejected and the finding is shown as a note to check.
2. **Given** the same job, **When** the only finding is a sharp rise in job title, a stated total of years above the dated roles, or a phone number shared with another candidate, **Then** it is not rejected and the finding is shown as a note to check.
3. **Given** two candidates who share a phone number, **When** the second one applies, **Then** neither application is rejected and both show the note.
4. **Given** a resume with one of these notes and a score above the shortlist threshold, **When** it is processed, **Then** it is not shortlisted automatically either; a person looks first.

---

### User Story 2 - The recruiter controls automatic rejection for each job (Priority: P1)

On the job form the recruiter sees a tick box, "Reject automatically", next to "Shortlist automatically". It is off unless someone turns it on, and the text says which findings can reject.

**Why this priority**: until the checks have been proven on real candidates, a person should make every rejection.

**Independent Test**: process the same resume with hidden text for one job with the setting off and one with it on.

**Acceptance Scenarios**:

1. **Given** a new or existing job where nobody changed the setting, **When** a resume with a serious finding is processed, **Then** it is not rejected, and the recruiter clearly sees the serious finding and that the decision is theirs.
2. **Given** a job with the setting on, **When** a resume with a serious finding is processed, **Then** it is rejected automatically, marked as automated, audited, and waits for a person to confirm, as today.
3. **Given** a near-copy found between applications to two different jobs, **When** only one of the jobs has the setting on, **Then** only that job's application can be rejected.
4. **Given** the job form, **When** a recruiter turns the setting on or off and saves, **Then** the change is recorded in the audit trail with who made it.
5. **Given** Fill the form is used, **When** the form comes back, **Then** the setting is unchanged; the AI never sets it.

---

### User Story 3 - Past unfair rejections are withdrawn (Priority: P2)

Applications already rejected only because of something that is now a note go back to undecided, so a recruiter can look at them.

**Why this priority**: the rule change is of no use to people already rejected unless their applications are corrected. On 2026-12-23 there were 21 waiting rejections, most resting only on these findings or on overlapping roles, which stopped counting in specs/013.

**Independent Test**: with stored waiting rejections of each kind, start the updated app and check which ones changed.

**Acceptance Scenarios**:

1. **Given** a waiting rejection whose findings are all notes to check (or overlapping roles), **When** the correction runs, **Then** the application returns to undecided with the suggestion its score gives, and the withdrawal is audited.
2. **Given** a waiting rejection with at least one serious finding, **When** the correction runs, **Then** it stays as it is.
3. **Given** a rejection a person confirmed, overturned or made, **When** the correction runs, **Then** nothing about it changes.
4. **Given** the correction has run once, **When** the app starts again, **Then** it does nothing more.

---

### Edge Cases

- A resume with both a serious finding and a note: the serious finding decides; the audit entry names only the serious ones as the reason.
- Several notes together never add up to a rejection.
- A near-empty resume still goes to a person, except for hidden text on a job that allows automatic rejection.
- The setting is turned on later: nothing is rejected at that moment; it applies when an application is next processed or re-scored.
- The setting is turned off while rejections are waiting: they stay in the waiting list until a person decides or the job is re-scored (see FR-009).
- An application whose automatic rejection was overturned is never rejected automatically again, whatever the setting.
- A note already marked as checked stays marked when the application is processed again.
- The correction is interrupted: it finishes at the next start without repeating audit entries.

## Requirements *(mandatory)*

### Functional Requirements

**What can reject**

- **FR-001**: A drop in job title, a sharp rise in job title, a stated total of years above the dated roles, and a phone number shared by different people MUST be notes to check and MUST NOT reject an application, alone or together.
- **FR-002**: Only these MUST count as serious findings: hidden text in the file, wording nearly identical to another person's application, the same email address used under a different name, and more years claimed with a tool than the tool has existed.
- **FR-003**: The rule that any finding, serious or not, prevents automatic shortlisting MUST stay.
- **FR-004**: AI notes MUST stay notes and MUST NOT reject.

**The setting**

- **FR-005**: Each job MUST have a setting that allows automatic rejection. It MUST be off for new jobs and for every existing job.
- **FR-006**: With the setting off, the system MUST NOT reject any application to that job. All findings MUST still be found, stored and shown.
- **FR-007**: The setting MUST be judged by the job each application belongs to, including when one finding concerns two applications.
- **FR-008**: Recruiters MUST be able to change the setting on the job form, where the text names the findings that can reject and says a person can overturn each one. Every change MUST be audited. Fill the form MUST NOT change it.
- **FR-009**: When an application with a waiting rejection is re-scored and its job no longer allows automatic rejection, or no serious finding remains, the rejection MUST be withdrawn and audited with the reason.

**What recruiters see**

- **FR-010**: Each finding on the candidate page MUST be labelled either as serious or as a note to check. Notes MUST say they never reject.
- **FR-011**: When an application has a serious finding and was not rejected, the candidate page MUST say that a person needs to decide.
- **FR-012**: All text that describes automatic rejection to recruiters MUST match these rules, including the reason shown for a rejection, which names only serious findings.

**Correcting the past**

- **FR-013**: Once, after the update, every waiting rejection with no serious finding stored MUST return to undecided with the suggestion its stored score gives. The correction MUST use stored information only, with no AI call and no new scoring.
- **FR-014**: The correction MUST audit each withdrawal, MUST NOT touch decisions a person made or confirmed, MUST NOT contact candidates, and MUST NOT shortlist anyone. Waiting rejections with a serious finding MUST be left waiting, whatever the job's setting.
- **FR-015**: Stored findings MUST show the right label (serious or note) after the update without processing the application again.

### Key Entities

- **Job**: gains the setting that allows automatic rejection (off by default).
- **Finding**: is either serious or a note to check; this follows from what was found, not from a recruiter's choice.
- **Application**: its decision and waiting-rejection state follow the rules above; nothing new is stored about the candidate.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 0 applications are rejected automatically when their only findings are notes to check.
- **SC-002**: 0 applications are rejected automatically for jobs where the setting is off, which is every job until a recruiter turns it on.
- **SC-003**: After the correction, 0 waiting rejections rest only on notes to check or overlapping roles, and 100% of the withdrawals have an audit entry.
- **SC-004**: 100% of resumes with a serious finding show it to the recruiter, whether or not they were rejected.
- **SC-005**: 0 decisions made or confirmed by a person change because of this feature.
- **SC-006**: The correction makes 0 AI calls.

## Assumptions

- A sharp rise in job title is treated like a drop, because founders and small companies make both common (approved with the brief).
- The setting is per job, not organisation-wide, and starts off (owner's answers, 2026-12-23).
- Turning the setting off for existing jobs is intended, even though they reject automatically today.
- The candidate-facing notices that say automated screening may decline an application stay as they are, because it remains possible. Notices are reviewed in a later spec.
- The constitution allows this without an amendment: screening may still only reject, from facts, and rejects less than before.

## Out of Scope

- New checks, or changes to how a finding is detected.
- The wording or sending of the rejection email.
- Scoring and thresholds.
- The fairness evidence and the default for automatic shortlisting (a separate spec).
- An organisation-wide switch.
