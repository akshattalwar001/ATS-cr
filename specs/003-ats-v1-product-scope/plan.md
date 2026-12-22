# Implementation Plan: ATS Version 1 Product Scope

**Branch**: `003-ats-v1-product-scope` (spec directory only; no git branch created) | **Date**: 2026-12-17 | **Spec**: [spec.md](./spec.md)

## Summary

Version 1 adds five things to the existing FastAPI and Jinja2 ATS, delivered in this order because each later piece plugs into the earlier ones:

1. **Tabbed candidate profile with a scorecard.** The candidate page becomes Overview, Resume, five check tabs (Timeline, Skill history, Document, Duplicates, AI notes) and Interview, selected with a `?tab=` query so every tab is linkable and needs no client framework. The Overview scorecard shows the score breakdown beside one screening line per check. To show "passed / not run / could not run", screening must record a per-check status, which it does not today (it stores only one overall `screening_status`).
2. **Formatted resume.** A deterministic, rule-based formatter turns the stored extracted text into standard sections. No AI is used, so it cannot add or reword anything. An automated test proves every source line is kept.
3. **Live processing pipeline.** Fetching email resumes moves into a background run that records real per-stage progress for each application. A polled status endpoint drives a pipeline page that replaces the loading overlay. The profile shows the same progress for any unfinished application.
4. **Verification questions in AI interviews.** Verification questions are extra interview turns, each tied to one masked resume snippet already allowed by `build_context`. Two small new agents write and assess them. They never touch the job-skill score.
5. **Proctoring.** Vanilla browser JavaScript in the interview room reports window, paste, camera and device events to the server. A fixed Python rule turns events into a rating. Flags are advisory and never change a score or status. Retention and deletion are enforced and audited.

## Technical Context

**Language/Version**: Python 3 (existing project; SQLAlchemy 2.0 style models)

**Primary Dependencies**: FastAPI, Jinja2, SQLAlchemy, pdfplumber, python-docx, CrewAI + Groq/Anthropic (interviews, lazy import), Microsoft Graph via MSAL. No new Python dependency planned. One vendored static asset for in-browser face detection (see research R6).

**Storage**: SQLite by default, PostgreSQL by `DATABASE_URL`. No migrations framework: every new column gets an `ALTER TABLE ... ADD COLUMN` line in `_ensure_schema`; new tables come from `create_all`. Proctoring snapshots are files in a new `proctoring/` folder, kept out of version control.

**Testing**: `pytest`, offline. LLMs, Graph, mail and the speech server are stubbed. New agents are stubbed through new `engine._run_*` functions. Browser-side proctoring is tested through its HTTP contract (events posted, rating computed). The JavaScript itself gets a manual checklist in the quickstart.

**Target Platform**: Server-rendered web app. Recruiter area on desktop browsers. Interview room on desktop browsers (camera, microphone and focus events are unreliable on phones, per spec assumptions).

**Project Type**: Single web application (`app/` package, Jinja2 templates, static files).

**Performance Goals**: Pipeline status refreshes every 1 to 2 seconds while a run is active. Profile tab switch is one normal page load. Formatting a resume takes well under 100 ms (pure text work).

**Constraints**: Resume formatting must be lossless. No AI sees unmasked text. Third-party failure never blocks scoring or the interview. No client-side framework or build step. Candidate-facing pages never reveal scores, claims tested or ratings.

**Scale/Scope**: Hiring-team scale: tens of recruiters, hundreds of applications per job, mailbox batches up to about 100 resumes, one interview at a time per candidate.

## Constitution Check

*GATE: passed before Phase 0, with three items to resolve in design. Re-checked after Phase 1 below.*

| Principle | Result | Notes |
|---|---|---|
| I. Masked data only | Pass | The formatter is deterministic Python on stored text for the recruiter's own screen. Verification claims come only from `build_context` evidence snippets (at most 6, 300 characters, sensitive sections dropped). Nothing new reaches an AI unmasked. |
| II. Automated decisions limited and overturnable | Pass | Pipeline view only displays state. Proctoring flags and verification results never set `status`, `auto_status` or any score. No new automated decision. |
| III. Explainable scoring | Pass | `rule_score` and `decide` untouched. Rating for proctoring is computed by documented fixed weights. |
| IV. Third-party failures never block | Pass | Progress writes swallow their own errors. Verification agent failure completes the interview with a note. Face-detection load failure records "monitoring unavailable", not misconduct. |
| V. Resume-blind interviews | **Pass with amendment proposed** | Evaluation and Overall stay resume-blind and never see verification data. The new verification assessment step must compare an answer to one masked resume claim, so it is by nature not resume-blind. It is a separate, non-scoring step. Recommend a MINOR amendment that names it explicitly (see Complexity Tracking). |
| VI. Every action audited | Pass | New audit actions listed in data-model.md. Purge of proctoring data inserts audit rows (the log stays append-only). |
| Data protection | Pass with additions | Proctoring needs its own recorded consent. `proctoring/` joins the do-not-commit list. Proctoring rows and files are deleted with the application. The notice wording is still a draft pending legal review (spec D8). |
| Development workflow | Pass | New columns get `_ensure_schema` lines. Tests offline. Stylesheet version bump after CSS changes. |

**Post-design re-check (after Phase 1)**: No new violation. The design keeps `status`, `auto_status` and every score free of proctoring, verification and pipeline data (data-model.md rules). Two follow-ups are required before release, both in Phase F: amend Principle V (MINOR) to name the verification assessment step, and add `proctoring/` to the Data Protection do-not-commit list. Neither blocks Phases A to C.

## Project Structure

### Documentation (this feature)

```text
specs/003-ats-v1-product-scope/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── recruiter-pages.md      # profile tabs, pipeline page, JSON status
│   └── interview-proctoring.md # candidate-side proctoring and verification
├── checklists/requirements.md
└── tasks.md                    # created later by /speckit-tasks
```

### Source Code (repository root)

```text
app/
  main.py                      # tab routing on application_detail; run-based fetch-email; run pages; _ensure_schema lines
  models.py                    # + ProcessingRun, ProctorEvent; new columns (see data-model.md)
  progress.py                  # NEW: stage vocabulary + mark() helper (never raises)
  pipeline.py                  # call progress.mark() at stage boundaries and commit between stages
  resume_format.py             # NEW: lossless rule-based resume formatter
  email_intake.py              # poll_mailbox(on_result=...) so a run can record each message
  screening/__init__.py        # record per-check status in Application.screening_checks
  screening/base.py            # CHECKS vocabulary (check key -> finding kinds, label, explanation)
  interview/
    engine.py                  # turn kinds, verification steps, rating hook, skill-only average
    routes.py                  # proctoring endpoints, consent step, waiver, device check
    proctoring.py              # NEW: event kinds, rating rules, retention purge
    verification.py            # NEW: claim selection (Python) + stubs for two agents
    agents/verification_writer.py, verification_assessor.py   # NEW single-agent crews
    notice.py                  # + proctoring notice text
  templates/
    application.html           # becomes the tab shell; partials below
    application/_overview.html, _resume.html, _check.html, _interview.html   # NEW partials
    run.html                   # NEW pipeline page; _pipeline.html partial reused on the profile
    interview/room.html        # proctoring consent, device check, monitor script
    interview/report.html      # proctoring and verification sections (existing report template)
  static/
    style.css                  # tabs, pipeline, scorecard (bump ?v= in _head.html)
    pipeline.js                # NEW: polls run/application status, updates stages
    proctor.js                 # NEW: window, paste, camera, device and heartbeat reporting
    vendor/face-detector/      # NEW: vendored face detection model and runtime (research R6)
tests/
  test_profile_tabs.py, test_resume_format.py, test_pipeline_progress.py,
  test_verification.py, test_proctoring.py      # NEW, all offline
```

**Structure Decision**: Extend the existing single-project layout. No new service, no new process, no bundler. New logic lives in small modules beside the code it extends, in line with the "thin modules, stub-able" convention.

## Delivery Order

| Phase | Content | Spec stories | Depends on |
|---|---|---|---|
| A | Per-check status recording, tab shell, scorecard, five check tabs | US2, US3 | none |
| B | Resume formatter and Resume tab | US1 | A (tab shell) |
| C | ProcessingRun, progress marks, run page, profile pipeline strip | US7 | A (scorecard shows pending checks) |
| D | Verification questions | US5 | none (interview only) |
| E | Proctoring | US4 | D (shares the report and turn kinds), leadership decisions D1 to D5 |
| F | Constitution amendment, CLAUDE.md update, docs | all | A to E |

A to C are independent of leadership's interview decisions and can start immediately. D and E start once D1 to D9 in the spec have answers (defaults apply otherwise).

## Complexity Tracking

| Item | Why needed | Simpler alternative rejected because |
|---|---|---|
| New verification agents that see one masked resume claim (Principle V) | Checking an answer against a resume claim requires the claim. | Reusing the resume-blind Evaluation agent cannot do this, and giving it claims would break the invariant for the job-skill score. Fix: keep a separate non-scoring step, and amend Principle V (MINOR) to say so. |
| Vendored face-detection files in `static/vendor` (Principle: no build step) | The spec requires detecting no face and several faces. | A CDN link would send candidate camera frames' loading origin to a third party and fail offline. The browser's built-in detector is not available in most browsers. Vendoring needs no build step. |
| Intermediate commits inside `process_application` | Real progress must be visible to other requests while a resume is still processing. | One commit at the end shows nothing until it finishes. A second session writing progress would deadlock on SQLite's single writer lock (R4). |
