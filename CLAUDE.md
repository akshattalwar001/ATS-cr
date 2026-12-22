# CLAUDE.md

Guidance for Claude Code (claude.ai/code) when working in this repository.

## Overview

A small FastAPI applicant tracking system (ATS) with server-rendered Jinja2 pages:

- **Careers site (public):** candidates browse open jobs and apply with a resume.
- **Recruiter workspace (`/recruiter`, login required):** recruiters create jobs, pull resumes from the hiring mailbox, review scored candidates, decide, and run AI interviews.

Resumes are scored by fixed, explainable rules against the job the recruiter defined. An optional AI second opinion and an AI-written review sit on top. Recruiters make decisions, except that resume integrity screening may reject a candidate automatically and automatic shortlisting may shortlist a clear-cut candidate; a recruiter can overturn either.

## Hiring workflow

This is how the product is used end to end. Each step names the code that implements it.

1. **Recruiter creates a job** at `/recruiter/jobs/new` (`POST /recruiter/jobs/save`). The job holds everything scoring needs: title, description, required, nice-to-have and knockout skills, minimum years, education level, shortlist and reject thresholds, the `use_llm` toggle, and the AI interview difficulty. Only jobs with `is_open` set receive applications.
2. **Resumes arrive in one of two ways.** Both feed the same pipeline (`pipeline.process_application`):
   - **Careers form:** the candidate applies directly to a job (`POST /jobs/{id}/apply`; consent required; deduplicated by candidate and job).
   - **Hiring mailbox:** the recruiter clicks **Fetch email resumes** on the dashboard (`POST /recruiter/fetch-email`), or runs `python -m app.email_intake poll`. Each email is filed under one of the recruiter's **open jobs** by `match_job`, which compares the words of the email **subject** with each job **title**:
     - Generic words are ignored ("job", "role", "application", "resume", "cv", "senior", "junior" and similar).
     - The job sharing the most words wins, and one shared word is enough.
     - With no shared word the email is `no_job_match` and stays unread for a person.
     - The resume text is not used to choose the job.
     - The dashboard shows a one-line tally of the result (new, duplicate, no job match, no resume).
3. **Scoring** runs in the background against that job's settings and stores a machine suggestion (`auto_status`: shortlist, review or reject). **Integrity screening** runs right after it (see below). One factual finding rejects the application automatically. **Automatic shortlisting** then runs: a clean application at or above the job's shortlist threshold is shortlisted by the system.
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

# Demo data: 3 jobs, about 45 candidates, login recruiter@example.com / recruiter123.
# Wipes the database. Also available as "Reset to demo data" on the dashboard (type RESET to confirm).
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
python -m evals judges check                           # judge self-check on control cases
```

There is no build or lint step and no frontend bundler. After changing `app/static/style.css`, bump the `?v=` number in `app/templates/_head.html`, or browsers keep the old stylesheet.

## Configuration

`app/db.py` loads `.env` itself (no `python-dotenv`); real environment variables win over `.env`. `.env.example` documents every setting.

| Setting | Purpose |
|---|---|
| `DATABASE_URL` | SQLite by default (`ats.db`); `postgres://` URLs are rewritten to the `psycopg` driver |
| `GROQ_API_KEY`, `ATS_GROQ_MODEL` | AI resume review, and the interview agents by default |
| `ANTHROPIC_API_KEY` | Optional LLM score per job (`use_llm`); interview agents when `INTERVIEW_LLM_PROVIDER=claude` |
| `GRAPH_*`, `INTAKE_MAILBOX` | Microsoft Graph mailbox access for intake and invitations; `GRAPH_FETCH_LIMIT` (default 100, 1–500) caps how many unread messages, or latest group conversations, one fetch reads |
| `INVITE_SEND` | `1` sends every candidate email (interview invitations and rejection notices) through Graph; otherwise they are written to `outbox/` |
| `PUBLIC_BASE_URL` | Base of the interview link in invitation emails |
| `MODEL_SERVER_URL` | Speech server for interview voice (default `http://127.0.0.1:8001`) |
| `EVAL_SPEND_LIMIT_USD`, `EVAL_CONCURRENCY`, `EVAL_JUDGE_MODEL` | Evaluation bench: spend limit per run (default 5), parallel AI calls (default 3), judge model |

## Architecture

```
app/
  main.py            Public and recruiter routes, login, job CRUD, fetch-email, seed-demo, startup migrations
  web.py             Shared: templates, current_user / NeedLogin, audit()
  models.py          SQLAlchemy 2.0 models
  db.py              Engine, session, .env loading
  parser.py          Text extraction, resume signals, mask_identity()
  scoring.py         rule_score(), decide()
  llm.py             Optional Anthropic second-opinion score
  review.py          Groq narrative review
  pipeline.py        process_application(): the one entry point for scoring
  email_intake.py    match_job(), ingest_message(), poll_mailbox(), CLI
  mailer.py          deliver(): the one way candidate emails are sent or written to outbox/
  screening/         Resume integrity screening (see below)
  shortlisting.py    Automatic shortlisting: qualifies(), apply(), confirm(), overturn()
  graph_client.py    All live Microsoft Graph / MSAL calls
  ai_calls.py        record(): one AICall row per AI call (outcome and duration, never text); never raises
  quality.py         Data for /recruiter/quality
  interview/         AI interviews (see below)
  templates/, static/
ai_interview/        Docs, ADRs and the voice server from the original standalone app
evals/               Evaluation bench (spec 005): datasets/, sets/, judges/, controls/, baselines/, reports/ (git-ignored)
tests/
```

### Evaluation bench (`evals/`)

- Run on demand with `python -m evals`; `pytest.ini` collects only `tests/`, so the offline suite never calls a model. The harness's own logic is tested offline in `tests/test_evals_*.py`.
- `evals.isolation.isolate()` points `DATABASE_URL` and `UPLOAD_DIR` at a temporary folder before `app` is imported, so a run never touches `ats.db`. Sets that need the pipeline call `pipeline.process_application` there.
- Datasets are synthetic only. The loader refuses real-looking emails (anything but example.com/.org/.net or .test) and phone numbers outside 555-0100–0199. Every case has an expected outcome known from how it was built (`source: "construction"`) and a `basis`. There is no human labelling yet.
- Sets call the product's own functions with the same masking: Evaluation/Preparation/Follow-up/Overall agents, `generate_review`, `llm_score`, `process_application`. Interview grading stays resume-blind.
- AI judges (`evals/judges/*.md`) are unverified: their metrics are shown but never decide pass or fail. `judges check` measures control-case accuracy, repeat consistency and flip rate.
- Each report records models, prompt fingerprints (hash of the prompt-building function) and dataset versions, and compares every metric with the accepted baseline.
- Rebuild a dataset with its `build.py` (for example `python evals/datasets/interview_grader/build.py`).

### Scoring pipeline

Kept separate from the web layer so the careers form and email intake share it. `process_application(app_id)` runs as a background task and opens its own DB session.

1. `parser.extract_text` reads PDF, DOCX or TXT. `parse_resume` finds skills (`SKILL_ALIASES`), years of experience and education. `mask_identity` removes name, email, phone and demographic details. Only masked text reaches scoring and any AI.
2. `scoring.rule_score` gives a deterministic 0–100 score: required skills 55, nice-to-have 15, experience 20, education 10. A missed knockout keyword routes to review. `decide` maps the score to shortlist, review or reject using the job's thresholds.
3. `llm.llm_score` (Anthropic, per-job `use_llm`) is averaged in when available; it returns `None` on any failure.
4. `review.generate_review` (Groq) writes the narrative; it returns `""` on any failure and retries 429/5xx, honouring `Retry-After`.
5. Near-empty extracted text (`MIN_WORDS`) goes to review, not a low score.

### Email intake

- `graph_client.py` holds every live Graph call. It supports app-only auth (default) or delegated device-code auth, and returns plain dicts.
- `ingest_message()` works on those dicts plus downloaded attachments, so it is unit-tested offline (`tests/test_email_intake.py`). `poll_mailbox()` is the only function that talks to Graph.
- Outcomes per message: `ingested`, `no_resume`, `no_job_match`, `duplicate`, `already_seen`, `error`. Emailing a resume counts as implied consent.
- `GRAPH_MAILBOX_TYPE=mailbox` (default) reads `/users/{mailbox}/mailFolders/...`. `group` is for a Microsoft 365 Group inbox:
  - It reads `/groups/{id}/threads?$expand=posts` and needs delegated `Group.Read.All`.
  - Posts have no read flag, so `mark_read()` does nothing and repeat fetches are prevented only by the `source_message_id` dedup.
  - Post ids are `"{thread_id}:{post_id}"`.
- The dashboard button calls `poll_mailbox()` in the request and redirects back with `?fetched=<summary>`.

### Resume integrity screening (`app/screening/`)

Runs inside `pipeline.process_application` after scoring, in a savepoint, so a failure sets `screening_status="error"` and never blocks the score.

- **Factual checks** (any one rejects automatically): `timeline` (overlapping full-time roles, title regressions and jumps), `skill_history` (years claimed with a tool older than that, or total years above the dated span), `document` (hidden text in PDF/DOCX: white, tiny or off-page), `duplicates` (near-identical wording to another person's application, or a phone or email shared by different people).
- **Plausibility notes** (`plausibility.py`, Groq, masked text only) are `factual=False`. They are prompts for a person and never reject. When Groq is down the run is `partial`.
- `extract_text` returns only the visible text of a PDF or DOCX, so hidden keywords never reach scoring.
- **Rejection rule** (`apply_rejection_rule` in `__init__.py`): skipped when a person already decided, when the application is `screening_locked` (a recruiter overturned it), or when the text is near-empty (unless the finding is hidden text). Otherwise it sets `status="rejected"`, `decision_source="screening"`, `rejection_state="awaiting_confirmation"` and audits `screening_rejected`. A duplicate or shared-contact match also rejects the other application (a mirror finding). A rescore that removes the basis withdraws an unconfirmed rejection.
- **Recruiter review:** the candidate page shows an automated-rejection banner and an "Items to verify" panel. `POST .../screening/confirm` emails the candidate the notice (through `mailer.deliver`; it names automated screening and how to ask for review, and never findings or scores). `.../resend-notice` retries a failed send. `.../screening/overturn` sets a status of new, hold or shortlisted and locks screening. `POST /recruiter/findings/{id}/check` marks an item checked. `/recruiter/screening` lists rejections awaiting confirmation.
- Findings are deleted with their application. Candidates never see findings.

### Automatic shortlisting (`app/shortlisting.py`)

Runs in `pipeline.process_application` after screening, in a savepoint, so a failure audits `shortlist_error` and never blocks scoring.

- **Rule:** shortlist when `auto_status == "shortlist"` (the existing `decide()` result: score at or above the job's shortlist threshold, no knockout missed), the text has at least `MIN_WORDS` words, the application has no `ScreeningFinding` of any kind (factual or AI note), `Job.auto_shortlist` is on, and no person has decided it or overturned it. Rejection wins because screening runs first and a rejected application is no longer `new`.
- **State:** `decision_source="shortlist"` and `Application.shortlist_state` of `auto`, `confirmed`, `overturned` or `withdrawn`. Audited as `auto_shortlisted` (score and threshold), `shortlist_confirmed`, `shortlist_overturned`, `shortlist_withdrawn`.
- **Recruiter:** the candidate page shows a banner with Confirm and Overturn (`POST .../shortlist/confirm` and `.../shortlist/overturn`; the main decide form does the same). Confirming sets `decided_by_human`, so the system never touches it again. Overturning sets `shortlist_locked`, so it is never shortlisted again.
- **Withdrawal:** an unconfirmed automatic shortlist that stops qualifying on a re-score (higher threshold, new finding, setting off) returns to undecided. Applications scored before this feature are shortlisted only when their job is next re-scored.
- **Tab:** `/recruiter/shortlisted` lists every shortlisted application with a source label and job and "system, not yet confirmed" filters; the dashboard shows the count.
- **Never emails or invites the candidate.** Interview invitations stay manual.

### AI interviews (`app/interview/`)

- **Setup:** a recruiter creates an interview from a job, taken from the linked application or chosen with `job_id`. An interview without a job is rejected with 400.
- **`routes.py`:**
  - Candidate routes: `/interview/{token}` plus `begin`, `answer`, `finish`, `retry`, `status`, `question.wav` and `transcribe`. `begin` starts only when the `agree` box is posted.
  - Recruiter routes: `/recruiter/interviews*`.
  - Candidates never see scores, verdicts or reference answers.
- **`engine.py`:** one background step per request (`prepare`, then `evaluate` per answer, then `summarize`), persisted to `InterviewSession` and `InterviewTurn`.
  - `prefetch_next` writes the next question while the candidate is still answering.
  - A failing step sets `status="error"` and `error_step`, and `/retry` re-runs only that step.
  - If only the summary fails, the interview still completes.
- **`agents/`:** four single-agent CrewAI crews, each with no tools, no memory and a typed output. They run on Groq by default (`INTERVIEW_LLM_PROVIDER=claude` switches to Anthropic). CrewAI is imported lazily so tests can stub `engine._run_*`.
  - **Preparation:** question 1, its reference answer, and a posting-only summary (`research_notes`).
  - **Follow-up:** each next question, from the previous question. It never sees answers.
  - **Evaluation:** marks 3–6 criteria met or not met. Score and verdict are computed in Python.
  - **Overall:** writes the report text. The tally, average and readiness band are computed in Python.
- **Question sources:** only the job posting and, when personalised, masked resume snippets; there are no web lookups. The posting decides what is tested; the resume sets the scenario. Evaluation and Overall never receive the posting or any resume text. A verification assessment step (planned) may receive one masked snippet plus the answer to the question written from it, never the posting, and never affects a score, verdict, tally or readiness band; its output is for recruiters only.
- **Difficulty:** set per job (`Job.interview_difficulty`, default `medium`) and copied onto the interview when it is created. `interview_create` ignores any posted `difficulty`, so every candidate for a job gets the same tier. The tier's fixed `DIFFICULTY_RUBRIC` text goes to Preparation, Follow-up and Evaluation.
- **`candidate_context.py`:**
  - `build_context` returns up to 6 masked snippets of at most 300 characters each. Sensitive sections and bare skills lines are dropped.
  - `plan_competencies` assigns each question a skill in a fixed order.
- **`notice.py`:** the notice the candidate must agree to. The text and the time of agreement are stored (`consent_notice`, `consented_at`). The wording is a draft pending data-protection review.
- **`invite.py`:** emails the candidate their link and the notice (sending goes through `app/mailer.py`).
  - It works only for a shortlisted candidate with an email address, before the interview starts, and never includes scores or resume text.
  - It is triggered from the candidate page or the report (`POST /recruiter/interviews/{id}/invite`; `next=application` returns to the candidate page).
  - It sends through `graph_client.send_mail` (delegated, `Mail.Send`) when `INVITE_SEND=1`, and otherwise writes to `outbox/`.
  - The result is stored as `invited_at`, `invited_to` and `invite_mode`.
- **`voice.py`:** client for the optional speech server. Voice controls appear only when its `/health` answers.
- **Status updates:** pages poll `/interview/{token}/status` and reload when the step changes.

### Data model (`app/models.py`)

- **`Recruiter`**
- **`Job`:** all scoring configuration, with skill lists stored as JSON, plus `interview_difficulty` for AI interviews.
- **`Candidate`**
- **`Application`:** `auto_status` is the machine suggestion and `status` is the decision, kept separate on purpose. `status` is set by a recruiter, by integrity screening when it rejects automatically, or by automatic shortlisting when it shortlists (each recorded as automated, overturnable by a recruiter).
- **`InterviewSession` / `InterviewTurn`:** interview state; deleted along with their application.
- **`AuditLog`:** append-only.
- **`AICall`:** one AI call (step, outcome, duration); no prompt or resume text. Pruned after 180 days at startup. Written only by `ai_calls.record()`.

There is no migrations framework. `_ensure_schema` in `main.py` runs best-effort `ALTER TABLE ... ADD COLUMN` on startup, so add a line there for every new column.

## Invariants

- Scoring and every AI call see only `mask_identity()` text, never raw resumes.
- `llm_score()` and `generate_review()` fail silently (`None` / `""`); a third-party outage must never block scoring.
- `auto_status` and `status` stay separate. Only two automated processes may set `status`: resume integrity screening, only to `rejected`, from factual findings (never from an AI plausibility note alone); and automatic shortlisting, only to `shortlisted`, when the score is at or above the job's shortlist threshold with no missed knockout, no near-empty text and no integrity finding of any kind, and the job's setting is on. Integrity rejection wins. Every automated decision is marked as automated, audited, shown to the recruiter, and can be overturned by a recruiter, after which the system never makes it again. A person's decision or a confirmed automated decision is never changed by the system. An automatic shortlist never emails or invites the candidate.
- A knockout miss or near-empty resume goes to review, never to reject, except that integrity screening's hidden-text finding still rejects a near-empty resume.
- Interview grading (Evaluation, Overall) stays resume-blind. Only the verification assessment step may see resume text (one masked snippet per question), and it never changes a grade.
- Interview difficulty comes from the job, not the interview form, so candidates for one job share a tier.
- `ats.db`, `uploads/`, `outbox/`, `.env` and `.graph_token_cache.json` hold personal data or secrets and stay out of version control.

## Feature workflow

Every new feature or behaviour change goes through the full Spec Kit cycle by invoking the `build-feature` skill (`.claude/skills/build-feature/`). The cycle runs specify, clarify, plan, tasks, analyze, implement, test, converge, then docs, with gates between phases. Specs live in `specs/NNN-name/`. Typo fixes, refactors with no behaviour change, dependency bumps and bug fixes that restore already-specified behaviour are exempt.

## Conventions

- Keep live network calls (Graph, LLMs, speech server) behind thin modules so tests can stub them; new tests must run offline.
- Record user-visible actions with `audit()`.
- Pages are server-rendered Jinja2 using the shared stylesheet; there is no client-side framework.
