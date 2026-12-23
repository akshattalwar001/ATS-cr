# Implementation Plan: Professional UI Redesign

**Branch**: `015-professional-ui-redesign` | **Date**: 2026-12-23 | **Spec**: [spec.md](./spec.md)

## Summary

Give every page one light, professional look taken from the UI UX Pro Max design system, adjusted to the owner's brand decisions. The shared stylesheet is rewritten around named design tokens, repeated markup moves into shared template macros, inline styles are removed, and the layouts of the dashboard, candidate list and candidate page change. Routes, data, scoring and decisions stay as they are. The three main recruiter screens are built first and shown to the owner before the rest.

## Technical Context

**Language/Version**: Python 3 (existing `.venv`), HTML, CSS, a little plain JavaScript (existing)

**Primary Dependencies**: FastAPI and Jinja2 as today. No new dependency.

**Storage**: Unchanged. No new column, table or setting.

**Testing**: pytest, offline (612 passing before this change); page checks in the built-in browser on a throwaway demo database

**Target Platform**: Current desktop and mobile browsers

**Project Type**: Server-rendered web application

**Performance Goals**: No extra request compared with today; one font family instead of two

**Constraints**: No framework or build step; works without scripting as today; existing URLs, form fields and audit entries unchanged; legal and consent wording unchanged

**Scale/Scope**: 33 template files, 424 lines of CSS, 340 inline styles in 26 files

## Constitution Check

*GATE: passed before research and re-checked after design.*

| Principle | Result |
|---|---|
| I. Masked data only | Pass. No AI call or masking changes. Templates show the same masked text as today. |
| II. Automated decisions limited and overturnable | Pass. Same forms post to the same routes. Automatic decisions keep their label, reason, Confirm and Overturn, and are now visible on every tab. |
| III. Explainable scoring | Pass. "How the score was built" keeps every point and quote. |
| IV. Third-party failures never block | Pass. Only the font comes from outside, as today, with a system font as fallback. |
| V. Resume-blind interviews | Pass. Presentation only; candidates still see no scores. |
| VI. Every action audited | Pass. No route gains or loses an audit entry. |
| Data protection | Pass. Consent and notice wording is locked by a test. The throwaway demo database stays outside the project. |
| Workflow | Pass. Jinja2 and the shared stylesheet; `?v=` is bumped; tests stay offline. |

No violations, so Complexity Tracking is not needed.

## Design

The rules are in [design-system/ats/MASTER.md](../../design-system/ats/MASTER.md). What each screen must keep is in [contracts/ui-contract.md](./contracts/ui-contract.md).

1. **Tokens first.** `style.css` starts with the guide's colours, type, spacing and radii as CSS variables. No template or later CSS rule uses a raw colour.
2. **Shared pieces.** `app/templates/_ui.html` holds macros for status labels, avatar, score meter, icons, page head and empty states, so the same status has the same words and look everywhere (FR-003, FR-004).
3. **Workspace menu.** The same link list is rendered as a sidebar on wide screens and inside a native `<details>` menu on narrow ones. No script needed (FR-016).
4. **Dashboard.** One strip of numeric figures, those needing action first. Quality is a link under it. "Reset to demo data" goes to a "Demo data" section at the bottom, with its typed RESET unchanged.
5. **Candidate list.** Status tabs, then one filter bar, then rows of about 56 pixels with their own Experience and Required skills columns. The score explanation moves to the row's tooltip and stays in full on the candidate page.
6. **Candidate page.** Two columns: tabs and content on the left, a sticky decision panel on the right on every tab. The panel holds the status, the automatic-decision notice with Confirm and Overturn, and the decision form. Under 1100 pixels it sits above the tabs.
7. **Careers and interview.** One column on phones, 16-pixel fields, 44-pixel controls.
8. **Logo.** `brand.py` serves the original navy and orange artwork. Today it recolours the navy for a dark background.

### Order of work

1. Guide, tokens, shared pieces and menu
2. Dashboard, candidate list, candidate page → **owner checkpoint** with before and after pictures (SC-007)
3. Careers site, application form and interview room
4. All remaining screens
5. Checks at four widths and by keyboard, then docs

During step 2, screens not yet redesigned already pick up the new colours from the tokens. Nothing is committed half-finished.

## Project Structure

### Documentation (this feature)

```text
specs/015-professional-ui-redesign/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/ui-contract.md
├── checklists/requirements.md
└── tasks.md                 # created by /speckit-tasks
```

### Source Code (repository root)

```text
design-system/ats/
└── MASTER.md                # design guide (from UI UX Pro Max, with owner decisions and page rules)
app/
├── brand.py                 # original logo colours, light favicon
├── static/style.css         # rewritten around tokens
└── templates/
    ├── _ui.html             # new: shared macros
    ├── _nav.html            # new: menu links, used twice by app.html
    ├── _head.html           # font, theme colour, ?v=
    ├── application/_decision.html   # new: decision panel
    └── (all existing pages)
tests/
├── test_design.py           # new: tokens, contrast, leftovers, locked wording, menu
└── (existing tests)
```

**Structure Decision**: Keep the single FastAPI project. All work is in templates, the stylesheet and `brand.py`. A route changes only if a page needs a value it already has access to.

## Risks

| Risk | Handling |
|---|---|
| An action is lost while markup moves | The UI contract lists every form and link per page; a test compares form targets and field names |
| Legal wording changes by accident | A test locks the text |
| Tests that look for markup break | Only 8 lines depend on markup; those class names are kept |
| Old stylesheet stays cached | `?v=` is bumped |
