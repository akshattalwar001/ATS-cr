<!--
Sync Impact Report (remove before commit)
- Version change: 3.2.1 -> 3.3.0 (MINOR: Principle III materially expanded, Principle II clarified)
- Modified principles:
  - II. Automated Decisions Are Limited, Rule-Based and Always Overturnable: the rule score behind
    an automatic shortlist may now rest on AI-made, quote-verified matches; still overturnable and
    audited.
  - III. Explainable, Safe Scoring: skills, knockouts and relevant experience may be matched by
    Claude by meaning with stored, code-verified quotes; the score stays deterministic given the
    stored matches; new weights 50/10/20/10/10 (required corrected from 45 so the parts reach 100, owner 2026-12-23) with up to -10 for stuffing or incoherence; keyword
    matching is the fallback when Claude is unavailable.
- Added sections: none
- Removed sections: none
- Source: approved by the project owner on 2026-12-23 for the composite-skill matching feature
  (spec 012 brief v3).
- Follow-up TODOs: update CLAUDE.md invariants (scoring weights, AI matching) in the spec 012
  documentation phase, in the same change as the code, per Governance.
-->
# ATS-cr Constitution

## Core Principles

### I. Masked Data Only

- Scoring and every AI call (AI score, AI review, plausibility notes, job autofill, interview agents) MUST receive
  only text that has passed through `parser.mask_identity()`; raw resumes MUST NOT reach them.
- Text in an uploaded JPEG resume MUST be read by local OCR on the server; the image MUST NOT
  be sent to an AI or any outside service. Its text is then masked like any resume text.
- Interview question writers and the verification assessment step MAY use masked resume
  snippets from `candidate_context.build_context` (at most 6 snippets, 300 characters each,
  sensitive sections and bare skills lines dropped), and nothing else from the resume. The
  verification assessment step receives at most one snippet per question (see Principle V).

Rationale: names, contact details and demographic details must not influence a machine score
or an AI judgement.

### II. Automated Decisions Are Limited, Rule-Based and Always Overturnable

- `Application.auto_status` (machine suggestion) and `Application.status` (decision) MUST stay
  separate fields.
- Exactly two automated processes may set `status`, each to one value only:
  1. Resume integrity screening, only to `rejected`, based on factual findings. An AI
     plausibility note alone MUST NOT reject or change a suggestion.
  2. Automatic shortlisting, only to `shortlisted`, and only when the rule score is at or above
     the job's shortlist threshold, no knockout keyword was missed, the resume has enough text
     (`MIN_WORDS`), no integrity finding of any kind exists (factual or AI note), the job has
     automatic shortlisting turned on, and no person has decided or overturned the application.
     An AI score or AI note alone MUST NOT shortlist. The rule score MAY rest on matches Claude
     made under Principle III (stored with code-verified quotes); such a shortlist stays marked as
     automated, audited and overturnable like any other.
- Integrity rejection wins over automatic shortlisting.
- Every automated decision MUST be marked as automated, recorded in the audit log (a rejection
  with the findings behind it, a shortlist with the score and threshold), and reversible by a
  recruiter on the candidate page. A recruiter's overturn MUST stop the system from making that
  decision again for that application.
- The system MUST NOT change a decision a person made, or an automated decision a person
  confirmed. An unconfirmed automated decision whose basis disappears on re-scoring MAY be
  withdrawn, and the withdrawal MUST be audited.
- No other automated process, background task, AI agent or intake job may set `status`.

Rationale: the project owner chose to let the system decide clear-cut cases in both directions
while keeping a person able to review and reverse every automated decision.

### III. Explainable, Safe Scoring

- Skills, knockouts and relevant experience MAY be matched by Claude by meaning (directly, through
  a composite skill's component skills, or inferred from work the resume describes), on
  identity-masked text only. Every match MUST be stored with a quote from the resume that code
  verifies is present in the masked text; a match without a verified quote MUST NOT count.
  Inferred matches MUST carry the lines they were inferred from.
- `scoring.rule_score` MUST stay deterministic and explainable given the stored matches: the score
  is computed by fixed rules from the stored, verified matches, so re-scoring the same stored
  matches gives the same score, and every point MUST be explained on the candidate page. Weights,
  out of 100, scored against the job the recruiter defined: required skills 50, nice-to-have 10,
  relevant experience 20 (recency included), education 10, outcomes 10, and a deduction of up to
  10 for keyword stuffing or incoherence.
- When Claude is unavailable, matching MUST fall back to keyword matching; scoring is never
  blocked.
- Keyword-stuffing and incoherence signals only adjust the score; they are not integrity findings
  and MUST NOT reject anyone.
- Every route into scoring (careers form, hiring mailbox, recruiter upload) MUST go through
  `pipeline.process_application`.
- A missed knockout keyword or near-empty extracted text (`MIN_WORDS`) MUST route to review,
  never to reject. The one exception is integrity screening's hidden-text finding, which may
  reject even a near-empty resume because the hidden text is the evidence.
- An optional LLM score MAY be averaged in only when the job's `use_llm` is set.

Rationale: a recruiter must be able to see why a candidate scored as they did, and an
extraction failure must not silently reject anyone. Matching by meaning stops qualified candidates
being missed for wording; storing verified evidence keeps every point reproducible and auditable.

### IV. Third-Party Failures Never Block the Pipeline

- `llm.llm_score()` returns `None` and `review.generate_review()` returns `""` on any failure;
  a third-party outage MUST NOT block or fail scoring.
- Live network calls (Microsoft Graph, LLM providers, the speech server) MUST sit behind thin
  modules (`graph_client.py`, `claude_client.py`, `interview/voice.py`, and the lazily imported
  LangGraph graphs in `orchestration/` and `interview/graph.py`) so tests can stub them.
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
- A verification assessment step MAY receive one identity-masked resume snippet from
  `candidate_context.build_context` together with the candidate's answer to the question
  written from it. It MUST NOT receive the job posting, MUST NOT set or change a score,
  verdict, tally or readiness band, and its output is shown to recruiters only.
- Candidates MUST NOT see scores, verdicts or reference answers.

Rationale: candidates for the same role must be held to the same bar and judged on their
answers, not their background. Verification checks whether an answer is consistent with a
resume claim; because it can never touch the grade, the grade stays resume-blind.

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
- For resumes a recruiter uploads directly, the recruiter MUST confirm they have the right to
  process them before the upload starts. The basis is recorded per candidate
  (`consent_basis = recruiter_upload`) with the uploading recruiter on the application. The
  confirmation wording is a draft pending data-protection review.
- An AI interview MUST NOT begin until the candidate agrees to the notice; the notice text and
  the time of agreement are stored (`consent_notice`, `consented_at`). The notice wording is a
  draft pending data-protection review.
- An automatic shortlist MUST NOT email, invite or otherwise notify the candidate. Interview
  invitations stay a recruiter action, go only to shortlisted candidates with an email address,
  only before the interview starts, and MUST NOT include scores or resume text. Real sending happens only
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

**Version**: 3.3.0 | **Ratified**: 2026-12-15 | **Last Amended**: 2026-12-23
