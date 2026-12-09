# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A small FastAPI-based ATS (Applicant Tracking System): a public careers page where candidates apply to jobs, and a private recruiter area for reviewing/scoring/deciding on candidates. Resumes are scored deterministically against job requirements, optionally refined by an LLM, and given a final AI-written narrative review.

## Commands

```bash
# Setup
python -m venv .venv
.venv\Scripts\Activate.ps1          # Windows; `source .venv/bin/activate` on Mac/Linux
pip install -r requirements.txt
copy .env.example .env              # then edit .env

# Run
uvicorn app.main:app --reload       # http://127.0.0.1:8000, recruiter area at /recruiter

# Demo data (3 jobs, ~45 candidates, recruiter@example.com / recruiter123)
python seed.py

# Create a recruiter login interactively
python create_recruiter.py you@yourcompany.com

# Tests
pytest
pytest tests/test_scoring.py                      # single file
pytest tests/test_app.py::test_name_here           # single test
pytest tests/test_email_intake.py                  # offline, no mailbox needed
pytest tests/test_interview.py tests/test_candidate_context.py tests/test_invite.py   # AI interviews; agents and mail are stubbed, no API keys needed

# Optional voice for AI interviews (separate process, needs a CUDA GPU; serves 127.0.0.1:8001)
python ai_interview/mock_interviewer/model_server.py

# Email intake (Microsoft Graph, pulls resumes from a hiring mailbox)
python -m app.email_intake poll     # app-only auth by default (GRAPH_AUTH_MODE=app)
python -m app.email_intake login    # one-time device-code sign-in, only if GRAPH_AUTH_MODE=delegated
python -m app.email_intake send-test you@yourcompany.com   # sends one test email (delegated mode, needs Mail.Send)
```

There is no build/lint step configured — this is a plain Python/Jinja2 app, no frontend bundler.

## Architecture

**Request flow (synchronous parts) lives in `app/main.py`** — all FastAPI routes, session-cookie auth (`SessionMiddleware` + `current_user` dependency raising `NeedLogin`), password hashing (PBKDF2, hand-rolled, not a library), and the public/recruiter route split:
- Public: `/`, `/jobs/{id}`, `/jobs/{id}/apply` (file upload, consent required, dedupes by candidate+job)
- Recruiter: `/recruiter/*` — dashboard, job CRUD, candidate list/filter views, decisions, audit log

**Scoring pipeline is decoupled from the web layer** so it can be triggered from both an HTTP upload and the email-intake CLI:

1. `app/parser.py` — extracts raw text from PDF/DOCX/TXT (`extract_text`), then `parse_resume()` pulls structured signals (skills via `SKILL_ALIASES`, years of experience via date-range/"N years" regex heuristics, education level). `mask_identity()` strips name/email/phone/demographic fields **before** scoring — this masked text is what both the rule scorer and any LLM ever see.
2. `app/scoring.py` — `rule_score()` is a fully deterministic, explainable 0-100 score (weighted: required skills 55, nice-to-have 15, experience 20, education 10) plus a knockout check (missing knockout keywords route to "review", never silent auto-reject). `decide()` maps score + knockout to a machine suggestion (`shortlist` / `review` / `reject`) using the job's configurable thresholds.
3. `app/llm.py` — optional second opinion via Anthropic (`ANTHROPIC_API_KEY`, per-job `use_llm` toggle); averaged into the rule score. Fails silently (returns `None`) if unconfigured or on any error — scoring must never hard-fail because of an LLM outage.
4. `app/review.py` — final narrative review via Groq (`GROQ_API_KEY`), independent of the Anthropic toggle. Also fails silently (returns `""`). Retries on 429/5xx honoring `Retry-After`.
5. `app/pipeline.py` — `process_application(app_id)` orchestrates the above end-to-end and is the single entry point used by both the web upload path (as a FastAPI `BackgroundTask`) and email intake. Opens its own DB session since it may run outside a request context. Treats near-empty extracted text (`MIN_WORDS`) as "needs manual review," not a low score.

**Email intake** (`app/email_intake.py` + `app/graph_client.py`) pulls resumes from a hiring mailbox via Microsoft Graph and funnels them through the same `process_application` pipeline:
- `graph_client.py` isolates all live Graph/MSAL calls (two auth modes: app-only client-credentials by default, or delegated device-code as a fallback) and normalizes Graph's message shape into plain dicts.
- `email_intake.py`'s `ingest_message()` takes those plain dicts + already-downloaded attachments, so it's unit-testable without any network/Graph dependency (see `tests/test_email_intake.py`). `poll_mailbox()` is the only function that touches `graph_client`.
- Job matching is by word-overlap between email subject and open job titles (`match_job`); no confident match leaves the email unread for a human. Emailing a resume is treated as implied consent.
- Status outcomes per message: `ingested`, `no_resume`, `no_job_match`, `duplicate`, `already_seen`, `error`.
- `GRAPH_MAILBOX_TYPE` picks the Graph API shape: `"mailbox"` (default) reads via `/users/{mailbox}/mailFolders/...`; `"group"` is for when `INTAKE_MAILBOX` is actually a Microsoft 365 Group (its inbox lives on a different shard — Graph rejects `/users/` URIs against it with `ErrorGroupIsUsedInNonGroupURI`) and reads via `/groups/{id}/threads?$expand=posts` instead, needing the delegated `Group.Read.All` permission rather than `Mail.Read(.Shared)`. Group posts have no read/unread flag in Graph, so `mark_read()` is a no-op in this mode — idempotency relies entirely on the `source_message_id` dedup already described above. Post ids in group mode are a composite `"{thread_id}:{post_id}"` string, since groups have no flat message-id lookup like a real mailbox does.

**AI interviews** (`app/interview/`) — a recruiter creates an interview from an ATS job (taken from the linked application, or chosen with `job_id`; an interview without a job is rejected with 400) and sends the candidate its private link `/interview/{token}`; the candidate answers questions there, and the recruiter reads per-question feedback plus an overall report at `/recruiter/interviews/{id}`. Ported from the standalone Streamlit app whose docs/specs remain in `ai_interview/`.
- `routes.py` — candidate routes (`/interview/{token}/begin|answer|finish|retry|status|question.wav|transcribe`; `begin` only starts the interview when the `agree` checkbox is posted) and recruiter routes (`/recruiter/interviews*`). Candidates never see scores, verdicts or reference answers.
- `engine.py` — one step per request, run as a `BackgroundTask` that persists everything to `InterviewSession`/`InterviewTurn`: `prepare` -> (`evaluate`)* -> `summarize`. `prefetch_next` writes the follow-up question onto the current turn while the candidate is still answering; `evaluate` uses it if ready, else generates it alongside the evaluation. Any agent failure sets `status="error"` with `error_step` so `/retry` re-runs just that step; an overall-summary failure still completes the interview.
- `agents/` — four CrewAI single-agent crews (Preparation, Follow-up, Evaluation, Overall Evaluation) on Groq by default (`INTERVIEW_LLM_PROVIDER=claude` for Anthropic). Score and verdict are computed in Python from the evaluator's checklist, not asked of the model. Research notes from Preparation are stored per session and passed to later agents as text. CrewAI is imported lazily so tests can stub `engine._run_*`.
- Questions come only from the ATS job posting (title, description, required/nice skills) and, when personalised, the candidate's masked resume snippets. No web lookups (Tavily and `research.py` were removed). The posting decides WHAT is tested; the resume decides the scenario. `engine.job_posting(s)` builds the posting dict passed to Preparation and Follow-up; Evaluation and Overall never receive the posting or resume context, so grading stays resume-blind. Keep it that way.
- `candidate_context.py` — `build_context(application)` returns up to 6 snippets of at most 300 characters, built from `mask_identity()`-masked text with sensitive sections (hobbies, volunteering, languages and similar) dropped and bare skills lines skipped; `{}` for a missing or near-empty resume. `plan_competencies(job, n)` assigns each question a required or nice-to-have skill in a fixed order. The context and a `personalised` flag are stored on `InterviewSession`; each `InterviewTurn` stores its `competency`. `agents/_shared.py` has `job_posting_block` and `personalisation_block`, used only by the two question-writing agents.
- `notice.py` — `notice_text(personalised)` is the notice the candidate must agree to before the first question. The exact text shown and the agreement time are stored on the interview (`consent_notice`, `consented_at`) and shown in the recruiter report. The wording is a draft pending review by a person responsible for data protection. `invite.py` — the "Send invitation" button on the report page (`POST /recruiter/interviews/{id}/invite`) emails the candidate their link plus the notice. It only works for a shortlisted candidate, before the interview starts, and never includes scores or resume text. Sending is off unless `INVITE_SEND=1`; otherwise the message is written to `outbox/` (git-ignored, holds candidate emails). Real sending uses `graph_client.send_mail`, which is delegated-mode only (`POST /me/sendMail`, needs `Mail.Send` in `GRAPH_SCOPES` and a fresh `login`). The link uses `PUBLIC_BASE_URL`. Result is stored on the interview (`invited_at`, `invited_to`, `invite_mode`). `voice.py` — HTTP client for the optional speech server; voice controls only appear when its `/health` answers.
- Pages poll `/interview/{token}/status` and reload only when the step changes.

`app/web.py` holds what every router shares: `templates`, `current_user`/`NeedLogin`, `audit()`.

**Data model** (`app/models.py`, SQLAlchemy 2.0 declarative): `Recruiter`, `Job` (scoring config lives here: thresholds, required/nice/knockout skill lists as JSON columns, `use_llm`), `Candidate`, `InterviewSession`/`InterviewTurn` (AI interview state, including `job_id`, `candidate_context`, `personalised`, `consent_notice`, `consented_at` and per-turn `competency`; cascade-deleted with their application), `Application` (holds both `auto_status` — the machine suggestion — and `status` — the human-confirmed decision, kept deliberately separate so automation never silently overrides a person), `AuditLog` (append-only trail for every scoring run, decision, resume view, deletion).

`app/db.py` loads `.env` itself (no `python-dotenv` dependency) before reading `DATABASE_URL`; existing real env vars always win over `.env`. Supports SQLite (default) or Postgres (`postgres://`/`postgresql://` URLs are rewritten to the `psycopg` driver).

`app/main.py` runs a small in-place migration helper (`_ensure_schema`) on startup that adds columns to existing SQLite DBs via best-effort `ALTER TABLE` (swallows errors if the column already exists) — this is how schema changes are rolled out without a migrations framework.

## Key invariants to preserve

- Scoring and any LLM/AI calls must only ever see `mask_identity()`-masked text — never raw resume text with name/email/phone/demographics.
- `llm_score()` and `generate_review()` must keep failing silently (return `None`/`""`) — an unconfigured or down third-party API must never block an application from being scored.
- `auto_status` (machine) and `status` (human) stay separate fields; nothing should auto-promote an application to a human-decided state.
- A knockout miss or near-empty extracted text routes to `review`, not `reject` — avoid false-negative auto-rejections.
- `ats.db` and the `uploads/` folder contain real personal data and must stay out of version control.
