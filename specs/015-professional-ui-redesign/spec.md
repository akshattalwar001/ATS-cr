# Feature Specification: Professional UI Redesign

**Feature Branch**: `015-professional-ui-redesign`

**Created**: 2026-12-23

**Status**: Implemented

**Input**: Approved feature brief (owner, 2026-12-23). "I want you to do a whole UI UX refactor. I want to optimize it, I want to make it look more professional", using the installed UI UX Pro Max skills. Every screen gets one consistent, light, professional look; nothing the app does or decides changes.

## Clarifications

### Session 2026-12-23

- Q: See and approve the new look on the main recruiter screens before the others are redesigned? → A: Yes; dashboard, candidate list and candidate page first, with before and after pictures.
- Q: Where do the decision controls sit on a candidate's page? → A: In a panel on the right that stays in view; above the tabs on narrow screens.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Work through jobs and candidates faster (Priority: P1)

A recruiter signs in, sees at a glance what needs attention, opens a job, narrows the candidate list and decides on a candidate, all in a clean light workspace where the important things come first.

**Why this priority**: These screens are used every day and are the ones shown to clients.

**Independent Test**: Sign in, go from the dashboard to a job, filter the list, open a candidate and record a decision; compare each screen with the version before.

**Acceptance Scenarios**:

1. **Given** the dashboard, **When** it opens on a laptop, **Then** the summary figures form one tidy group, every figure is a number, and the jobs table starts without scrolling.
2. **Given** the dashboard, **When** the recruiter looks at the main actions, **Then** New job, Upload resumes and Fetch email resumes are there, and "Reset to demo data" is somewhere less prominent, still asking for RESET to be typed.
3. **Given** a job's candidate list, **When** it opens on a laptop, **Then** the filters take one compact bar and more candidates are visible without scrolling than today.
4. **Given** a candidate row, **When** the recruiter scans it, **Then** name, score, years, required skills matched, suggestion and decision are readable without cut-off or repeated text.
5. **Given** an automatically shortlisted or rejected candidate, **When** the page opens, **Then** the notice says it was automatic and why, with Confirm and Overturn clearly laid out together.
6. **Given** any candidate, **When** the page opens on a laptop, **Then** score, required skills, experience, current decision and the way to decide are all visible without scrolling.

---

### User Story 2 - A trustworthy careers site and interview (Priority: P2)

A candidate finds a role, applies and, if invited, takes the AI interview, on a phone or a computer, in a site that looks established and is easy to follow.

**Why this priority**: It is the company's public face, and many candidates use a phone.

**Independent Test**: On a phone-sized screen, open a role, submit an application, then open an interview link and answer a question.

**Acceptance Scenarios**:

1. **Given** a phone, **When** a candidate opens the careers site, a role and the application form, **Then** everything fits the width and every control is easy to tap.
2. **Given** the application form, **When** the candidate reads it, **Then** the automated-screening notice, the required consent and the optional "consider me for other roles" choice are present with their wording unchanged.
3. **Given** an interview link, **When** the candidate goes through the notice, questions, recording, waiting and finished steps, **Then** each step uses the new look and works as before.

---

### User Story 3 - Every other screen matches (Priority: P3)

Recruiters and HR interviewers move to any other screen and it clearly belongs to the same product.

**Why this priority**: Mixed old and new screens would look less professional than today.

**Independent Test**: Open every remaining screen in turn and check it against the same design rules.

**Acceptance Scenarios**:

1. **Given** any screen in scope, **When** it opens, **Then** it uses the same colours, type, spacing, buttons, tables, form fields, status labels and messages, with nothing left from the dark look.
2. **Given** the same status on two screens, **When** they are compared, **Then** it has the same words and the same appearance.

---

### User Story 4 - Usable on any screen size and by keyboard (Priority: P3)

Anyone can use the product on a narrow window, with a keyboard only, or with low vision.

**Why this priority**: Enterprise clients ask about accessibility, and narrow windows break today.

**Independent Test**: Use each screen at phone, tablet, laptop and desktop width, then again with the keyboard only.

**Acceptance Scenarios**:

1. **Given** a phone or narrow window, **When** a recruiter opens any workspace screen, **Then** the menu is collapsed behind one clearly labelled button and opens to show every destination.
2. **Given** keyboard use only, **When** the user moves through a screen, **Then** the focused control is always clearly visible and every control can be used, including the menu and dropdowns.

### Edge Cases

- Very long job titles, names, email addresses and skill names wrap or shorten without breaking the layout; shortened text can still be read in full.
- Empty lists, no search results and no open jobs show a helpful message in the new look.
- Candidates still being processed, not scored, failed or with a check that did not run are visibly different from ones that passed.
- Wide tables on a phone scroll inside their own area; the page itself never scrolls sideways.
- A visitor who asks their device for reduced motion sees no animation.
- If the web font cannot load, the screens stay tidy with the device's own font.
- With scripting turned off, everything that works today still works, including the menu.
- After the update, returning visitors see the new look, not a mix with stored old styles.

## Requirements *(mandatory)*

### Functional Requirements

**One consistent look**

- **FR-001**: Every screen in scope MUST use one shared set of colours, type sizes, spacing, corner and border styles, taken from a written design guide kept with the project.
- **FR-002**: The look MUST be light only, clean and minimal: light background, crisp borders, one clear sans-serif typeface, numbers aligned in tables, and the existing logo. Orange stays the brand accent, used for main actions and highlights.
- **FR-003**: Buttons, form fields, tables, status labels, tabs, notices, empty states and progress messages MUST each look and behave the same on every screen, with one clearly dominant main action per area.
- **FR-004**: Status MUST never be shown by colour alone; it always has words. The brand orange MUST NOT be confusable with the colours for warnings and rejections.
- **FR-005**: Movement MUST be brief and only used to show a change, and be absent when the visitor asks for reduced motion.
- **FR-006**: The design guide, page guidance and final checks MUST come from the installed UI UX Pro Max skills. Where the owner's decisions differ from the skill's suggestion (orange instead of blue), the owner's decision wins and the guide records it.

**Recruiter workspace**

- **FR-007**: The dashboard MUST show its summary as one even group of numeric figures, with those needing action first, and link to Quality without showing a word in place of a number.
- **FR-008**: "Reset to demo data" MUST move out of the main action row and keep its typed RESET confirmation.
- **FR-009**: The candidate list's sort, score, skill and any/all filters MUST fit one compact bar at laptop width and behave exactly as in specs/014.
- **FR-010**: Candidate rows MUST be shorter than today and not repeat the same fact, while keeping everything specs/014 requires on a row.
- **FR-011**: On the candidate page, the current decision and the controls for making, confirming or overturning it MUST sit together in one panel on the right, visible on opening at laptop size and staying in view on every tab while the page scrolls. On narrow screens the panel MUST sit above the tabs.
- **FR-012**: Automated decisions MUST stay clearly marked as automatic, with their reason and an equally visible way to overturn them.

**Careers site and interview**

- **FR-013**: The careers pages, application form and interview room MUST be designed for phones as much as for computers.
- **FR-014**: The wording of the automated-screening notice, consent texts and interview notice MUST NOT change.

**Access and sizes**

- **FR-015**: At 375, 768, 1024 and 1440 pixels wide no page may scroll sideways.
- **FR-016**: On narrow screens the workspace menu MUST collapse behind one labelled button and give access to every destination and Sign out.
- **FR-017**: Text MUST have a contrast of at least 4.5:1 against its background (3:1 for large text, control outlines and icons that carry meaning).
- **FR-018**: Every control MUST have a name, be usable by keyboard, show clear focus, and be at least 44 pixels high on touch screens.

**What must not change**

- **FR-019**: Every action, link, explanation, notice and piece of data available today MUST remain reachable, and page addresses MUST stay the same.
- **FR-020**: Scores, suggestions, decisions, screening, interviews, AI calls, emails, stored data and audit entries MUST NOT change.
- **FR-021**: The redesign MUST NOT send candidate or company data to any new outside service.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of screens in scope pass the design guide's checklist, with no dark-look leftovers.
- **SC-002**: On a 1440 by 900 screen, a job's candidate list shows at least 7 candidates without scrolling (about 5 today).
- **SC-003**: On a 1440 by 900 screen, a recruiter can see a candidate's key facts and record a decision without scrolling.
- **SC-004**: No screen scrolls sideways at any of the four widths.
- **SC-005**: Automated accessibility checks report no contrast, missing-name or missing-label problems on any screen.
- **SC-006**: Everything a recruiter or candidate can do today can still be done, and the full test suite passes.
- **SC-007**: The owner accepts the new look from before and after pictures of the dashboard, candidate list and candidate page before any other screen is redesigned, and again for the whole product at the end.

## Assumptions

- Wording may be tidied for clarity where it is not a legal or consent text; automated tests that check old wording may be updated only for that reason.
- Recruiters mostly use laptops and desktops, so their layouts are designed for those first; candidates' pages are designed for phones and computers equally.
- The typeface may change to the one the skill recommends. Fonts keep loading the way they do today.
- The screens stay server-rendered as today; no new web framework is added.
- The original resume keeps its own appearance in the viewer; only the frame around it changes.
- Builds on specs/014. Its rules on what the candidate page and list show and do still apply.
- Out of scope: new features, dark mode, a new logo, emails, AI prompts, and scoring, screening or decision rules.
