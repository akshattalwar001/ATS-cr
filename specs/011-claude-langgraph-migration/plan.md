# Implementation Plan: Move AI to the Claude API and LangGraph

**Branch**: `011-claude-langgraph-migration` | **Date**: 2026-12-23 | **Spec**: [spec.md](./spec.md)

## Summary

Every AI step moves to Anthropic's Claude API through one new thin module, `app/claude_client.py`
(Haiku 5.5 for quick steps and follow-ups, Sonnet 5.6 for interview questions and grading, structured
outputs instead of JSON prompts). Groq's HTTP code and CrewAI are deleted. Two LangGraph graphs replace
today's orchestration: a **processing graph** (`read -> scoring -> screening -> decisions -> review ->
finish`) started only from `pipeline.process_application`, with checkpoints in the app's own database so
an interrupted run resumes (automatically at startup, or by a recruiter's **Resume processing**) and the
checkpoint is deleted when the run finishes; and an **interview graph** whose four nodes replace the four
CrewAI crews behind the engine's existing `_run_*` functions, so interview state, errors and Retry work as
today. Outcomes, audit entries, tracing and the Quality page stay the same. See [research.md](./research.md).

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: FastAPI, SQLAlchemy, Jinja2 (unchanged); `anthropic` (already present, 2.17);
new `langgraph>=1.3,<2`, `langgraph-checkpoint-sqlite>=3.2,<4`, `langgraph-checkpoint-postgres>=3.3,<4`;
removed `crewai`, `litellm`.

**Storage**: SQLite by default, Postgres optional (`DATABASE_URL`). One new column
`Application.processing_state`; LangGraph checkpoint tables created by the saver's `setup()` in the same
database. See [data-model.md](./data-model.md).

**Testing**: `pytest`, offline. `claude_client` is stubbed (no key, no network); the processing graph uses
`InMemorySaver`; the interview engine's `_run_*` stubs keep working.

**Target Platform**: Linux or Windows server, single uvicorn worker (as today).

**Project Type**: Server-rendered web application (FastAPI + Jinja2), single project.

**Performance Goals**: Processing time per application within 20% of today's with AI stubbed (SC-006);
checkpoint writes are one small row per step.

**Constraints**: Masked text only to Claude (constitution I); AI failures silent (IV); decision rules
unchanged (II); grading resume-blind (V); only `app/tracing.py` imports OpenTelemetry; tests offline.

**Scale/Scope**: About 15 files changed, 4 new modules, 1 new column, 1 new route, 1 template change,
eval sets re-pointed. Demo data: 3 jobs, about 45 applications.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | How the design complies | Result |
|---|---|---|
| I. Masked data only | Every caller already passes `mask_identity()` text; `claude_client` receives only those prompts. Graph state holds masked text, never `resume_text`; checkpoints therefore hold masked text only (FR-021). Interview nodes get the same inputs as the CrewAI tasks. | Pass |
| II. Automated decisions limited and overturnable | The `screening` and `decisions` nodes call the same `store_and_decide` and `shortlisting.apply` in the same savepoints and order (screening before shortlisting). No node or AI output sets `status` otherwise. Resume re-enters at the first unfinished node, so a decision is never applied twice. | Pass |
| III. Explainable, safe scoring | `rule_score`, `decide`, `MIN_WORDS` and the knockout routing are untouched. `process_application` stays the only entry point; the graph is invoked from inside it. | Pass |
| IV. Third-party failures never block | `claude_client` raises `ClaudeError`; `llm_score` returns `None`, `generate_review` `""`, plausibility no notes, autofill no fields, as today. Interview failures still set `status="error"` with `error_step`. Live calls sit behind `claude_client` and the lazily imported `orchestration`/`interview.graph`. | Pass |
| V. Consistent, resume-blind interviews | Difficulty still comes from the job. The evaluation and overall nodes receive exactly the arguments the CrewAI tasks received (no posting, no resume). Scores, tallies and bands stay computed in Python in `engine.summarize`. | Pass |
| VI. Every action is audited | New audit actions `processing_resumed` (with `auto` or recruiter) and `processing_restarted`; existing audit rows unchanged. | Pass |
| Data protection | Checkpoints live in the app database (already excluded from git), are deleted on finish and with the application/candidate. | Pass |
| Development workflow | New column gets an `_ensure_schema` line; settings documented in `.env.example`; tests offline. | Pass |

Wording-only amendment (PATCH) needed in the docs phase: Principle I names "Groq review", Principle IV
names "lazily imported CrewAI" and lists thin modules. Both become provider-neutral / name
`claude_client.py` and LangGraph. No principle changes meaning.

**Post-design re-check**: Pass. No violations, Complexity Tracking empty.

## Project Structure

### Documentation (this feature)

```text
specs/011-claude-langgraph-migration/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── claude_client.md        # the thin AI module's interface
│   ├── processing_graph.md     # nodes, state, checkpoint and resume contract
│   ├── interview_graph.md      # nodes and the engine boundary
│   └── routes.md               # POST /recruiter/applications/{id}/resume-processing
├── checklists/requirements.md
└── tasks.md                    # /speckit-tasks
```

### Source Code (repository root)

```text
app/
├── claude_client.py              # NEW: the only module importing anthropic; text() and structured()
├── orchestration/                # NEW
│   ├── __init__.py               # lazy access to the graph and the saver; active-run registry
│   ├── checkpoints.py            # saver by DATABASE_URL (SqliteSaver / PostgresSaver / InMemorySaver), delete_thread
│   └── processing.py             # processing StateGraph: read, scoring, screening, decisions, review, finish
├── pipeline.py                   # process_application builds/invokes the graph; resume_application(); node bodies moved from _process
├── llm.py                        # uses claude_client; model setting; max_tokens raised
├── review.py                     # uses claude_client (Groq code removed)
├── job_autofill.py               # uses claude_client.structured (Groq code removed)
├── screening/plausibility.py     # uses claude_client.structured (Groq code removed)
├── interview/
│   ├── graph.py                  # NEW: interview StateGraph, 4 nodes on claude_client.structured
│   ├── engine.py                 # _run_* invoke the graph; _agent_span reads models from claude_client
│   └── agents/                   # CrewAI removed; prompt builders + output models kept
├── models.py                     # Application.processing_state
├── main.py                       # _ensure_schema line; startup resume; resume route; delete hooks; unused-settings log
└── templates/application.html    # "Processing unfinished" note + Resume processing button (pipeline strip)
evals/runner.py, evals/sets/review.py, evals/sets/screening.py   # Claude model settings
requirements.txt, .env.example
tests/                            # conftest stub for claude_client; new test_claude_client, test_processing_graph,
                                  # test_interview_graph; existing tests updated where they stubbed Groq/CrewAI
```

**Structure Decision**: Single project, existing layout. New orchestration code lives in `app/orchestration/`
(processing) and `app/interview/graph.py` (interview) so LangGraph imports stay in three files.

## Complexity Tracking

No constitution violations.
