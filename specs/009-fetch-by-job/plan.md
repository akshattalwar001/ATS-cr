# Implementation Plan: Fetch Email Resumes by Job

**Branch**: `009-fetch-by-job` | **Date**: 2026-12-22 | **Spec**: [spec.md](./spec.md)

## Summary

The **Fetch email resumes** button opens a panel. In it the recruiter picks one open job (or "All open jobs") and a count of 1–100, default 10.

The fetch reads unread mail newest first, page by page, up to 500 emails. It matches each subject to a job before downloading anything:
- Emails for the chosen job are ingested until the count of new applications is reached.
- Emails for other jobs, or with no match, are left unread and only counted.

Subject matching gains **close matching**: short forms, joined or split words, and one-letter typos. It uses fixed rules in a new pure module, with no AI. The job with the most exact words still wins, so today's exact matches are unchanged; close words decide only where exact words found nothing or tied.

Close matches are recorded on the application and shown on the candidate page. The run page, summary line and audit name the job, the limit, and why emails were left.

## Technical Context

**Language/Version**: Python 3.11+

**Primary Dependencies**: FastAPI, Jinja2, SQLAlchemy, httpx (Graph). No new dependency.

**Storage**: SQLite or Postgres. Two new `applications` columns via `_ensure_schema`. Run details go into existing JSON columns.

**Testing**: pytest, offline. Graph is stubbed through `poll_mailbox` parameters and a fake `iter_unread`.

**Target Platform**: Server-rendered web app (Windows dev, any server).

**Project Type**: Web service with server-rendered pages.

**Performance Goals**: A fetch for 10 applicants usually reads 1–2 Graph pages. Close matching is under 1 ms per email against a handful of jobs.

**Constraints**:
- No client-side framework; the panel is `<details>` plus a form.
- The subject never goes to an AI.
- Other-job emails are never downloaded or marked read.

**Scale/Scope**: At most 500 emails read per fetch, at most 100 new applications, and tens of open jobs.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design: still passes.*

| Principle | Check | Result |
|---|---|---|
| I. Masked Data Only | Matching uses only the subject, locally. There is no AI call, and resume text and scoring inputs are unchanged. | Pass |
| II. Automated Decisions Limited | No `status` change. Filing an email under a job is intake, not a decision, and scoring, screening and shortlisting are unchanged (FR-014). | Pass |
| III. Explainable, Safe Scoring | Matching is fixed, repeatable rules. The match kind is recorded and shown to the recruiter. | Pass |
| IV. Third-Party Failures Never Block | Graph failures are handled as today. Run updates stay display-only and swallow errors. | Pass |
| V. Resume-Blind Interviews | Not touched. | Pass |
| VI. Every Action Audited | `run_started` records the job and limit, `email_fetched` records the new counts, and `ingested` records the match kind. | Pass |
| Data protection | The subject is already stored in the audit log. It is now also stored on the application and shown to logged-in recruiters only. | Pass |

## Project Structure

### Documentation (this feature)

```text
specs/009-fetch-by-job/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/fetch.md
├── checklists/requirements.md
└── tasks.md              # next phase
```

### Source Code (repository root)

```text
app/
├── job_match.py          # NEW: pure close-matching rules (normalise, SHORT_FORMS, match)
├── email_intake.py       # match_job via job_match; poll_mailbox(job_id, limit, scan); match before download
├── graph_client.py       # NEW iter_unread(max_items): lazy newest-first paging, group mode too
├── runs.py               # start(job, limit); run_mailbox passes filter; new tally keys; summary_line
├── models.py             # Application.job_match, Application.match_subject
├── main.py               # fetch_email validates form; dashboard passes open jobs + fetch_error; _ensure_schema lines
├── templates/
│   ├── dashboard.html    # <details> fetch panel replaces the plain button
│   ├── run_body.html     # job + limit header, "close match" marker, left-unread counts
│   └── application.html  # "Matched by close subject" note (the candidate page template)
└── static/style.css      # panel styles; bump ?v= in _head.html

tests/
├── test_job_match.py     # NEW: close-matching cases, exact-match regression, tie rules
├── test_email_intake.py  # filtered poll, limit, other-job untouched, deep scan, order change
├── test_runs.py          # run records job/limit/new tallies; summary line
└── test_app.py           # panel renders; validation redirects; candidate-page note
```

**Structure Decision**: Single FastAPI app, following the existing layout. The only new module is `app/job_match.py`. Live Graph access stays in `graph_client.py`, so tests stub it.

## Key Design Decisions

See [research.md](./research.md) for each decision's rationale and the alternatives considered:
- **R1, R2: close matching.** A pure module ranks jobs by exact words, then close words, then lowest job id. Rules:
  - phrase folding (machine learning→ml, full stack→fullstack)
  - short-form map
  - a one-edit typo rule for words of 5 or more letters
- **R3: matching before download.** Each email's subject is matched before anything is downloaded. Paging is lazy and stops at the count or at 500 emails.
- **R4: progress page.** It lists only the in-scope emails. Other-job, no-match and already-seen emails become counts.
- **R5: panel and validation.** A `<details>` panel with no JavaScript; the server validates the form and redirects with `fetch_error`.
- **R6: stored match.** Two new application columns, `job_match` and `match_subject`.

## Risks

- **Wrong job from a close word.** A short word like "dev" could pull a subject toward the wrong job. This is limited because exact words rank first, and every close match is labelled for the recruiter.
- **Behaviour change for no-match emails with no resume.** They now stay unread instead of being marked read as `no_resume`. This is intended (FR-009) and covered by a test.
- **The run page no longer lists no-match emails as rows.** They appear in the summary counts instead.

## Complexity Tracking

No constitution violations.
