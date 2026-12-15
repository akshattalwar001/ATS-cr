# Implementation Plan: Automatic Shortlisting and Shortlisted Tab

**Branch**: `002-auto-shortlist-and-tab` | **Date**: 2026-12-15 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/002-auto-shortlist-and-tab/spec.md`

## Summary

Add a Shortlisted tab and automatic shortlisting.

- **Automatic shortlisting** is a small step in `pipeline.process_application`, after scoring and
  integrity screening. It reuses the existing `decide()` result: an application qualifies when
  `auto_status == "shortlist"` (score at or above the job's shortlist threshold, no knockout
  missed), the resume has at least `MIN_WORDS` words, it has no screening finding of any kind, the
  job's new `auto_shortlist` setting is on, and no person has decided or overturned it. No new
  scoring rule and no new threshold.
- **Decision tracking** reuses the screening pattern: the system's decision is marked
  (`decision_source="shortlist"`, `shortlist_state`), audited with score and threshold, and a
  recruiter can confirm or overturn it. Confirming sets `decided_by_human`, so every existing
  guard that protects human decisions protects it. Overturning locks automatic shortlisting for
  that application.
- **Shortlisted tab**: a new `GET /recruiter/shortlisted` page and a navigation entry beside Jobs,
  with filters by job and by "system, not yet confirmed", plus a dashboard count.
- **Candidate page**: a banner for an automatic shortlist with score, threshold, Confirm and
  Overturn.

No new packages, no emails, no new services.

## Technical Context

**Language/Version**: Python 3.12 (project `.venv`)

**Primary Dependencies**: FastAPI, Jinja2, SQLAlchemy 2.0. No new packages.

**Storage**: SQLite by default, Postgres supported. One new `jobs` column and five new
`applications` columns, added through `_ensure_schema`.

**Testing**: pytest, offline. Pure rule function tested directly, plus pipeline and route tests
with the existing helpers in `tests/test_screening_flow.py`.

**Target Platform**: The existing single FastAPI server.

**Project Type**: Server-rendered web application (monolith).

**Performance Goals**: A qualifying application is shortlisted when scoring finishes, inside the
1-minute target (SC-002). The tab loads the full shortlist in one query.

**Constraints**:

- Constitution v3.0.0 Principle II: two automated outcomes only, both overturnable and audited.
- No candidate email or invitation from an automatic shortlist (FR-011).
- Shortlisting failure never blocks scoring.

**Scale/Scope**: Hundreds to low thousands of applications; the tab is one filtered query.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design.* Constitution v3.0.0.

| Principle | How this plan complies | Status |
|---|---|---|
| I. Masked data only | No AI call is added; the rule uses the stored score, findings and word count. | PASS |
| II. Automated decisions limited, rule-based, overturnable | Only the new step sets `status="shortlisted"`, and only when every listed condition holds. It never uses an AI score or note alone. Rejection wins: the step runs after screening and skips any application that is not `new`. Marked `decision_source="shortlist"`, audited with score and threshold, overturn locks it, confirm sets `decided_by_human`. A person's decision is never changed; an unconfirmed shortlist is withdrawn only when its basis disappears, with an audit entry. | PASS |
| III. Explainable, safe scoring | Reuses `decide()`; near-empty text and a missed knockout already route to review and are excluded explicitly. Scoring is unchanged. | PASS |
| IV. Third-party failures never block | The step is pure Python on stored fields and wrapped in try/except: a failure audits `shortlist_error` and leaves the score and status as they were. | PASS |
| V. Interviews resume-blind | Not touched. An automatic shortlist only makes the manual "Send invitation" button available. | N/A |
| VI. Every action audited | New actions: `auto_shortlisted`, `shortlist_confirmed`, `shortlist_overturned`, `shortlist_withdrawn`, `shortlist_error`, plus `shortlisted_viewed`. | PASS |
| Data protection | No email, invitation or candidate-visible change. Candidate pages never show shortlist state. | PASS |
| Development workflow | New columns get `_ensure_schema` lines; templates server-rendered; any stylesheet change bumps `?v=`. | PASS |

No violations, so Complexity Tracking is empty.

## Project Structure

### Documentation (this feature)

```text
specs/002-auto-shortlist-and-tab/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── routes.md
├── checklists/
│   └── requirements.md
└── tasks.md          # created by /speckit-tasks
```

### Source Code (repository root)

```text
app/
├── shortlisting.py              # NEW: qualifies(), apply(), confirm(), overturn() - pure rule + state changes
├── pipeline.py                  # call shortlisting.apply after run_screening (try/except)
├── models.py                    # Job.auto_shortlist; Application shortlist_* columns
├── main.py                      # routes, _ensure_schema lines, decide_application, job save, dashboard count
├── screening/__init__.py        # apply_rejection_rule withdraws an unconfirmed auto shortlist it replaces
└── templates/
    ├── app.html                 # "Shortlisted" nav entry
    ├── shortlisted.html         # NEW: the tab
    ├── application.html         # automatic-shortlist banner
    ├── dashboard.html           # shortlisted count card
    └── job_form.html            # "Shortlist automatically" checkbox
tests/
├── test_shortlisting.py         # NEW: rule, pipeline, routes, tab
└── test_screening_flow.py       # existing tests pinned to auto_shortlist off where they assert status "new"
```

**Structure Decision**: One new module (`app/shortlisting.py`) mirroring `app/screening/`, keeping
the rule out of the web layer. The state fields reuse the screening pattern.

## Complexity Tracking

No constitution violations to justify.
