# Feature Specification: Recruiter Screens That Are Easier to Work With

**Feature Branch**: `014-recruiter-screens`

**Created**: 2026-12-23

**Status**: Implemented

**Input**: Approved feature brief. A recruiter or HR person can see that the app is working, narrow a long candidate list quickly, and understand a candidate's history without engineering vocabulary: progress while "Fill the form" runs, a filter and sort panel on a job's candidate list, and a redesigned candidate page whose Timeline and Skill history always show the underlying data.

## Clarifications

### Session 2026-12-23

- Q: What should each row of a job's candidate list show? → A: As today, plus relevant years and required skills matched (for example 8 of 11); picked skills are named on the row, inferred ones marked.
- Q: After trying the filter panel, what should change? → A: Skills go in one dropdown with tick boxes; the minimum and maximum experience boxes are removed and the list can instead be ordered by most or least experience.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See a candidate's history at a glance (Priority: P1)

A recruiter or HR person opens a candidate and sees the key facts first, in plain words. The Timeline tab lists what the candidate did and when. The Skill history tab shows, for each skill the job asks for, how long and how recently the candidate used it. Both show this whether or not a check found a problem.

**Why this priority**: This is where decisions are made. Today a clean candidate shows only "This check ran and found nothing", so the recruiter has to read the raw resume.

**Independent Test**: Open a candidate with no findings and one with findings; both show roles and skill history, and the second shows its findings in place.

**Acceptance Scenarios**:

1. **Given** a candidate with dated roles and no findings, **When** the recruiter opens Timeline, **Then** the roles are listed newest first with their dates and length, gaps between them are shown, and the tab says the check found nothing.
2. **Given** two roles that overlap, **When** the recruiter opens Timeline, **Then** the overlap is noted neutrally on those roles, with no warning styling and no open item.
3. **Given** a timeline finding, **When** the recruiter opens Timeline, **Then** the roles it names are highlighted, its explanation is next to them, and "Mark checked" works as before.
4. **Given** any candidate, **When** the recruiter opens Skill history, **Then** every required and nice-to-have skill of the job is listed with time used, when last used and the roles that show it, or "Not shown in the resume".
5. **Given** any candidate, **When** the recruiter opens the candidate page, **Then** the header and Overview show the score and suggestion, the decision, matched and missing required skills, relevant years and anything needing attention before any detailed breakdown.
6. **Given** an automatic shortlist or rejection, **When** the recruiter opens the page, **Then** its notice and the Confirm and Overturn actions are still there and behave as before.

---

### User Story 2 - Narrow a long candidate list (Priority: P2)

On a job's candidate list, the recruiter sorts by score or experience, sets a score range and picks skills from a dropdown, together with the status tabs.

**Why this priority**: With tens of applicants per job, finding the right few means scrolling and opening each one.

**Independent Test**: Apply each filter alone and combined with a status tab, then reopen the page address.

**Acceptance Scenarios**:

1. **Given** a job's candidate list, **When** the recruiter chooses "lowest first", **Then** the list is ordered by score ascending.
2. **Given** a score range, **When** applied, **Then** only candidates whose score is inside it, ends included, are listed.
3. **Given** two picked skills, **When** "any" is chosen, **Then** candidates matched on either are listed; **When** "all" is chosen, only those matched on both.
4. **Given** "Most first" or "Least first" experience is chosen, **When** applied, **Then** candidates with equal scores are listed in that order of relevant years, with those of unknown experience last.
5. **Given** active filters, **When** the recruiter switches status tab, **Then** the filters stay and the tab counts reflect them.
6. **Given** active filters, **When** the page address is opened again, **Then** the same view appears; **When** "Clear filters" is chosen, the full list returns on the same tab.
7. **Given** candidates with no data for an active filter, **When** it is applied, **Then** they are hidden and the page says how many.
8. **Given** any candidate list, **When** it is shown, **Then** each row shows relevant years and required skills matched, and names the picked skills it matched, inferred ones marked.

---

### User Story 3 - Know that Fill the form is working (Priority: P3)

After clicking "Fill the form", the recruiter sees at once that the app is working and cannot start it twice.

**Why this priority**: Small and independent; prevents confusion and duplicate AI calls.

**Independent Test**: Click the button and watch the page before it reloads.

**Acceptance Scenarios**:

1. **Given** a pasted posting, **When** the recruiter clicks "Fill the form", **Then** a spinner and a short status appear immediately and the button is disabled until the page reloads.
2. **Given** the request is running, **When** the recruiter clicks again, **Then** nothing more is sent.
3. **Given** the recruiter returns with the browser's Back button, **When** the page is shown again, **Then** the button is usable and no spinner is left over.

### Edge Cases

- No dated roles: Timeline says so and shows the years stated in the resume, if any.
- A role with a year but no month, or ending "Present": length is shown as approximate, or up to today.
- A role whose dates could not be confirmed in the resume: listed and marked as such.
- A finding that cannot be tied to a listed role or skill: still shown on its tab.
- Candidate scored before skill matching by meaning, or matched by keywords only: the tabs show what is available and say how it was obtained.
- Candidate still being processed: no filter data; the tabs say processing has not finished.
- An old address that still has a minimum or maximum number of years loads with those values ignored.
- Minimum above maximum, non-numeric or out-of-range filter values, or a skill the job no longer lists: the bad value is ignored and the page still loads.
- A job with no listed skills: the skill filter is not offered.

## Requirements *(mandatory)*

### Functional Requirements

**Candidate page**

- **FR-001**: The header and Overview MUST show, before any detailed breakdown: score and suggestion, decision and who made it, required skills matched and missing, relevant years, and anything needing attention.
- **FR-002**: Page wording MUST be plain: no internal terms (such as stored field names, "quote verified" or "pipeline") and a short explanation wherever a term like "inferred" or "knockout" is needed.
- **FR-003**: Every point of the score, every match's supporting quote, every finding and every action available today MUST remain reachable on the page; detail MAY be collapsed.
- **FR-004**: The Timeline tab MUST always list the candidate's dated roles newest first, each with title as written (including the employer where that line names it), start, end, length and the job skills it shows.
- **FR-005**: The Timeline MUST show gaps between roles longer than 3 months, and the candidate's education level.
- **FR-006**: Overlapping roles MUST be noted as neutral information only. They MUST NOT create a finding, count, warning or change.
- **FR-007**: Timeline findings MUST be highlighted on the roles they name, with their explanation and "Mark checked".
- **FR-008**: The Skill history tab MUST always list each required and nice-to-have skill of the job with time used, when last used, how it was matched and the roles that show it, or say it is not shown.
- **FR-009**: Skill history findings MUST be highlighted on the skill they concern, or shown above the list when they concern no listed skill.
- **FR-010**: The tabs MUST state the check's status (passed, flagged, not run, failed) as today, so missing data is never read as a pass.

**Candidate list**

- **FR-011**: Recruiters MUST have two sort choices: by score (highest first by default), which orders the list, and by experience (most first by default), which orders candidates with equal scores; and set a minimum and/or maximum score.
- **FR-012**: Recruiters MUST be able to open one skills dropdown, which shows how many are picked, and pick one or more of the job's required and nice-to-have skills and choose "any" (default) or "all". Direct, through-components, keyword and inferred matches all count.
- **FR-013**: Sorting by experience uses relevant years. It MUST NOT hide anyone: candidates with unknown experience are listed last.
- **FR-014**: Filters MUST combine with each other and with the status tabs, be held in the page address, and be removable with "Clear filters".
- **FR-015**: With filters active, the status tab counts MUST reflect them, and the page MUST say how many candidates are shown out of the total and how many were hidden for lack of data.
- **FR-016**: "Past applicants who fit" is not affected by the filters.
- **FR-022**: Each candidate row MUST also show relevant years and the number of required skills matched out of the job's required skills; when skills are picked, the row MUST name those the candidate matched and mark inferred ones. A candidate with no such data shows that it is not available.

**Fill the form**

- **FR-017**: On "Fill the form" the page MUST show a spinner with a short status at once and disable the button until the result arrives, also after returning with Back.
- **FR-018**: Without scripting in the browser, the button MUST still work as today.

**Across all three**

- **FR-019**: Scores, suggestions, decisions, screening rules and automated decisions MUST NOT change, and no new AI call is made.
- **FR-020**: Role titles and resume quotes shown on the Timeline, Skill history, Overview and candidate list MUST be identity-masked. The candidate's name and contact details stay in the header, and the Resume tab is unchanged.
- **FR-021**: Existing audit entries MUST be unchanged; filtering and viewing tabs add no new ones beyond today's candidate view.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A recruiter can tell, without scrolling on a laptop screen, a candidate's score, suggestion, decision, missing required skills and whether anything needs attention.
- **SC-002**: 100% of candidates with dated roles show them on the Timeline, with or without findings.
- **SC-003**: A recruiter can reduce a list to candidates with two chosen skills and the most experienced first in under 30 seconds, without opening any candidate.
- **SC-004**: A filtered view reopened from its address lists the same candidates in the same order.
- **SC-005**: Visible feedback appears within half a second of clicking "Fill the form", and one click sends exactly one request.
- **SC-006**: Every action that works on these screens today still works.

## Assumptions

- Roles come from data already stored for the application or readable from the resume by the existing fixed rules; no AI is called. Employer appears only where the role line names it; education is a level without dates.
- A gap longer than 3 months is worth showing; shorter ones are normal notice periods.
- "Relevant experience" means the same figure the score uses; for older applications it is the years read from the resume, and the page says so.
- Other candidate tabs (Resume, Interview, the other checks) keep their content and take only the shared visual changes.
- Ordering by experience replaces the minimum and maximum experience filter (owner, 2026-12-23), so no one is excluded by years of experience.
- Desktop and laptop use comes first; the screens must remain usable on a narrow window.
- Builds on specs/012 (skill matching) and specs/013 (overlaps are never findings).
- Out of scope: parallel resume processing, the careers site, and interview pages.
