# Data Model: Move AI to the Claude API and LangGraph

## Application (changed: one new column)

| Field | Type | Default | Meaning |
|---|---|---|---|
| `processing_state` | string(16) | `""` | `""` = never processed by the graph (older rows), `running` = a processing run started and has not finished, `done` = the last run finished. |

- Added in `_ensure_schema`: `ALTER TABLE applications ADD COLUMN processing_state VARCHAR(16) DEFAULT ''`.
- Transitions:
  - `"" | done -> running`: `process_application` starts a run (new application or re-score).
  - `running -> running`: a resume (startup or recruiter) continues the same run.
  - `running -> done`: the `finish` node ran; the checkpoint is deleted in the same step.
- A `running` row with no active run in this process is "unfinished": the candidate page offers
  **Resume processing**, and the next startup resumes it.
- Every other field is written exactly as today (score, breakdown, auto_status, status, pipeline,
  findings, shortlist and rejection state, ai_review, trace ids).

## Processing checkpoint (new, owned by LangGraph)

Stored by the LangGraph saver in its own tables (`checkpoints`, `checkpoint_writes`, and on Postgres
`checkpoint_blobs`, `checkpoint_migrations`) in the app database, created by `saver.setup()` at startup.

| Key | Value |
|---|---|
| `thread_id` | `application-<application id>` |
| state `app_id` | int |
| state `masked` | the identity-masked resume text (never the raw text) |
| state `score`, `breakdown`, `explanation`, `knocked_out` | handed from `scoring` to `review` |
| metadata | which nodes have finished (LangGraph's own bookkeeping) |

- Lifetime: created when a run starts, deleted by the `finish` node, by a re-score (fresh start), and
  when the application or its candidate is deleted. A checkpoint that cannot be loaded is deleted and
  the run restarts from `read`.
- Not shown anywhere in the UI; not exported; not part of audit detail.

## AICall (unchanged)

`step` values unchanged (`llm_score`, `review`, `plausibility`, `job_autofill`, `interview_*`). Provider
is no longer stored here; tracing carries `anthropic` as the provider.

## AuditLog (new actions)

| Action | Actor | Detail |
|---|---|---|
| `processing_resumed` | `system` (startup) or the recruiter's login | `auto` or `recruiter`, and the node it resumed at |
| `processing_restarted` | `system` | `checkpoint unreadable` |

No resume text, names or emails in detail.

## InterviewSession / InterviewTurn (unchanged)

The interview graph has no checkpointer; these rows remain the interview's state.

## Settings (`.env`)

| Setting | Default | Notes |
|---|---|---|
| `ANTHROPIC_API_KEY` | (none) | Now required for every AI feature. |
| `ATS_CLAUDE_FAST_MODEL` | `claude-haiku-5-5` | Review, autofill, plausibility, AI score, interview follow-up. |
| `ATS_CLAUDE_STRONG_MODEL` | `claude-sonnet-5-6` | Interview preparation, evaluation, overall. |
| `ATS_MODEL_<STEP>` | (none) | Per-step override, step names as on the Quality page (e.g. `ATS_MODEL_REVIEW`, `ATS_MODEL_INTERVIEW_EVALUATION`). |
| `ATS_LLM_MODEL`, `LLM_MODEL_PREPARATION/_FOLLOWUP/_EVALUATION` | (none) | Still honoured as per-step overrides for existing setups. |
| `GROQ_API_KEY`, `ATS_GROQ_MODEL`, `INTERVIEW_LLM_PROVIDER` | removed | Ignored; startup logs once if set. |
