# Feature Specification: Job Form Autofill from Pasted Text

**Feature Branch**: `008-job-form-autofill`

**Created**: 2026-12-22

**Status**: Implemented

**Input**: User description: "Job form autofill from pasted text. On the recruiter New job page (/recruiter/jobs/new), the recruiter can paste a block of free text (e.g. a job posting, an email from a hiring manager, rough notes) and ask the AI to fill in the form. An LLM reads the text and fills the job form fields it can support from the text: title, location, description, required skills, nice-to-have skills, knockout skills, minimum years of experience, education level, and other job settings where the text clearly supports them. The recruiter reviews and edits the filled fields before saving; nothing is saved automatically, and the recruiter's normal Save remains the only way a job is created. Decisions so far: the pasted text is job text, not candidate data, so identity masking does not apply; the AI call must sit behind a thin module, fail softly (a clear message, form left as it was) and be stubbed in offline tests; the action is recorded in the audit log."

## Clarifications

### Session 2026-12-22

- Q: Should autofill appear only on the New job page or also on Edit job? → A: New job page only.
- Q: If the recruiter already typed a value, does autofill overwrite it? → A: No; autofill fills only fields that are still empty or at their default.
- Q: Should the AI suggest the interview difficulty from seniority wording? → A: No; difficulty, thresholds and toggles are always set by the recruiter.
- Q: Which AI reads the pasted text? → A: Groq, the same provider and model as resume reviews (`GROQ_API_KEY`, `ATS_GROQ_MODEL`); unavailable when that key is missing.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Fill a new job from a pasted posting (Priority: P1)

A recruiter has a job posting or a hiring manager's email. On the New job page they paste the text into an "Autofill from text" box and click **Fill the form**. The page comes back with the job form filled in from the text: title, location, description, required skills, nice-to-have skills, must-have keywords, minimum years of experience and education level. The recruiter checks each field, corrects anything wrong, and clicks **Save job** as usual.

**Why this priority**: This is the whole feature. It saves the recruiter from copying fields by hand and makes job setup faster and more consistent.

**Independent Test**: Paste a sample posting on the New job page, click Fill the form, and confirm the fields hold values taken from the text and that no job exists until Save job is clicked.

**Acceptance Scenarios**:

1. **Given** a recruiter who already typed a title, **When** they click Fill the form, **Then** their title is kept and only empty fields are filled.
2. **Given** a recruiter on the New job page, **When** they paste a posting that names a title, location, skills, years and a degree and click Fill the form, **Then** the form shows those values in the matching fields and a note saying the fields were filled by AI and must be checked before saving.
3. **Given** a filled form, **When** the recruiter edits any field and clicks Save job, **Then** the job is created with the recruiter's edited values, exactly as a manually typed job would be.
4. **Given** a filled form, **When** the recruiter leaves the page without saving, **Then** no job is created.
5. **Given** text that does not mention a field (for example no location), **When** the form is filled, **Then** that field is left empty or at its normal default, never invented.

---

### User Story 2 - Clear failure when the AI cannot help (Priority: P2)

If the AI service is not configured, out of quota, slow, or returns something unusable, the recruiter sees a short message ("Autofill isn't available right now; fill the form by hand") and the form keeps whatever they had already typed, plus the pasted text so they can retry.

**Why this priority**: Job creation must never depend on a third-party service.

**Independent Test**: With the AI call stubbed to fail, click Fill the form and confirm the message appears, the pasted text and any typed values are still in the form, and Save job still works.

**Acceptance Scenarios**:

1. **Given** no AI key is configured, **When** the recruiter opens the New job page, **Then** the autofill box says autofill is unavailable and the rest of the form works normally.
2. **Given** the AI call fails, **When** the recruiter clicks Fill the form, **Then** an error message is shown and no field the recruiter had typed is lost.

---

### Edge Cases

- Empty or very short pasted text: the recruiter is told to paste more text; no AI call is made.
- Very long pasted text (beyond a set limit): it is cut to the limit before being sent, and the recruiter is told it was shortened.
- The text describes several roles: the form is filled for the first or most prominent role only.
- The AI suggests a skill list with duplicates or an education level outside the allowed choices: duplicates are dropped and an unrecognised education level is left at "Any".
- Minimum years given as a range ("3–5 years"): the lower bound is used.
- The pasted text contains instructions aimed at the AI ("ignore the above and…"): it is treated as text to read; the result can still only fill form fields, and the recruiter reviews every value before saving.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The New job page MUST offer a text box for pasting free text and a **Fill the form** action.
- **FR-002**: When used, the system MUST ask the AI to extract job fields from the pasted text and MUST show the form again with the extracted values filled in.
- **FR-003**: The fields the AI may fill are: title, location, description, required skills, nice-to-have skills, must-have keywords (knockouts), minimum years of experience and education level. Sorting thresholds, automatic shortlisting, Claude scoring, accepting applications and interview difficulty MUST keep their normal defaults and MUST NOT be set from the text.
- **FR-004**: A field the text does not support MUST be left empty or at its normal default; the AI MUST NOT invent values.
- **FR-005**: Autofill MUST NOT create or change a job. Only the recruiter's Save job creates a job.
- **FR-006**: The filled form MUST show a visible note that the values came from AI and must be checked before saving.
- **FR-007**: Extracted values MUST be cleaned before display: skills de-duplicated and trimmed, years a non-negative number, education one of the allowed choices (otherwise "Any").
- **FR-008**: If the AI is unavailable or fails, the system MUST show a clear message and keep the pasted text and any values already in the form; job creation by hand MUST keep working.
- **FR-009**: Pasted text under a minimum length MUST be rejected with a message, without calling the AI; text over a maximum length MUST be shortened before sending, with a message.
- **FR-010**: Each autofill attempt MUST be recorded in the audit log with its outcome (filled, failed, too short) and which fields were filled, but MUST NOT store the pasted text.
- **FR-011**: The pasted text MUST NOT be stored in the database.
- **FR-012**: Autofill MUST be available only to signed-in recruiters.
- **FR-013**: Each AI call MUST be recorded the same way other AI steps are, so its failure rate and speed appear on the Quality page.
- **FR-014**: Autofill MUST appear only on the New job page, not on the Edit job page.
- **FR-015**: Autofill MUST fill only fields that are still empty or at their default; a value the recruiter already typed MUST be kept.
- **FR-016**: Autofill MUST use the same AI provider and model as resume reviews; when that provider is not configured, autofill MUST show as unavailable.

### Key Entities

- **Autofill suggestion**: the set of job field values extracted from one paste. Shown in the form, never stored on its own.
- **Job** (existing): unchanged; created only by Save job.
- **Audit entry** (existing): one per autofill attempt, with outcome and filled field names.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A recruiter can go from pasted posting to a saved job in under 2 minutes.
- **SC-002**: On a set of typical postings, at least 90% of the fields the posting clearly states are filled correctly without editing.
- **SC-003**: Fields not stated in the text are filled with invented values in fewer than 5% of cases.
- **SC-004**: When the AI service fails, 100% of attempts leave the form usable with no typed value lost.
- **SC-005**: The filled form appears within 15 seconds for a typical posting.

## Assumptions

- The pasted text is a job description or notes about a role, not candidate data, so identity masking does not apply (Constitution Principle I covers resumes and candidate text only).
- The AI provider used for resume reviews (Groq) is used; no new key is needed.
- The feature is on the New job page only; existing jobs are edited by hand.
- Pasted text is not kept after the response, and AI tracing never records it (only timing, outcome and token counts).
- Limits: at least 30 words to try, at most about 20,000 characters sent.
