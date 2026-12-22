# Implementation Plan: Phoenix UI Integration

**Branch**: `007-phoenix-ui-integration` | **Date**: 2026-12-22 | **Spec**: [spec.md](./spec.md)

## Summary

Add `app/phoenix_ui.py`, the only module that talks to Phoenix's own API. After each evaluation run it creates or reuses a
Phoenix dataset per set and dataset version, records the run as an experiment with one run per case (linked to the case
trace), logs result and per-case metric evaluations, and annotates case root spans. `app/tracing.py` adds a `session.id`
attribute to interview and application spans and exposes the current trace and span ids; the pipeline stores them on the
application; recruiter confirm/overturn routes post a human annotation in the background. The evals CLI uses its own
project, `ats-evals`.

## Technical Context

**Language/Version**: Python 3.11+ | **Primary Dependencies**: `arize-phoenix-client` 5.x (new), OpenTelemetry (spec 006)
**Storage**: two new columns on `applications` (`trace_id`, `trace_span_id`) | **Testing**: pytest offline, client stubbed
**Target Platform**: developer machine with local Phoenix 23.x | **Project Type**: web app + CLI
**Constraints**: never blocks or raises (Principle IV); synthetic data only to datasets; no PII in annotations

## Constitution Check

| Principle | Status | How |
|---|---|---|
| I. Masked data only | Pass | Datasets hold only synthetic evaluation cases; annotations hold labels, statuses and ids only. |
| II. Automated decisions | Pass | Feedback is recorded after a recruiter's decision; it never changes one. |
| IV. Failures never block | Pass | Every Phoenix call is wrapped; recruiter annotations run on a daemon thread; reports note failures. |
| VI. Audited actions | Pass | Audit entries unchanged; Phoenix annotations are telemetry, not audit. |
| Dev workflow | Pass | New columns in `_ensure_schema`; tests offline with a stub client; settings in `.env.example`. |

Gate: pass.

## Project Structure

```text
app/phoenix_ui.py          NEW: enabled(), record_run(...), annotate_decision(...), set_client(...) for tests
app/tracing.py             + session.id on application/interview spans, current_ids(), EvalCase ids and times
app/models.py, app/main.py + Application.trace_id / trace_span_id, _ensure_schema lines, decision-route hooks
app/pipeline.py            store current trace ids on the application
evals/runner.py            keep per-case trace ids, times, result and reason
evals/__main__.py          default ATS_TRACING_SERVICE=ats-evals; call phoenix_ui.record_run; report links
evals/report.py            Phoenix section
tests/test_phoenix_ui.py   NEW
requirements.txt, .env.example, CLAUDE.md
```
