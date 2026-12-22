# Implementation Plan: Job Form Autofill from Pasted Text

**Branch**: `008-job-form-autofill` | **Date**: 2026-12-22 | **Spec**: [spec.md](./spec.md)

## Summary

On the New job page the recruiter pastes text and clicks **Fill the form**. The browser posts the pasted text plus the current form values to a new route. The route calls a thin Groq module that returns job fields as JSON. Python cleans them, merges them into the empty fields only, and re-renders the same form with the merged values and a "filled by AI, check before saving" note. Nothing is saved; the existing `POST /recruiter/jobs/save` stays the only way to create a job. Fully server-rendered, no JavaScript needed.

## Technical Context

**Language/Version**: Python 3.11+

**Primary Dependencies**: FastAPI, Jinja2, httpx (already used by `app/review.py`)

**Storage**: none new. No column, no table. One `AuditLog` row and one `AICall` row per attempt.

**Testing**: pytest, offline; the Groq call is stubbed by monkeypatching the module function.

**Target Platform**: existing web app

**Project Type**: web service with server-rendered pages

**Performance Goals**: filled form within 15 s (SC-005); one Groq call, 30 s timeout, at most one retry on 429/5xx when Retry-After ≤ 10 s.

**Constraints**: no client-side framework; Groq key optional; pasted text never stored; trace content not recorded for this step.

**Scale/Scope**: one route, one module, one template change, a Quality-page step label.

## Constitution Check

| Principle | Check | Result |
|---|---|---|
| I. Masked Data Only | Pasted text is job text, not a resume or candidate text. No candidate data reaches this call. | Pass |
| II. Automated decisions | Touches no `status` or `auto_status`; no job is created without the recruiter's Save. | Pass |
| III. Explainable scoring | Scoring unchanged; the recruiter still owns every scoring field before save. Thresholds, toggles, difficulty never set by AI. | Pass |
| IV. Third-party failures | New thin module `app/job_autofill.py`; returns an error result on any failure, never raises; tests stub it. | Pass |
| V. Interviews | Interview difficulty is not set by AI (clarification Q3). | Pass |
| VI. Audit | Each attempt audited as `job_autofill` with outcome and field names, no pasted text. | Pass |
| Data protection | Pasted text not stored in DB; trace content skipped for this step (the text may hold a hiring manager's name or email and is not run through `mask_identity`). | Pass |

Re-checked after Phase 1 design: still passes.

## Project Structure

### Documentation (this feature)

```text
specs/008-job-form-autofill/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/autofill-route.md
└── tasks.md            (speckit-tasks)
```

### Source Code (repository root)

```text
app/
├── job_autofill.py        NEW: extract_job_fields(text) -> AutofillResult (Groq call + cleaning), merge()
├── ai_calls.py            STEPS += "job_autofill"
├── quality.py             STEP_LABELS["job_autofill"] = "Job autofill"
├── main.py                POST /recruiter/jobs/autofill; job_new passes form values + autofill state
├── templates/job_form.html  autofill card (New job only); fields read from a `v` values dict
└── static/style.css       (only if needed) + bump ?v= in templates/_head.html
tests/
└── test_job_autofill.py   NEW: cleaning, merge, route (stubbed), failure, too-short, audit, not-on-edit
```

**Structure Decision**: one new thin module next to `review.py`, following its Groq call pattern. The form template switches from reading `job.*` directly to a `v` dict built by one helper in `main.py`, so New, Edit and Autofill render through the same code.

## Complexity Tracking

None.
