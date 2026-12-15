# Implementation Plan: Resume Integrity Screening

**Branch**: `001-resume-integrity-screening` | **Date**: 2026-12-15 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/001-resume-integrity-screening/spec.md`

## Summary

Add an integrity-screening step to `pipeline.process_application`, run right after scoring. It
raises neutral findings from five factual checks:

- timeline overlaps and title changes
- skill years compared with tool release years
- hidden text in PDF and DOCX files
- near-duplicate work history across candidates
- contact details shared by different people

It also runs one AI plausibility review on masked text, which never rejects. Per the clarified
spec, any factual finding rejects the application automatically (`status="rejected"`, marked as
coming from screening). A recruiter confirms or overturns the rejection. Confirming sends the
candidate a notice through the existing invitation mail path, which writes to `outbox/` when
sending is off.

Everything is deterministic, offline-testable Python using only the dependencies already
installed (`pdfplumber`, `python-docx`). The plausibility note goes through the existing Groq
client pattern and fails silently.

## Technical Context

**Language/Version**: Python 3.12 (project `.venv`)

**Primary Dependencies**: FastAPI, Jinja2, SQLAlchemy 2.0, pdfplumber (character colour, size and
position; PDF metadata), python-docx (run font colour, size and hidden flags; core properties),
Groq HTTP API through the existing `review.py` pattern. No new packages.

**Storage**: SQLite by default (`ats.db`), Postgres supported. One new table plus new
`applications` columns added through `_ensure_schema`.

**Testing**: pytest, offline. Fixture resumes are generated in tests: PDFs with `reportlab`
(already installed) and DOCX with python-docx. The plausibility call is stubbed.

**Target Platform**: The existing single FastAPI server.

**Project Type**: Server-rendered web application (monolith).

**Performance Goals**: Findings are visible within 1 minute of an application arriving (SC-005).
The non-AI checks for one resume take under 2 seconds with up to 5,000 stored applications.

**Constraints**:

- Masked text only for AI.
- No outside services except the existing AI provider.
- Screening failure never blocks scoring.
- No more than 2% automatic rejections on genuine resumes (SC-008).

**Scale/Scope**: Hundreds to low thousands of applications. Duplicate checks are a linear scan.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design.* Constitution v2.0.0.

| Principle | How this plan complies | Status |
|---|---|---|
| I. Masked data only | Plausibility review gets `mask_identity()` text only. Duplicate comparison uses masked text. Document checks and contact checks are deterministic, not AI calls. | PASS |
| II. Automated rejection only by integrity screening, overturnable | Only the screening step sets `status="rejected"`. It is marked `decision_source="screening"`, audited, shown with its findings, and reversible. AI plausibility notes never reject. Screening never overwrites a recruiter decision (`decided_by_human`). An overturn locks the application against re-rejection. | PASS |
| III. Explainable, safe scoring | Hidden text is removed before `rule_score` (FR-005), so scoring stays deterministic. Near-empty resumes (`MIN_WORDS`) keep going to review: screening still records findings but does **not** auto-reject them, to honour "never reject" for near-empty. | PASS (with the near-empty rule) |
| IV. Third-party failures never block | Plausibility returns `[]` on any failure. The whole screening step is wrapped so an exception logs a `screening_error` audit entry and leaves scoring results intact. | PASS |
| V. Consistent, resume-blind interviews | Not touched. | N/A |
| VI. Every action is audited | Audited events: screening run, auto-rejection, finding marked checked, confirm, overturn, notice sent. | PASS |
| Data protection | Findings and notices are personal data stored in `ats.db`. The notice contains no findings, scores or resume text. `outbox/` stays git-ignored. | PASS |
| Development workflow | New columns go in `_ensure_schema`. Templates are server-rendered. Any stylesheet change bumps `?v=`. | PASS |

No violations, so Complexity Tracking is empty.

## Project Structure

### Documentation (this feature)

```text
specs/001-resume-integrity-screening/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── routes.md          # recruiter HTTP routes and page contracts
│   └── screening.md       # internal module interface used by the pipeline and tests
└── tasks.md               # created by /speckit-tasks
```

### Source Code (repository root)

```text
app/
├── screening/                 # new package
│   ├── __init__.py            # run_screening(db, app, text, masked) -> ScreeningResult
│   ├── timeline.py            # role/date parsing, overlaps, title rank changes
│   ├── skill_history.py       # "N years of X" claims vs TOOL_RELEASE_YEAR and role span
│   ├── tool_years.py          # curated tool → first release year table
│   ├── document.py            # PDF/DOCX hidden text + file metadata; visible-text extraction
│   ├── duplicates.py          # shingle similarity vs other people's applications; shared contact
│   ├── plausibility.py        # Groq note on masked text, [] on failure
│   └── notice.py              # candidate rejection notice text
├── mailer.py                  # deliver() moved out of interview/invite.py, shared by both
├── parser.py                  # extract_text() uses document.visible_text() for PDF/DOCX
├── pipeline.py                # calls run_screening() after scoring
├── models.py                  # ScreeningFinding + new Application columns
├── main.py                    # screening routes, _ensure_schema lines, careers wording
└── templates/
    ├── application.html       # "Items to verify" panel, automated-rejection banner
    ├── dashboard.html         # count + link to rejections awaiting confirmation
    ├── screening_queue.html   # new: automated rejections awaiting confirmation
    └── careers.html           # replace "people ... make every decision" wording

tests/
├── test_screening_timeline.py
├── test_screening_document.py
├── test_screening_duplicates.py
└── test_screening_flow.py     # pipeline + routes: reject, confirm, overturn, notice, audit
```

**Structure Decision**: Single FastAPI app. Screening lives in its own `app/screening/` package so
each check is a pure function that can be unit-tested. `pipeline.py` stays the one entry point.
Email delivery moves to `app/mailer.py` so interview invitations and rejection notices share one
path and one `INVITE_SEND` switch.

## Phase 0 and 1 Outputs

- [research.md](./research.md): decisions on hidden-text thresholds, duplicate similarity, tool
  release data, timeline parsing, title ranks, person identity, the mail switch, and the
  near-empty rule.
- [data-model.md](./data-model.md): `ScreeningFinding`, the new `Application` columns, and state
  transitions.
- [contracts/routes.md](./contracts/routes.md) and
  [contracts/screening.md](./contracts/screening.md)
- [quickstart.md](./quickstart.md)

## Post-Design Constitution Re-check

The design keeps every gate above:

- The only new writer of `status` is `run_screening`.
- Overturn sets `screening_locked`, which `run_screening` respects on rescoring.
- The only AI call is the plausibility note on masked text, and its output kind is excluded from
  the rejection rule.

**Result: PASS.**

## Complexity Tracking

None.
