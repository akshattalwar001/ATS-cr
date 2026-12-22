# Implementation Plan: OpenTelemetry Tracing

**Branch**: `006-opentelemetry-tracing` | **Date**: 2026-12-22 | **Spec**: [spec.md](./spec.md)

## Summary

Add one module, `app/tracing.py`, the only place that imports OpenTelemetry. It builds a private tracer provider that
exports over OTLP/HTTP to the URL in `ATS_TRACING_ENDPOINT` (off when unset) through a background batch processor.
The pipeline, screening checks, interview engine, AI modules and evaluation runner call its small API (`span`,
`ai_span`, `set_outcome`, `eval_case`). AI spans follow the OpenTelemetry GenAI conventions; prompts and responses
are recorded only when `ATS_TRACING_CONTENT=1` and only as masked text. `ai_calls.record` feeds both the Quality page
rows and the span outcome. Phoenix (≥ 15.10.0) is the documented local viewer and is swappable by URL.

## Technical Context

**Language/Version**: Python 3.11+

**Primary Dependencies**: `opentelemetry-api`, `opentelemetry-sdk`, `opentelemetry-exporter-otlp-proto-http`
1.46.x (already installed; to be pinned in `requirements.txt`). Phoenix is a developer tool, not a dependency.

**Storage**: none (traces live in the viewer).

**Testing**: pytest, offline, with an in-memory span exporter.

**Target Platform**: developer machine (Windows); same code in any later deployment.

**Project Type**: web application (FastAPI, server-rendered) plus the `evals` CLI.

**Performance Goals**: ≤ 5% extra processing time with tracing on and the viewer down (SC-003); trace visible ≤ 10 s.

**Constraints**: never blocks or raises (Principle IV); masked text only, content off by default (Principle I, FR-006,
FR-007); tests offline.

**Scale/Scope**: about 10 spans per application, 1–2 per interview step, 1 + AI calls per evaluation case.

## Constitution Check

| Principle | Status | How |
|---|---|---|
| I. Masked data only | Pass | Default spans hold ids, models, counts, timings, outcomes only. Optional content is the exact masked prompt/response the AI call used. A test asserts no names, emails, phones or raw text (SC-004). |
| II. Automated decisions | Pass | Tracing only observes; no decision path changes. |
| III. Explainable scoring | Pass | No scoring change. |
| IV. Failures never block | Pass | Background batch export, bounded queue, every module function wrapped in try/except, private provider (R3, R5). |
| V. Resume-blind interviews | Pass | Spans add no input to any agent; content recording reads what the agent already received. |
| VI. Audited actions | Pass | Tracing is developer telemetry, not a user action; `AuditLog` unchanged. |
| Data protection | Pass | Traces stay in a local viewer; content opt-in with an explicit warning in `.env.example`. |
| Development workflow | Pass | Offline tests via in-memory exporter; settings documented in `.env.example` and CLAUDE.md. |

Gate: pass. Post-design re-check: pass.

## Project Structure

```text
specs/006-opentelemetry-tracing/
├── plan.md, research.md, data-model.md, quickstart.md
├── contracts/tracing-module.md
├── checklists/requirements.md
└── tasks.md                         # /speckit-tasks

app/
├── tracing.py                       # NEW: setup, span, ai_span, set_outcome, eval_case, GENAI_CONVENTIONS
├── ai_calls.py                      # record() also calls tracing.set_outcome
├── main.py                          # tracing.setup() at startup
├── pipeline.py                      # root and stage spans
├── screening/__init__.py            # one span per check in collect_findings
├── llm.py, review.py                # ai_span + token usage
├── screening/plausibility.py        # ai_span + token usage
└── interview/engine.py              # step spans + agent ai_spans

evals/
├── runner.py                        # Context.case(), end case spans with result
├── __main__.py                      # tracing.setup() after isolate(); run id hint
├── report.py                        # run id + viewer hint in Markdown
└── sets/*.py                        # wrap each case's work in ctx.case(c)

tests/
└── test_tracing.py                  # NEW
```

## Delivery order

1. Tracing module and tests (US2 safety first, then US1 primitives).
2. Pipeline, screening, AI modules, interview engine (US1).
3. Evaluation runner and sets (US3).
4. Swap check, docs, `.env.example`, `requirements.txt` pins (US4, FR-019).

## Complexity Tracking

No violations.
