# CLAUDE.md

Guidance for Claude Code (claude.ai/code) when working in this repository.

## Overview

A small FastAPI applicant tracking system (ATS) with server-rendered Jinja2 pages:

- **Careers site (public):** candidates browse open jobs and apply with a resume.
- **Recruiter workspace (`/recruiter`, login required):** recruiters create jobs, pull resumes from the hiring mailbox, review scored candidates, decide, and run AI interviews.

Resumes are matched to the job's skills by meaning (Claude, every match proven by a quote that code verifies) and scored by fixed, explainable rules from those stored matches (specs/012). An optional AI second opinion and an AI-written review sit on top. Recruiters make decisions, except that resume integrity screening may reject a candidate automatically and automatic shortlisting may shortlist a clear-cut candidate; a recruiter can overturn either.

## Hiring workflow

This is how the product is used end to end. Each step names the code that implements it.

1. **Recruiter creates a job** at `/recruiter/jobs/new` (`POST /recruiter/jobs/save`). The job holds everything scoring needs: title, description, required, nice-to-have and knockout skills, minimum years, education level, shortlist and reject thresholds, the `use_llm` toggle, and the AI interview difficulty. Only jobs with `is_open` set receive applications.
   - **Autofill (optional, New job only):** the recruiter pastes a posting or notes and clicks **Fill the form** (`POST /recruiter/jobs/autofill`). Claude fills only the empty fields (title, location, description, skill lists, must-have keywords, minimum years, education). It never sets thresholds, toggles or interview difficulty, never saves, and the pasted text is never stored or traced. See `app/job_autofill.py` below.
   - **Skill normalisation (gate 1, specs/012):** Fill the form, Save and Re-score map the job's skills to the shared skill library (`/recruiter/skills`): composite skills with alternative names and components. The form shows them under "Skills as matched".
2. **Resumes arrive in one of three ways.** All feed the same pipeline (`pipeline.process_application`):
   - **Careers form:** the candidate applies directly to a job (`POST /jobs/{id}/apply`; consent required; deduplicated by candidate and job).
   - **Hiring mailbox:** the recruiter clicks **Fetch email resumes** on the dashboard, which opens a panel (specs/009). In it they pick one open job, or "All open jobs", and how many new applicants to bring in (1–100, default 10), then **Start fetch** (`POST /recruiter/fetch-email`, form `job`, `limit`). The command line `python -m app.email_intake poll` still fetches for all open jobs with no limit. Each email is filed under one of the **open jobs** by `app/job_match.py`, which compares the email **subject** with each job **title**:
     - Generic words are ignored ("job", "role", "application", "resume", "cv", "senior", "junior", "sr", "jr" and similar).
     - **Close matching:** short forms ("ML" = "machine learning", "engg" = "engineer", "dev" = "developer"), joined or split words ("fullstack" = "full stack") and one-letter typos in words of 5+ letters count. Fixed rules, no AI.
     - Jobs are ranked by how many title terms the subject covers (a phrase and its short form are one term), then terms covered exactly, then the oldest job. One term is enough.
     - With nothing in common the email is `no_job_match` and stays unread for a person. The resume text is never used to choose the job.
     - Subjects are matched **before** anything is downloaded. For a one-job fetch, emails for other jobs are `other_job`: not downloaded, not marked read.
     - The fetch reads unread mail newest first, a page at a time, until the count of new applications is met or 500 emails have been read. In-scope emails it read but did not handle are `left_at_limit` and stay unread.
     - The run page lists the emails for the chosen job (close matches marked "close match"), and the summary line names the job, the limit and how many emails were left unread and why.
   - **Recruiter upload (specs/010):** **Upload resumes** on the dashboard (pick an open job) or on an open job's page (job fixed). The recruiter picks a folder (sub-folders included) or files: PDF, DOCX, TXT or JPEG, at most 5 MB each and 200 per upload (hidden/system files skipped), and ticks a confirmation that they may process them (`POST /recruiter/upload-resumes`). JPEG text is read by local OCR. Each file is `new`, `duplicate`, `no_email` (skipped: every resume needs an email), `unsupported`, `too_large` or `error`; the run page lists every file. See `app/bulk_upload.py` below.
3. **Skill matching and scoring** run in the background against that job's settings (skills matched by meaning with verified quotes, relevant experience with recency, outcomes, profile signals) and store a machine suggestion (`auto_status`: shortlist, review or reject). **Integrity screening** runs right after it (see below). A serious finding rejects the application automatically, but only when the job's **Reject automatically** setting is on (off by default, specs/016); every other finding is a note for a person. **Automatic shortlisting** then runs: a clean application at or above the job's shortlist threshold is shortlisted by the system.
4. **Recruiter decides** on the candidate page `/recruiter/applications/{id}` (`POST .../decide`), which sets the human `status`.
5. **AI interview (optional):** on a candidate's page the recruiter clicks **Set up** to create an interview, then **Send invitation** (on the candidate page or the interview report). The candidate gets a private link `/interview/{token}`, agrees to a notice, and answers questions. The recruiter reads the report at `/recruiter/interviews/{id}`.
6. **Audit:** every scoring run, screening run, decision, rejection notice, finding check, resume view, fetch, invitation and deletion is written to `AuditLog`, shown at `/recruiter/audit`.
7. **Quality:** `/recruiter/quality` shows how often recruiters confirm or overturn automatic shortlists and screening rejections, and how often each AI step fails, is rate-limited or is slow (from `AICall`). Counts and rates only.

## Commands

```powershell
# Setup
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env               # then fill in keys

# Run (http://127.0.0.1:8000, recruiter area at /recruiter)
uvicorn app.main:app --reload

# Demo data: 3 jobs, about 45 candidates. Wipes jobs, candidates and uploads; keeps recruiter logins and AuditLog
# (application ids are never reused). With no login yet it makes one with a random password, printed once.
# With ATS_DEMO_MODE=1 also "Reset to demo data" on the dashboard (type RESET to confirm).
python seed.py

# Create a recruiter login
python create_recruiter.py you@yourcompany.com

# Tests (offline: LLMs, Graph and mail are stubbed, no keys needed)
pytest
pytest tests/test_scoring.py
pytest tests/test_app.py::test_name_here

# Email intake from the command line (same as the dashboard button)
python -m app.email_intake poll
python -m app.email_intake login                          # one-time device-code sign-in, delegated mode only
python -m app.email_intake send-test you@yourcompany.com  # one test email, needs Mail.Send

# Optional voice for AI interviews: separate process, needs a CUDA GPU, serves 127.0.0.1:8001
python ai_interview/mock_interviewer/model_server.py

# Evaluation bench (specs/005): calls the REAL models and costs money; not part of pytest
python -m evals run interview_grader --estimate-only   # calls and cost, no model called
python -m evals run interview_grader --sample 10       # report in evals/reports/
python -m evals run all                                # every set; stops above EVAL_SPEND_LIMIT_USD
python -m evals baseline accept <run_id>               # later runs are compared with this one
python -m evals cases check                            # validate datasets, no model calls
python -m evals run skill_matching                     # AI vs keyword skill matching: recall, invented matches, stability, fairness (specs/012)

# Skill library seed (network, ESCO API; output committed): python tools/build_skill_seed.py
python -m evals judges check                           # judge self-check on control cases

# Tracing (specs/006): local Phoenix UI at http://localhost:6006; then set ATS_TRACING_ENDPOINT in .env
docker run -d --name ats-phoenix -p 127.0.0.1:6006:6006 -e PHOENIX_ENABLE_AUTH=false arizephoenix/phoenix:latest
```

There is no build or lint step and no frontend bundler. After changing `app/static/style.css`, bump the `?v=` number in `app/templates/_head.html`, or browsers keep the old stylesheet.

## Configuration

`app/db.py` loads `.env` itself (no `python-dotenv`); real environment variables win over `.env`. `.env.example` documents every setting.

| Setting | Purpose |
|---|---|
| `DATABASE_URL` | SQLite by default (`ats.db`); `postgres://` URLs are rewritten to the `psycopg` driver |
| `ANTHROPIC_API_KEY` | Every AI step runs on Claude (specs/011): AI review, job autofill, plausibility notes, the optional per-job AI score (`use_llm`) and AI interviews. Without it AI steps are skipped and interviews cannot be set up |
| `ATS_CLAUDE_FAST_MODEL`, `ATS_CLAUDE_STRONG_MODEL`, `ATS_MODEL_<STEP>` | Model tiers (fast default `claude-haiku-5-5`: review, autofill, plausibility, AI score, interview follow-ups; strong default `claude-sonnet-5-6`: interview questions and grading) and per-step overrides. `GROQ_API_KEY`, `ATS_GROQ_MODEL` and `INTERVIEW_LLM_PROVIDER` are no longer used (startup logs a note if set) |
| `ATS_RESUME_ON_STARTUP` | `0` stops unfinished processing runs from resuming automatically at startup (default on; tests set 0) |
| `ATS_FAIRNESS_RESCORE` | `0` turns off the one-time re-score of every job after overlapping roles stopped counting (specs/013; tests set 0) |
| `ATS_MATCH_VOTES`, `ATS_MATCHING_ROLLOUT` | Skill matching (specs/012): AI matching calls per resume combined by majority vote (default 3, 1 = off); `0` turns off the one-time go-live re-score of open jobs (tests set 0) |
| `GRAPH_*`, `INTAKE_MAILBOX` | Microsoft Graph mailbox access for intake and invitations; `GRAPH_FETCH_LIMIT` (default 100, 1–500) caps how many unread messages, or latest group conversations, one fetch reads |
| `INVITE_SEND` | `1` sends every candidate email (interview invitations and rejection notices) through Graph; otherwise they are written to `outbox/` |
| `SECRET_KEY` | Signs login sessions (`app/session_key.py`). 32+ random characters; the app refuses to start without it when `PUBLIC_BASE_URL` is not local. On a local address a random key is generated into `.session_key` |
| `ATS_DEMO_MODE` | `1` shows and allows "Reset to demo data" (default off, route returns 404) |
| `PUBLIC_BASE_URL` | Base of the interview link in invitation emails; a non-local address also makes a strong `SECRET_KEY` mandatory |
| `MODEL_SERVER_URL` | Speech server for interview voice (default `http://127.0.0.1:8001`) |
| `ATS_TRACING_ENDPOINT`, `ATS_TRACING_CONTENT`, `ATS_TRACING_SERVICE` | Tracing: OTLP/HTTP URL of the viewer (off when unset; Phoenix `http://localhost:6006/v1/traces`, Jaeger `http://localhost:4318/v1/traces`), opt-in masked prompt/response recording, service and Phoenix project name (default `ats`) |
| `ATS_PHOENIX_URL`, `PHOENIX_API_KEY` | Phoenix's own screens (specs/007): eval datasets/experiments and trace annotations; off when unset. API key only if Phoenix login is on |
| `EVAL_SPEND_LIMIT_USD`, `EVAL_CONCURRENCY`, `EVAL_JUDGE_MODEL` | Evaluation bench: spend limit per run (default 5), parallel AI calls (default 3), judge model |

## Architecture


### Tracing (`app/tracing.py`, specs/006)

- The only module that imports OpenTelemetry (a test enforces it). Span and `gen_ai.*` attribute names live there, so renames are one-file edits.
- Traces: one per processed application (`ats.process_application` with `ats.stage.*`, `ats.check.*` and AI spans), per interview step (`ats.interview.*`) and per evaluation case (`ats.eval.case`, labelled with set, case id, run id and result).
- Off unless `ATS_TRACING_ENDPOINT` is set. Background batch export: a down viewer drops traces and never slows or changes the pipeline. `ai_calls.record()` feeds both the Quality page and the span outcome. Content only with `ATS_TRACING_CONTENT=1`, masked text only.

### Phoenix screens (`app/phoenix_ui.py`, specs/007)

- The only module that imports `phoenix.client`; optional and Phoenix-specific (tracing stays neutral in `app/tracing.py`). Off unless `ATS_PHOENIX_URL` is set; failures are reported, never raised.
- **Datasets/Experiments**: each eval set and dataset version is a dataset `ats-eval-<set>-v<version>`; each bench run is an experiment named by its run id, one row per case (result, reason, per-case metrics, link to the case trace). The report prints the experiment link.
- **Annotations**: "eval result" on each eval case trace; "recruiter decision" (HUMAN, confirmed/overturned, kind, new status; no names or notes) on an application's latest trace when a recruiter confirms or overturns an automatic shortlist or rejection. `Application.trace_id`/`trace_span_id` hold that trace.
- **Sessions/Projects**: `session.id` groups traces per application and per interview; the bench traces go to project `ats-evals`, the app to `ats`.

### Evaluation bench (`evals/`)

See `evals/CLAUDE.md` (loads when working in that folder).

### Claude client (`app/claude_client.py`, specs/011)

- The only module that imports `anthropic`. `text()`, `structured()` (`messages.parse` with a Pydantic model, one retry when the schema is not met) and `astructured()`. Any failure raises `ClaudeError` with a Quality page outcome (`skipped`, `rate_limited`, `unreadable`, `failed`); callers keep their fail-silent results.
- Fast tier (Haiku) with effort `low`, strong tier (Sonnet) with effort `medium` and server-side refusal fallback. No `temperature` (rejected; thinking is always on). The SDK retries 429/5xx.
- Callers open the `ai_span` and pass it as `span=`; usage and model go on it, content only with `ATS_TRACING_CONTENT=1` and never for autofill. Tests use the `fake_claude` fixture (`tests/conftest.py`).

### Skill library and matching (`app/skill_library.py`, `app/skill_matching.py`, specs/012)

- **Two levels only** (specs/013): an entry is a family (has parts) or one single skill; a part is never a family (`check_two_levels`, used by edit, merge, the job form and the seed build; refusals audited `skill_change_refused`). Gate 1 adds an unknown skill with no parts. `job_composites` narrows a family whose parts the job lists separately (undo: `Job.whole_skills`), and one resume line counts for one skill. `/recruiter/skills/cleanup` proposes fixes for older entries; nothing changes until approved.
- **Library**: table `composite_skills` (key, name, alternative names, components, source `seed|job|recruiter`, ESCO URI, reviewed). Seeded from `app/data/skill_seed.json` (built by `tools/build_skill_seed.py` from ESCO plus our aliases; ESCO lacks vendor products such as Salesforce). Jobs store library keys in `required_skills`, `nice_skills`, `knockouts`. Page `/recruiter/skills`: search, edit, merge, remove (audited).
- **Gate 1** `skill_library.normalize`: code lookup first; one Claude call (step `skill_normalize`) only for unknown names, which become new single skills (`reviewed=False`). AI failure keeps names as typed.
- **Gate 2** `skill_matching.match_application`: one Claude call (step `skill_match`) on the whole masked resume returns per job skill `direct|components|inferred|none` with quotes, dated roles and the skills each shows, outcomes and stuffing/incoherence signals. Code verifies every quote (lower-cased, punctuation folded, at least 3 words or 12 chars) and discards unverified ones; months per skill from dated roles with recency (full to 2 years, then -10%/year, floor 50%). Stored as `Application.match_data`. AI failure: `keyword_match` (method `keyword`); a skill the AI leaves out is matched by keywords.
- **Score** `scoring.score_from_matches` (deterministic from stored matches): required 50, nice-to-have 10, relevant experience 20, education 10, outcomes 10 (5 per verified outcome), minus up to 10 (signal severity, verified only); inferred matches half credit; keyword fallback rescales the 90 assessed points to 100. `rule_score` stays for comparison.
- **Past applicants**: the recruiter job page lists applicants to other jobs who ticked "consider me for other roles" on the careers form and whose stored AI matches cover the job (`past_applicants_who_fit`); recruiters can withdraw that consent (audited).
- **Fairness re-score** (specs/013): once (`fairness_rescore`), every application of every job is re-scored at startup so overlap-only rejections are withdrawn; `ATS_FAIRNESS_RESCORE=0` turns it off (tests set 0).
- **Go-live**: once (`matching_rollout_rescore`), open jobs are normalised, re-scored and flagged `threshold_review_due` until saved.

### Scoring pipeline

Kept separate from the web layer so the careers form and email intake share it. `process_application(app_id)` runs as a background task. Since specs/011 it runs a checkpointed LangGraph graph (`app/orchestration/processing.py`): `read -> scoring -> screening -> decisions -> review -> finish`, each node with its own DB session, same stages and writes as before.

- **Checkpoints** (`app/orchestration/checkpoints.py`): LangGraph's SqliteSaver or PostgresSaver on the app database (tables created when the saver is first built), thread `application-<id>`, written synchronously after each node, masked text and step results only, deleted when the run finishes, on re-score and with the candidate.
- **Resume**: a stopped run leaves `Application.processing_state="running"`. `resume_application()` continues from the first unfinished node (finished nodes never re-run); at startup `resume_unfinished()` drops orphan checkpoints and resumes runs one at a time; the candidate page offers **Resume processing** (`POST /recruiter/applications/{id}/resume-processing`). An unreadable or missing checkpoint restarts from `read`. One run per application at a time (`app/orchestration/__init__.py`, single worker). Audited as `processing_resumed` (`auto` or recruiter, and the node) and `processing_restarted`.
- `tests/processing_snapshot.py` and `tests/data/processing_baseline.json` prove the graph gives the same outcomes as the old sequential pipeline on the demo data.

1. `parser.extract_text` reads PDF, DOCX or TXT. `parse_resume` finds years of experience and education. `mask_identity` removes name (whole words only; any part inside profile links), email, phone (never year ranges) and demographic details. `candidate_name` finds the name on uploaded and emailed resumes, skipping headings, roles and skills. Only masked text reaches scoring and any AI.
2. Graph node `matching` runs gate 2 (above); node `scoring` calls `scoring.score_from_matches` on the stored matches. A missed must-have routes to review. `decide` maps the score to shortlist, review or reject using the job's thresholds.
3. `llm.llm_score` (Claude, per-job `use_llm`) is averaged in when available; it returns `None` on any failure.
4. `review.generate_review` (Claude) writes the narrative, after screening and automatic decisions; it returns `""` on any failure.
5. Near-empty extracted text (`MIN_WORDS`) goes to review, not a low score.

### Email intake

- `graph_client.py` holds every live Graph call. It supports app-only auth (default) or delegated device-code auth, and returns plain dicts.
- `ingest_message()` works on those dicts plus downloaded attachments, so it is unit-tested offline (`tests/test_email_intake.py`). `poll_mailbox()` is the only function that talks to Graph.
- Outcomes per message: `ingested`, `no_resume`, `no_job_match`, `duplicate`, `already_seen`, `error`, plus `other_job` and `left_at_limit` (specs/009, both left unread). Emailing a resume counts as implied consent.
- `graph_client.iter_unread_pages(max_items)` reads unread mail lazily, one page of 50 at a time. `poll_mailbox(job_id, limit, scan, summary)` uses it; tests stub it (and `tests/conftest.py` clears the Graph settings so an unstubbed call can never reach the real mailbox).
- `GRAPH_MAILBOX_TYPE=mailbox` (default) reads `/users/{mailbox}/mailFolders/...`. `group` is for a Microsoft 365 Group inbox:
  - It reads `/groups/{id}/threads?$expand=posts` and needs delegated `Group.Read.All`.
  - Posts have no read flag, so `mark_read()` does nothing and repeat fetches are prevented only by the `source_message_id` dedup.
  - Post ids are `"{thread_id}:{post_id}"`.
- The dashboard panel starts a tracked background run (`app/runs.py`) and redirects to `/recruiter/runs/{id}`. A bad job or count redirects to `/recruiter?fetch_error=<no_open_jobs|job_closed|bad_limit>` before the mailbox is touched, and is not audited.
- Audit: `run_started` (`mailbox job=<id|all> limit=<n>`), `email_fetched` (counts, `other_job`, `left_at_limit`, `scanned`, `ceiling_hit`) and `ingested` (with `match=exact|close`).

### Resume integrity screening (`app/screening/`)

See `app/screening/CLAUDE.md` (loads when working in that folder).

### Job form autofill (`app/job_autofill.py`, specs/008)

- Thin module around one Claude call (`claude_client.structured`, fast tier, `record_content=False` so the pasted text is never traced). `extract_job_fields()` never raises; `clean_fields()` and `merge()` are pure and unit-tested.
- The route re-renders `job_form.html` from a values dict `v` (`_job_form_values()` in `main.py`, also used by New and Edit). AI-filled fields show an "AI" chip. Fewer than 30 words makes no AI call; text over 20,000 characters is cut.
- Audited as `job_autofill` (outcome and filled field names, never the text); AI step `job_autofill` on the Quality page.

### Recruiter upload (`app/bulk_upload.py`, `app/ocr.py`, specs/010)

- The route checks everything before storing (open job, 1–200 non-hidden files, confirmation); a refusal redirects with `upload_error=<no_open_jobs|job_closed|no_files|too_many|no_confirm>` (to `/recruiter` or, with `back=job`, the job page) and is not audited.
- `sort_files()` drops hidden files and sets `unsupported` / `too_large` / `error` (empty) without storing; `stage()` writes the rest to `uploads/` in the request (the browser upload ends with it). `runs.start_upload()` creates a `ProcessingRun(kind="upload")`; `runs.run_upload()` calls `ingest_file()` per file in the background.
- `ingest_file()` reads the text locally (`parser.extract_text`), takes the first email (lower-cased), reuses a candidate by email or creates one (`consent_basis="recruiter_upload"`), refuses a second application for the same job (`duplicate`), sets `Application.uploaded_by`, and calls `process_application`. Files ending as `duplicate`, `no_email` or `error` are deleted at once. One failing file never stops the run.
- Uploads and mailbox fetches never block each other: `runs.current_run()` looks at mailbox runs only. SQLite waits up to 30 s for the writer (`app/db.py`).
- `app/ocr.py` is the only module that imports the OCR engine (RapidOCR, local, bundled models, lazy, cached per file). `parser.extract_text` and `screening.document.inspect` read `.jpg/.jpeg` through it (no hidden-text findings for images). Failure or a missing engine raises `OcrError` → that file is `error` "Could not read text from the image". Tests stub `ocr.image_text`. JPEG is accepted by uploads only.
- Audit: `run_started` (`upload job=<id> files=<n>`), `ingested` (`job=<id> source=upload`), `upload_finished` (counts), `upload_failed`. No file names, emails or text.
- Never emails the candidate. The candidate page shows "Uploaded by recruiter: <login>" and shows JPEGs as an image.

### Automatic shortlisting (`app/shortlisting.py`)

Runs in `pipeline.process_application` after screening, in a savepoint, so a failure audits `shortlist_error` and never blocks scoring.

- **Rule:** shortlist when `auto_status == "shortlist"` (the existing `decide()` result: score at or above the job's shortlist threshold, no knockout missed), the text has at least `MIN_WORDS` words, the application has no `ScreeningFinding` of any kind (factual or AI note), `Job.auto_shortlist` is on, and no person has decided it or overturned it. Rejection wins because screening runs first and a rejected application is no longer `new`.
- **State:** `decision_source="shortlist"` and `Application.shortlist_state` of `auto`, `confirmed`, `overturned` or `withdrawn`. Audited as `auto_shortlisted` (score and threshold), `shortlist_confirmed`, `shortlist_overturned`, `shortlist_withdrawn`.
- **Recruiter:** the candidate page shows a banner with Confirm and Overturn (`POST .../shortlist/confirm` and `.../shortlist/overturn`; the main decide form does the same). Confirming sets `decided_by_human`, so the system never touches it again. Overturning sets `shortlist_locked`, so it is never shortlisted again.
- **Withdrawal:** an unconfirmed automatic shortlist that stops qualifying on a re-score (higher threshold, new finding, setting off) returns to undecided. Applications scored before this feature are shortlisted only when their job is next re-scored.
- **Tab:** `/recruiter/shortlisted` lists every shortlisted application with a source label and job and "system, not yet confirmed" filters; the dashboard shows the count.
- **Never emails or invites the candidate.** Interview invitations stay manual.

### Recruiter screens (`app/candidate_view.py`, specs/014)

- Pure view models over stored data: no writes, no AI, nothing changes a score or status. Resume-derived text it returns is masked.
- **Candidate list** (`/recruiter/jobs/{id}`): GET filters `sort` (score: `desc`, `asc`), `exp` (experience between equal scores: `most`, `least`), `min_score`, `max_score`, `skill` (repeat, ticked in a native dropdown), `match=any|all`, kept across status tabs. "Has the skill" is the score's own credit rule (inferred counts). Bad values are ignored; applications lacking a needed figure are hidden and counted.
- **Candidate page**: the decision panel holds the current decision and every way to make, confirm or overturn it; Overview leads with score, required skills, years and open items; the score detail is collapsed. The Timeline tab always lists dated roles (read from the resume by the screening role reader, plus stored `match_data` roles), with gaps over 3 months and overlaps as a neutral note. The Skill history tab always lists every job skill. Findings sit on their role or skill (`application/_macros.html`).
- **Fill the form** shows a spinner and blocks a second submit (inline script in `job_form.html`).

### Look and layout (specs/015)

- One light look on every screen. `design-system/ats/MASTER.md` is the design guide (UI UX Pro Max; orange accent and IBM Plex Sans are the owner's choices). Do not regenerate it with `--force`.
- All colours, sizes and fonts are tokens at the top of `app/static/style.css`; templates use no raw colours and no inline styles except `--…` data values.
- Shared pieces: `templates/_ui.html` (status, suggestion, avatar, score, empty), `_nav.html` (workspace menu), `application/_decision.html` (the candidate page's decision panel: right column, above the tabs on narrow screens).
- On touch and narrow screens every standalone control is at least 44px high; the page never scrolls sideways (wide tables scroll in `.tbl-wrap`).
- `tests/test_design.py` checks that forms, links and fields match `tests/data/ui_baseline.json`, locked notice texts, contrast, and that nothing of the old dark look is left. Change the baseline only for an intended change of actions.

### AI interviews (`app/interview/`)

See `app/interview/CLAUDE.md` (loads when working in that folder).

### Data model (`app/models.py`)

- **`Recruiter`:** `session_version` is stored in the login cookie; `current_user` checks that the login exists and the version matches, so deleting a recruiter or resetting the password (`create_recruiter.py`) ends their sessions.
- **`Job`:** all scoring configuration, with skill lists stored as JSON, plus `interview_difficulty` for AI interviews. `auto_reject` (default off) allows integrity screening to reject for this job (specs/016).
- **`Candidate`:** `consent_basis` is `careers_form`, `email_implied` or `recruiter_upload` (empty for older rows); a reused candidate keeps the basis it was created with. `consider_other_roles` (+ `_at`): optional careers-form consent to be considered for other roles (specs/012); the latest application decides.
- **`CompositeSkill`:** the shared skill library (specs/012).
- **`Application`:** `auto_status` is the machine suggestion and `status` is the decision, kept separate on purpose. Email intake sets `job_match` (`exact` or `close`) and `match_subject`; the candidate page shows "Matched by close subject" for close matches. A recruiter upload sets `uploaded_by`. `processing_state` (`""`, `running`, `done`) tracks the processing run (specs/011). `match_data` holds the stored skill matches, roles, outcomes and signals (specs/012; `None` = scored before it). `Job.threshold_review_due` shows the threshold-review notice after go-live. `status` is set by a recruiter, by integrity screening when it rejects automatically, or by automatic shortlisting when it shortlists (each recorded as automated, overturnable by a recruiter).
- **`InterviewSession` / `InterviewTurn`:** interview state; deleted along with their application.
- **`AuditLog`:** append-only.
- **`AICall`:** one AI call (step, outcome, duration); no prompt or resume text. Pruned after 180 days at startup. Written only by `ai_calls.record()`.

There is no migrations framework. `_ensure_schema` in `main.py` runs best-effort `ALTER TABLE ... ADD COLUMN` on startup, so add a line there for every new column.

## Invariants

- Scoring and every AI call see only `mask_identity()` text, never raw resumes. A skill match counts only with a quote code finds in that text; the score is computed by fixed rules from the stored matches (constitution 3.3.0). Uploaded JPEGs are read by local OCR only; the image never goes to an AI or outside service.
- Every route into scoring (careers form, hiring mailbox, recruiter upload) goes through `pipeline.process_application`. A recruiter upload needs the recruiter's confirmation, recorded as the candidate's consent basis.
- `llm_score()` and `generate_review()` fail silently (`None` / `""`); a third-party outage must never block scoring.
- `auto_status` and `status` stay separate. Only two automated processes may set `status`: resume integrity screening, only to `rejected`, only from a serious finding (`screening.base.is_serious`; never from a note to check or an AI plausibility note) and only when the job's `auto_reject` is on; and automatic shortlisting, only to `shortlisted`, when the score is at or above the job's shortlist threshold with no missed knockout, no near-empty text and no integrity finding of any kind, and the job's setting is on. Integrity rejection wins. Every automated decision is marked as automated, audited, shown to the recruiter, and can be overturned by a recruiter, after which the system never makes it again. A person's decision or a confirmed automated decision is never changed by the system. An automatic shortlist never emails or invites the candidate.
- A knockout miss or near-empty resume goes to review, never to reject, except that integrity screening's hidden-text finding still rejects a near-empty resume when the job's `auto_reject` is on.
- Interview grading (Evaluation, Overall) stays resume-blind. Only the verification assessment step may see resume text (one masked snippet per question), and it never changes a grade.
- Interview difficulty comes from the job, not the interview form, so candidates for one job share a tier.
- `ats.db`, `uploads/`, `outbox/`, `.env`, `.session_key` and `.graph_token_cache.json` hold personal data or secrets and stay out of version control.

## Feature workflow

Every new feature or behaviour change goes through one OpenSpec change by invoking the `build-feature` skill (`.claude/skills/build-feature/`), never `openspec-propose` or `openspec-apply-change` directly. The cycle runs brief, clarify, propose, owner review, analyze, apply, test, converge, docs, then archive, with gates between phases. Project rules live in `openspec/config.yaml`, current behaviour in `openspec/specs/`, open changes in `openspec/changes/`. `specs/NNN-name/` is read-only history from Spec Kit: never edit or convert it. Typo fixes, refactors with no behaviour change, dependency bumps and bug fixes that restore already-specified behaviour are exempt.

## Conventions

- Keep live network calls (Graph, LLMs, speech server) behind thin modules so tests can stub them; new tests must run offline. Only `app/claude_client.py` imports `anthropic`; LangGraph is imported only in `app/orchestration/` and `app/interview/graph.py`.
- Only `app/tracing.py` imports OpenTelemetry; other code calls its functions.
- Record user-visible actions with `audit()`.
- Pages are server-rendered Jinja2 using the shared stylesheet; there is no client-side framework.
