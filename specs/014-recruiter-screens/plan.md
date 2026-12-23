# Implementation Plan: Recruiter Screens That Are Easier to Work With

**Branch**: `014-recruiter-screens` | **Date**: 2026-12-23 | **Spec**: [spec.md](./spec.md)

## Summary

Presentation-only change to three recruiter screens. A new pure module, `app/candidate_view.py`, turns data already
stored for an application into what the screens show: list facts and filters, timeline rows and skill history rows.
Routes stay thin, templates are redesigned, and one small inline script shows progress on "Fill the form". No schema
change, no AI call, no change to scoring, screening or decisions.

## Technical Context

**Language/Version**: Python 3 (project venv), Jinja2 templates

**Primary Dependencies**: FastAPI, SQLAlchemy, the existing shared stylesheet. Nothing new.

**Storage**: existing tables, read only. No new columns.

**Testing**: pytest, offline

**Target Platform**: local/server web app, desktop browsers first

**Project Type**: server-rendered web application

**Performance Goals**: candidate list with a few hundred applicants renders without a noticeable wait

**Constraints**: no client framework or build step; filters work without scripting

**Scale/Scope**: three screens; tens to low hundreds of applicants per job

## Constitution Check

| Principle | Effect | Result |
|---|---|---|
| I. Masked data only | No AI call. Role titles shown on the Timeline are passed through `mask_identity()` | Pass |
| II. Automated decisions | `auto_status` and `status` untouched; confirm and overturn forms unchanged | Pass |
| III. Explainable scoring | Score not recomputed; every point and quote stays on the page (FR-003) | Pass |
| IV. Third-party failures | No new external call | Pass |
| V. Interviews | Not touched | Pass |
| VI. Audit | Existing entries unchanged; filtering is not a new recorded action (FR-021) | Pass |
| Development workflow | Offline tests; no new column; `?v=` bumped for the stylesheet | Pass |

Re-checked after design: no change.

## Design

### `app/candidate_view.py` (new, pure: no database writes, no AI, no network)

- `facts(app)`: relevant years (and where they came from), matched skills with their type, required matched / total.
  "Has the skill" is the score's own rule (`scoring` credit above zero), so inferred counts.
- `parse_filters(query, job)`: validated `Filters`; bad values are dropped. `apply(apps, filters)` returns the kept
  list, sorted, and the number hidden for lack of data.
- `timeline(app, findings, today)`: rows newest first with length, skills shown, overlap note, attached findings,
  gaps over 3 months; findings that match no row are returned separately.
- `skill_history(app, findings)`: one row per required and nice-to-have skill: time, last used, how matched, roles,
  attached findings; plus unattached findings.

### Routes (`app/main.py`)

- `job_candidates`: reads the new query parameters, filters before counting the tabs, passes facts per row.
- `application_detail`: passes the facts, timeline and skill-history view models to the template.

### Templates

- `candidates.html`: a filter panel (a GET form) above the table; tab links keep the filters; rows show years and
  required skills matched; "Showing N of M" and "Clear filters".
- `application.html` + `_overview.html`: header and an "At a glance" card first (score, suggestion, decision,
  required matched and missing, years, what needs attention), then the decision form, then screening, then "How the
  score was built" collapsed, AI review and the data actions.
- New `_timeline.html` and `_skill_history.html`; the status and finding blocks of `_check.html` move into a shared
  macro file so all three keep the same "Mark checked" form.
- `job_form.html`: spinner, status text and an inline script (disable on submit, block a second submit, restore on
  `pageshow`).
- `style.css` additions; `?v=13` in `_head.html`.

## Project Structure

### Documentation (this feature)

```text
specs/014-recruiter-screens/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md
├── contracts/ui.md
├── checklists/
└── tasks.md          (next phase)
```

### Source Code

```text
app/
├── candidate_view.py                    (new)
├── main.py                              (two routes)
├── static/style.css
└── templates/
    ├── _head.html, candidates.html, job_form.html, application.html
    └── application/_overview.html, _timeline.html, _skill_history.html, _macros.html, _check.html
tests/
├── test_candidate_view.py               (new)
├── test_recruiter_screens.py            (new: routes and pages)
└── test_profile_tabs.py and others      (wording updates where needed)
```

**Structure Decision**: the existing single FastAPI app; logic in one new module so it is testable without pages.

## Risks

- Role lines are read by fixed rules; an unusually formatted resume may miss a role. The tab says where the list
  came from, and the Resume tab stays one click away.
- The Timeline reads dates from the resume text directly and masks only the titles.
- Existing tests that look for current page wording will need updating.

## Complexity Tracking

No constitution violations.

## Filter change (2026-12-23)

- The skill tick boxes sit in a native expandable dropdown (no scripting) whose label shows how many are picked;
  the any/all choice sits beside it.
- One "Sort by" list replaces "Sort by score": highest score, lowest score, most experience, least experience.
- The minimum and maximum years fields and their parsing are removed. Experience order uses the same years figure
  the row shows.
- Later the same day the owner split "Sort by" into two lists: score first, then experience.
