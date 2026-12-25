---
paths:
  - "app/candidate_view.py"
  - "app/templates/**"
  - "app/static/**"
  - "design-system/**"
  - "tests/test_design.py"
---

# Recruiter screens (`app/candidate_view.py`, specs/014)

- Pure view models over stored data: no writes, no AI, nothing changes a score or status. Resume-derived text it returns is masked.
- **Candidate list** (`/recruiter/jobs/{id}`): GET filters `sort` (score: `desc`, `asc`), `exp` (experience between equal scores: `most`, `least`), `min_score`, `max_score`, `skill` (repeat, ticked in a native dropdown), `match=any|all`, kept across status tabs. "Has the skill" is the score's own credit rule (inferred counts). Bad values are ignored; applications lacking a needed figure are hidden and counted.
- **Candidate page**: the decision panel holds the current decision and every way to make, confirm or overturn it; Overview leads with score, required skills, years and open items; the score detail is collapsed. The Timeline tab always lists dated roles (read from the resume by the screening role reader, plus stored `match_data` roles), with gaps over 3 months and overlaps as a neutral note. The Skill history tab always lists every job skill. Findings sit on their role or skill (`application/_macros.html`).
- **Fill the form** shows a spinner and blocks a second submit (inline script in `job_form.html`).

# Look and layout (specs/015)

- One light look on every screen. `design-system/ats/MASTER.md` is the design guide (UI UX Pro Max; orange accent and IBM Plex Sans are the owner's choices). Do not regenerate it with `--force`.
- All colours, sizes and fonts are tokens at the top of `app/static/style.css`; templates use no raw colours and no inline styles except `--…` data values.
- Shared pieces: `templates/_ui.html` (status, suggestion, avatar, score, empty), `_nav.html` (workspace menu), `application/_decision.html` (the candidate page's decision panel: right column, above the tabs on narrow screens).
- On touch and narrow screens every standalone control is at least 44px high; the page never scrolls sideways (wide tables scroll in `.tbl-wrap`).
- `tests/test_design.py` checks that forms, links and fields match `tests/data/ui_baseline.json`, locked notice texts, contrast, and that nothing of the old dark look is left. Change the baseline only for an intended change of actions.
- A refused form returns with what was typed, a notice, and `ui.err(errors, "<field>")` inside the field's label
  (`app/textlimits.too_long`). Never add HTML `maxlength`: it cuts pasted text silently.
