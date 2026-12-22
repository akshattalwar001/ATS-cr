# Research: ATS Version 1 Product Scope

No `NEEDS CLARIFICATION` remained in the spec. These are the design questions the codebase raised, with decisions.

## R1. Per-check status for the scorecard and check tabs

- **Finding**: `run_screening` stores findings and one overall `screening_status` (`ok`, `partial`, `skipped`, `error`). It cannot say whether a single check ran, passed or failed. The document check is wrapped in its own `try` that silently sets `doc_meta = {}` on failure, and the plausibility call only flips the whole run to `partial`.
- **Decision**: Add `Application.screening_checks` (JSON), one entry per check key (`timeline`, `skill_history`, `document`, `duplicates`, `plausibility`): `{status: passed|flagged|not_run|failed, flagged: n, open: n, reason, ran_at}`. `run_screening` fills it as each check runs. "Duplicates" covers the `duplicate` and `shared_contact` finding kinds. "Document" is the `hidden_text` kind and is `not_run` with a reason for plain-text resumes.
- **Rationale**: Meets the "never show passed unless it ran" rule (FR-019) with one small column and no behaviour change to rejection rules.
- **Alternatives**: A `ScreeningCheck` table (more joins for no gain at this size). Inferring status from findings alone (cannot tell "passed" from "did not run").
- **Older applications**: no `screening_checks` yet. Show "detail not recorded for this older application" and derive only the flagged count from stored findings. A job re-score fills it in.

## R2. Tab implementation

- **Decision**: Server-rendered tabs selected by `?tab=overview|resume|timeline|skill_history|document|duplicates|plausibility|interview`. The tab bar is plain links. Each tab body is a Jinja partial.
- **Rationale**: Matches the "no client-side framework" rule, makes tabs linkable (FR-011), keeps back/forward working, and needs no JavaScript.
- **Alternatives**: Client-side tab switching (hides URLs, needs JS state). Separate URL path per tab (more routes for no benefit).
- **Detail**: Existing POST routes (decide, shortlist, screening confirm/overturn, finding check) keep their URLs and redirect back to the page, now preserving the tab. A tab label shows the count of **open** findings (FR-018).

## R3. Resume formatter

- **Decision**: `app/resume_format.py`, pure Python, no AI. Steps: split into lines, detect section headings from a fixed alias table (summary/profile/objective, experience/employment/work history, education, skills, certifications, projects, and similar), split entries inside experience and education on date-range lines (reusing the timeline check's date parsing), keep bullets, send anything unplaced to **Other**.
- **Invariant**: every non-blank source line appears exactly once in the output. A test compares the multiset of whitespace-normalised lines before and after, across all fixture resumes. This enforces FR-005 and FR-006.
- **Rationale**: An AI rewriter could add or reword content, which the spec forbids, and would put resume text through a third party. Rules are explainable and testable.
- **Quality bar** (SC-002): at least 90 percent of a 50-resume test set get all sections right. Failures fall to **Other** with a visible "could not fully organise" note, never dropped.
- **Alternatives**: Layout-aware PDF parsing (heavier, does not help DOCX or TXT). LLM formatting (rejected above).
- **Display identity**: The recruiter already sees the candidate's name and contact details on the page, so the formatted view may show them. Masking stays a rule for scoring and AI only (Principle I).

## R4. Real progress without locking the database

- **Finding**: `fetch-email` runs `poll_mailbox()` inside the request, and `ingest_message` calls `process_application` synchronously, which is why the dashboard shows a full-screen overlay. `process_application` holds one transaction (savepoints for screening and shortlisting) and commits once at the end. On SQLite a second session that writes while the first holds a write lock waits and can fail with "database is locked".
- **Decision**: Progress is written **through the same session** that is doing the work. A helper `progress.mark(db, app, stage, state, **info)` updates `Application.pipeline` (JSON) and `process_application` commits after each stage. The helper catches and swallows its own errors (Principle IV).
- **Rationale**: One writer at a time, no lock contention, and other requests see committed progress. Partial commits are safe because each stage's output is already valid on its own (score before screening before shortlisting).
- **Alternatives**: In-memory progress dictionary (lost on restart, wrong with several server processes, and PostgreSQL deployments exist). A second database session (lock errors on SQLite).

## R5. Moving fetch to a background run

- **Decision**: New `ProcessingRun` row. `POST /recruiter/fetch-email` creates it (status `running`), schedules the work in a background task, and redirects at once to `/recruiter/runs/{id}`. The task calls `poll_mailbox(on_result=...)`; each message result and application id is appended to the run as it is handled. The page polls `GET /recruiter/runs/{id}/status` (JSON) every 1 to 2 seconds and updates stages with `static/pipeline.js`.
- **Run-level stage "Retrieve"** reports messages found and downloaded. **Per-application stages** come from `Application.pipeline`.
- **Rationale**: Survives leaving the page (FR-022d), shows exact state, and the existing outcome tally (new, duplicate, no job match, no resume, error) becomes the final summary.
- **Overlay**: The dashboard's overlay script is removed; the button becomes a normal form post that lands on the run page.
- **Concurrency**: A second fetch while one is `running` redirects to the running one (the message-id dedup already prevents double processing).
- **Stuck runs**: A run with no update for 10 minutes is reported as "stalled" in the status response (computed on read, the stored status is not changed). This covers the server restarting mid-run.
- **Careers form**: `apply` already uses a background task, so only `Application.pipeline` is needed there. The profile shows its progress strip.

## R6. Proctoring signals and where they run

- **Decision**: Monitoring runs in the candidate's browser with vanilla JavaScript (`static/proctor.js`) and reports small JSON events to the server. Signals:
  - **Window**: `visibilitychange` and `blur`/`focus` events.
  - **Paste**: `paste` event on the answer box (the text is not sent, only that a paste happened and its length).
  - **Camera and microphone**: track `ended`/`mute` events and a permission check before the first question.
  - **Faces**: a face detector sampling one frame every 2 seconds, flagging none or more than one for longer than 5 seconds (3 seconds in strict mode).
  - **Second window**: a heartbeat with a per-tab id. The server flags a second id for the same interview.
- **Face detector**: Vendor a small open face-detection model and its WebAssembly runtime under `static/vendor/face-detector/`, served from our own origin. Frames never leave the browser; only events do.
- **Snapshots** (decision D1 default): a still frame uploaded only when a face event fires, capped per interview. No continuous video.
- **Rationale**: Browser-side detection avoids streaming video to the server or a third party, which keeps privacy exposure and cost low. Vendored files work offline and need no build step.
- **Limits, stated plainly**: Browser monitoring can be defeated by a second device and gives false alarms with assistive technology. It produces signals for a person, never proof (spec FR-030).
- **Alternatives**: Server-side video analysis (heavy, high privacy cost). Third-party proctoring service (new vendor, data transfer, cost). Browser `FaceDetector` API (not available in most browsers).

## R7. Proctoring rating

- **Decision**: Pure function in `interview/proctoring.py`. Each event kind has a fixed weight (for example window leave 1, paste 2, second window 3, multiple faces 3, camera lost 1, no face 1). Technical interruptions (connection drop, device never worked) weigh 0 and are listed separately. Thresholds on the weighted total give clean / some concerns / serious concerns. The weights and thresholds live in one documented table and are shown on the recruiter's report.
- **Rationale**: Explainable and testable, matches Principle III's spirit, and keeps AI out of the integrity verdict (FR-029).

## R8. Verification questions

- **Claim selection**: Python picks up to N claims from `build_context(...)["evidence"]` (already masked, at most 6 snippets of 300 characters). A claim qualifies if it contains a specific element (a named tool, a number or a project noun). If fewer qualify than N, ask fewer and record why (FR-038, scenario 2).
- **Turn kinds**: `InterviewTurn.kind` is `skill` (default) or `verification`. Verification turns come **after** the job-skill questions, so the skill sequence and its competencies are identical for every candidate (Principle V fairness). Count per interview is copied from the job at creation, like difficulty.
- **Agents**: two new single-agent crews, same conventions as the existing four (no tools, no memory, typed output, lazy CrewAI import, stubbed `engine._run_*` in tests):
  1. **Verification writer**: input one masked claim, the role and difficulty. Output one open question that only someone who did the work answers comfortably. It never sees the job posting.
  2. **Verification assessor**: input the claim, the question and the answer. Output `consistent | partly_consistent | not_consistent | unclear` and a one-line reason.
- **Isolation**: Evaluation and Overall agents never receive verification turns. The average score, tally and readiness band are computed from `skill` turns only. The overall narrative is written from skill turns only.
- **Failure**: A failing verification step sets the turn's result to `unavailable` and the interview still completes, with a note in the report (FR-043).
- **Constitution**: Needs a MINOR amendment to Principle V, listed in plan.md.

## R9. Retention and deletion of proctoring data

- **Decision**: Retention days from `PROCTORING_RETENTION_DAYS` (default 30, per spec D5), counted from the interview's completion. There is no scheduler in the project, so provide `python -m app.interview.proctoring purge` and also run a cheap purge when a recruiter opens the dashboard. Each purge inserts one audit row per interview. Deleting a candidate deletes proctoring events and snapshot files with the application, as sessions are today.
- **Rationale**: Meets FR-032 without adding infrastructure. A cron entry can call the same command.

## R10. Candidate consent and waiver

- **Decision**: The interview intro page gets a second, separate agreement for monitoring (text and time stored on the session). Declining shows contact instructions and does not start the interview (D2 default). A recruiter can waive monitoring for one interview from the interview report before it starts, with a required reason. The waiver is audited and printed in the report (FR-034).
- **Rationale**: Consent for monitoring is different from consent to be interviewed, and a waiver covers accessibility and no-camera cases.

## R11. Per-job settings

- **Decision**: `Job.proctoring_level` (`off`, `standard`, `strict`; default `standard`) and `Job.verification_questions` (integer, default 2). Both are copied onto the interview at creation (like difficulty), so later job edits do not change a running interview. `strict` shortens the face allowance and counts window leaves more heavily. `off` skips proctoring entirely and the report says monitoring was off for this job.

## R12. Existing-data behaviour

- Applications screened before this release have no `screening_checks`, no `pipeline`. Tabs show stored findings and an "older application" note, never a false "passed".
- Interviews created before this release have no proctoring level and no verification turns. Their reports omit both sections.
