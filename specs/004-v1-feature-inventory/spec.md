# Feature Specification: Version 1 Feature Inventory for Leadership

**Feature Branch**: `004-v1-feature-inventory`
**Created**: 2026-12-17
**Status**: Draft
**Input**: User description: "An artifact that is a feature list of everything used or built in the project so far. The audience is upper management. Its goal is to log the features for the Version 1 release of the product (mostly for internal use), and to suggest features not yet built that could be added quickly and logged for the release."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See everything Version 1 contains (Priority: P1)

A senior manager opens one page and sees every capability of the applicant tracking system, grouped by area of the hiring process, each with a plain-language description and a release status. In a few minutes they can say what Version 1 does, without reading code or technical documents.

**Why this priority**: This is the record leadership signs off for the Version 1 release. Without it, nothing else on the page matters.

**Independent Test**: Give the page to someone who has not seen the product. Within 5 minutes they can name the main stages of the hiring flow the product covers and say which capabilities are already working.

**Acceptance Scenarios**:

1. **Given** the page is open, **When** the reader looks at the top, **Then** they see the release headline: how many features are delivered, how many are new in Version 1, how many are planned for Version 1, and how many are deferred.
2. **Given** the inventory section, **When** the reader scans it, **Then** every feature has a name, a one-sentence business description, its area (for example screening, interviews, governance) and exactly one status.
3. **Given** a feature that is planned but not yet built, **When** the reader looks at it, **Then** its status says so plainly and never reads as delivered.

---

### User Story 2 - Choose quick additions for the release (Priority: P2)

A manager sees a short list of features that are not built yet but could be added quickly because they reuse what already exists. Each suggestion shows the business value, the rough effort, and what it builds on, so the manager can pick some to log for the release.

**Why this priority**: The user asked for these suggestions explicitly; they turn the inventory into a decision tool.

**Independent Test**: For each suggestion the reader can say, from the page alone, why it is worth doing, roughly how big it is, and which existing capability it relies on.

**Acceptance Scenarios**:

1. **Given** the suggestions section, **When** the reader reviews it, **Then** each suggestion has a value rating, an effort rating (small, medium) and the existing capability it builds on.
2. **Given** the suggestions, **When** the reader compares them, **Then** they are ordered with the highest value for the lowest effort first (the "quick wins").

---

### User Story 3 - Find and filter features (Priority: P3)

A manager narrows the list by status or area, or searches by a word, for example to see only deferred items before a planning meeting.

**Why this priority**: Useful once the list is long; the page still works without it.

**Independent Test**: Choosing "Deferred" shows only deferred features, and clearing it shows all of them again.

**Acceptance Scenarios**:

1. **Given** the inventory, **When** the reader picks a status or area filter, **Then** only matching features show and the count updates.
2. **Given** a search word, **When** the reader types it, **Then** features whose name or description contain it remain.

---

### Edge Cases

- A feature that is built but not yet released (built in this cycle, awaiting sign-off) is shown as "New in V1", not as long-standing.
- A feature listed as planned that depends on an open leadership decision names that decision.
- A feature that is deliberately excluded from Version 1 is shown as "Out for V1" with the reason, so it is not mistaken for an oversight.
- On a phone-width screen every column of information is still readable.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The artifact MUST list every capability the product has delivered so far, and every capability specified for Version 1, as one inventory.
- **FR-002**: Each inventory entry MUST have a name, a one-sentence description in business language, an area, and exactly one status from: Delivered, New in V1, Planned for V1, Later, Out for V1.
- **FR-003**: The artifact MUST open with a summary of counts by status and a short statement of what Version 1 is for.
- **FR-004**: The artifact MUST include a separate list of suggested additions that are not built, each with value, effort and what it builds on, ordered as quick wins first.
- **FR-005**: The artifact MUST state the open decisions leadership still has to make for Version 1, with the recommended default for each.
- **FR-006**: The artifact MUST let the reader filter the inventory by status and area and search it by text.
- **FR-007**: The artifact MUST use no technical terms a non-technical manager would need explained, and MUST NOT expose candidate data, credentials or internal file names.
- **FR-008**: The artifact MUST say when it was prepared and that its content reflects the product at that date.
- **FR-009**: Every status MUST match the product's actual state on the preparation date: nothing planned may be shown as delivered.

### Key Entities

- **Feature**: name, description, area, status, and an optional note (for example the decision it depends on).
- **Suggested addition**: name, value, effort, what it builds on, why it is quick.
- **Open decision**: the question, the recommended default, why it matters.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A manager new to the product can describe its hiring flow and Version 1 scope after 5 minutes on the page.
- **SC-002**: 100% of entries have a status, an area and a one-sentence description.
- **SC-003**: Every suggested addition can be judged (value, effort, dependency) without asking the team.
- **SC-004**: Filtering to any one status shows only that status and takes one action.
- **SC-005**: Leadership can mark which suggestions to add to the release in one review meeting.

## Assumptions

- The audience is internal leadership; the page is shared privately, not published to customers.
- "Feature inventory" (also called a release feature list or release scope) is the right form: a status-tagged list grouped by capability area, with a value-versus-effort shortlist of quick wins.
- Statuses reflect the code and specs on 2026-12-17: profile tabs, check tabs, the formatted resume and the live pipeline are built but not yet released, so they are "New in V1". Verification questions and proctoring are specified for Version 1 but not built, so they are "Planned for V1".
- Effort ratings are rough team estimates (small: about a week or less; medium: a few weeks), not commitments.
- The interview feature menu and open decisions come from the Version 1 product scope (`specs/003-ats-v1-product-scope`).
