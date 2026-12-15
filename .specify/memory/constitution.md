# ATS-cr Constitution

## Core Principles

### I. Masked Data Only

- Scoring and every AI call (Anthropic score, Groq review, interview agents) MUST receive
  only text that has passed through `parser.mask_identity()`; raw resumes MUST NOT reach them.
- Interview question writers MAY use masked resume snippets from
  `candidate_context.build_context` (at most 6 snippets, 300 characters each, sensitive
  sections and bare skills lines dropped), and nothing else from the resume.

Rationale: names, contact details and demographic details must not influence a machine score
or an AI judgement.

### II. Automated Rejection Only by Integrity Screening, Always Overturnable

- `Application.auto_status` (machine suggestion) and `Application.status` (decision) MUST stay
  separate fields.
- Only resume integrity screening may set `status` automatically, and only to `rejected`, based
  on factual findings. An AI plausibility note alone MUST NOT reject or change a suggestion.
- Every automated rejection MUST be marked as automated, recorded in the audit log, shown to
  recruiters with the findings behind it, and reversible by a recruiter on the candidate page.
- No other automated process, background task, AI agent or intake job may set `status`.

Rationale: the project owner chose to let screening decide clear-cut cases while keeping a
person able to review and reverse every automated decision.

### III. Explainable, Safe Scoring

- `scoring.rule_score` MUST stay deterministic and explainable: required skills 55,
  nice-to-have 15, experience 20, education 10, scored against the job the recruiter defined.
- Every route into scoring (careers form, hiring mailbox) MUST go through
  `pipeline.process_application`.
- A missed knockout keyword or near-empty extracted text (`MIN_WORDS`) MUST route to review,
  never to reject. The one exception is integrity screening's hidden-text finding, which may
  reject even a near-empty resume because the hidden text is the evidence.
- An optional LLM score MAY be averaged in only when the job's `use_llm` is set.

Rationale: a recruiter must be able to see why a candidate scored as they did, and an
extraction failure must not silently reject anyone.

### IV. Third-Party Failures Never Block the Pipeline

- `llm.llm_score()` returns `None` and `review.generate_review()` returns `""` on any failure;
  a third-party outage MUST NOT block or fail scoring.
- Live network calls (Microsoft Graph, LLM providers, the speech server) MUST sit behind thin
  modules (`graph_client.py`, `llm.py`, `review.py`, `interview/voice.py`, lazily imported
  CrewAI) so tests can stub them.
- A failing interview step MUST set `status="error"` with `error_step` so `/retry` re-runs only
  that step; a failed summary still completes the interview.

Rationale: hiring must keep moving when an external service is down or out of quota.

### V. Consistent, Resume-Blind Interviews

- Interview difficulty MUST come from the job (`Job.interview_difficulty`), copied onto each
  interview at creation; the interview form MUST NOT set it, so every candidate for a job
  shares a tier and its `DIFFICULTY_RUBRIC`.
- The job posting decides what is tested; masked resume snippets may only set the scenario.
  Questions MUST NOT come from web lookups.
- Grading (Evaluation and Overall agents) MUST stay resume-blind and MUST NOT receive the
  posting or any resume text. Scores, verdicts, tallies and readiness bands are computed in
  Python, not by the model.
- Candidates MUST NOT see scores, verdicts or reference answers.

Rationale: candidates for the same role must be held to the same bar and judged on their
answers, not their background.

### VI. Every Action Is Audited

- Every user-visible action (scoring run, decision, resume view, mailbox fetch, invitation,
  deletion) MUST be recorded with `web.audit()`.
- `AuditLog` is append-only; nothing may update or delete its rows.

Rationale: hiring decisions must be reviewable after the fact.

## Data Protection Constraints

- `ats.db`, `uploads/`, `outbox/`, `.env` and `.graph_token_cache.json` hold personal data or
  secrets and MUST stay out of version control.
- Candidates MUST consent before applying through the careers form; emailing a resume to the
  hiring mailbox counts as implied consent.
- An AI interview MUST NOT begin until the candidate agrees to the notice; the notice text and
  the time of agreement are stored (`consent_notice`, `consented_at`). The notice wording is a
  draft pending data-protection review.
- Interview invitations go only to shortlisted candidates with an email address, only before
  the interview starts, and MUST NOT include scores or resume text. Real sending happens only
  when `INVITE_SEND=1`; otherwise invitations are written to `outbox/`.
- Interview sessions and turns are deleted together with their application.

## Development Workflow

- Tests MUST run offline with `pytest`: LLMs, Graph and mail are stubbed and no keys are needed.
  New tests MUST follow the same rule.
- There is no migrations framework: every new column MUST get a best-effort
  `ALTER TABLE ... ADD COLUMN` line in `_ensure_schema` in `app/main.py`.
- Pages are server-rendered Jinja2 using the shared stylesheet; there is no client-side
  framework, build step or bundler. After changing `app/static/style.css`, bump the `?v=`
  number in `app/templates/_head.html`.
- Configuration comes from environment variables and `.env` (loaded by `app/db.py`; real
  environment variables win), documented in `.env.example`.

## Governance

- This constitution records rules already true of the codebase. It supersedes conflicting
  practice in specs, plans and tasks; `/speckit-plan` and `/speckit-analyze` MUST check
  features against it.
- `CLAUDE.md` is the runtime development guidance. When an invariant changes, update
  `CLAUDE.md` and this constitution together.
- Amendments: propose the change, explain the reason and its effect on existing data or
  behaviour, and get the project owner's approval before merging.
- Versioning: MAJOR for removing or redefining a principle, MINOR for adding a principle or
  section or materially expanding one, PATCH for wording and clarification.
- Review: every change that touches scoring, AI calls, candidate data or interviews MUST be
  checked against Principles I to VI before merge.

**Version**: 2.0.0 | **Ratified**: 2026-12-15 | **Last Amended**: 2026-12-15
