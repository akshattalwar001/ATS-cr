# CLAUDE.md

Guidance for Claude Code (claude.ai/code) when working in this repository.

## Overview

A small FastAPI applicant tracking system (ATS) with server-rendered Jinja2 pages:

- **Careers site (public):** candidates browse open jobs and apply with a resume.
- **Recruiter workspace (`/recruiter`, login required):** recruiters create jobs, pull resumes from the hiring mailbox, review scored candidates, decide, and run AI interviews.

Resumes are matched to the job's skills by meaning (Claude, every match proven by a quote that code verifies) and scored by fixed, explainable rules from those stored matches (specs/012). An optional AI second opinion and an AI-written review sit on top. Recruiters make decisions, except that resume integrity screening may reject a candidate automatically and automatic shortlisting may shortlist a clear-cut candidate; a recruiter can overturn either.

## Hiring workflow

1. A recruiter creates a job (`/recruiter/jobs/new`): skills, thresholds and switches. **Fill the form** can prefill it.
2. Resumes arrive by careers form, hiring mailbox or recruiter upload. All go through `pipeline.process_application`.
3. In the background: skill matching, scoring, integrity screening, automatic shortlisting, AI review.
4. The recruiter decides on `/recruiter/applications/{id}`.
5. Optional AI interview through a private link, `/interview/{token}`; the report is at `/recruiter/interviews/{id}`.
6. Everything is written to `AuditLog` (`/recruiter/audit`); `/recruiter/quality` shows overturn and AI failure rates.

## Commands

```powershell
# Setup
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt  # Python 3.12; the live system uses requirements.txt (no test tools)
copy .env.example .env               # then fill in keys
python -m app.db_update              # create or update the database (backs up SQLite first)
python -m app.db_update trial        # try the update on a temporary copy; `check` only reports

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
python tools/test_postgres.py       # the suite and restart checks on a throwaway PostgreSQL (needs Docker)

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

`.env.example` documents every setting. `app/db.py` loads `.env` itself; real environment variables win. Without
`ANTHROPIC_API_KEY` AI steps are skipped. Nothing is emailed to candidates unless `INVITE_SEND=1`.

## Where the detail is

Guides in `.claude/rules/` load by themselves when you open a file they cover. Read the guide first when you plan or
answer from memory, or search without opening files.

| Working on | Guide |
|---|---|
| Routes, the full hiring workflow | `hiring-workflow.md` |
| Settings and `.env` | `configuration.md` |
| Reading, masking, scoring, resuming a stopped run | `scoring-pipeline.md` |
| Skill library, matching, score weights | `skills-and-matching.md` |
| Calls to Claude | `claude-client.md` |
| Hiring mailbox | `email-intake.md` |
| Upload and OCR | `recruiter-upload.md` |
| Fill the form | `job-autofill.md` |
| Automatic shortlisting | `shortlisting.md` |
| Pages, styles, layout | `recruiter-screens.md` |
| Tables and columns | `data-model.md` |
| Tracing and Phoenix | `tracing-and-phoenix.md` |
| Integrity screening, AI interviews, evaluation bench | `CLAUDE.md` in `app/screening/`, `app/interview/`, `evals/` |

## Invariants

- Scoring and every AI call see only `mask_identity()` text, never raw resumes. A skill match counts only with a quote code finds in that text; the score is computed by fixed rules from the stored matches (constitution 3.3.0). Uploaded JPEGs are read by local OCR only; the image never goes to an AI or outside service.
- Every route into scoring (careers form, hiring mailbox, recruiter upload) goes through `pipeline.process_application`. A recruiter upload needs the recruiter's confirmation, recorded as the candidate's consent basis.
- `llm_score()` and `generate_review()` fail silently (`None` / `""`); a third-party outage must never block scoring.
- `auto_status` and `status` stay separate. Only two automated processes may set `status`: resume integrity screening, only to `rejected`, only from a serious finding (`screening.base.is_serious`; never from a note to check or an AI plausibility note) and only when the job's `auto_reject` is on; and automatic shortlisting, only to `shortlisted`, when the score is at or above the job's shortlist threshold with no missed knockout, no near-empty text and no integrity finding of any kind, the job's setting is on, the job does not use the AI second score, the skills were matched by the AI, and a stored fairness pass matches the scoring in use (`app/fairness_gate.py`). Integrity rejection wins. Every automated decision is marked as automated, audited, shown to the recruiter, and can be overturned by a recruiter, after which the system never makes it again. A person's decision or a confirmed automated decision is never changed by the system. An automatic shortlist never emails or invites the candidate.
- A knockout miss or near-empty resume goes to review, never to reject, except that integrity screening's hidden-text finding still rejects a near-empty resume when the job's `auto_reject` is on.
- Interview grading (Evaluation, Overall) stays resume-blind. Only the verification assessment step may see resume text (one masked snippet per question), and it never changes a grade.
- Interview difficulty comes from the job, not the interview form, so candidates for one job share a tier.
- `ats.db`, `uploads/`, `outbox/`, `.env`, `.session_key` and `.graph_token_cache.json` hold personal data or secrets and stay out of version control.

## Feature workflow

Every new feature or behaviour change goes through one OpenSpec change by invoking the `build-feature` skill (`.claude/skills/build-feature/`), never `openspec-propose` or `openspec-apply-change` directly. The cycle runs brief, clarify, propose, owner review, analyze, apply, test, converge, docs, then archive, with gates between phases. Project rules live in `openspec/config.yaml`, current behaviour in `openspec/specs/`, open changes in `openspec/changes/`. `specs/NNN-name/` is read-only history from Spec Kit: never edit or convert it. Typo fixes, refactors with no behaviour change, dependency bumps and bug fixes that restore already-specified behaviour are exempt.

## Checks

- A Stop hook (`.claude/hooks/test_gate.py`) runs the tests when app code or tests changed and blocks finishing if they
  fail. Run it by hand with `python .claude/hooks/test_gate.py --run` (about 2 minutes, faster than one `pytest` run).
- The `evaluator` subagent checks a finished change on a throwaway copy of the app. `build-feature` says when it is
  required. Give it the change name and round only, never your reasoning.

## Conventions

- Keep live network calls (Graph, LLMs, speech server) behind thin modules so tests can stub them; new tests must run offline. Only `app/claude_client.py` imports `anthropic`; LangGraph is imported only in `app/orchestration/` and `app/interview/graph.py`.
- Only `app/tracing.py` imports OpenTelemetry; other code calls its functions.
- Record user-visible actions with `audit()`.
- PostgreSQL refuses long text: a typed form field over its limit is refused beside the field (no HTML `maxlength`), text read from a resume or email is shortened, an email address never is (`app/textlimits.py`).
- The app never changes the database structure: a model change needs a numbered step in `app/migrations/versions/` (a released step is never edited). The app refuses to start on an out-of-date database.
- Package versions are fixed: edit `requirements.in` or `requirements-dev.in`, then regenerate the lists (README, "Changing packages").
- Pages are server-rendered Jinja2 using the shared stylesheet; there is no client-side framework.
