---
paths:
  - ".env.example"
  - "app/db.py"
  - "app/session_key.py"
  - "app/claude_client.py"
  - "app/graph_client.py"
  - "app/mailer.py"
---

# Configuration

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
