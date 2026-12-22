# Quickstart: OpenTelemetry Tracing

Contract: [contracts/tracing-module.md](./contracts/tracing-module.md). Span catalogue: [data-model.md](./data-model.md).

## 1. Offline tests (SC-004, SC-008)

```powershell
pytest
```

Expected: all pass with no viewer; `tests/test_tracing.py` checks spans, nesting, attributes, no content by default,
and that a failing exporter never raises.

## 2. Start Phoenix locally (≥ 15.10.0)

```powershell
docker run -p 6006:6006 arizephoenix/phoenix:latest
```

or, in a separate virtual environment: `pip install arize-phoenix`, then `phoenix serve`. Open http://localhost:6006.

## 3. Turn tracing on and process an application (US1, SC-001, SC-002)

Add `ATS_TRACING_ENDPOINT=http://localhost:6006/v1/traces` to `.env`, start the app, re-score a job or apply on the
careers page. Expected: within 10 seconds a trace `ats.process_application` appears in Phoenix with every stage and
AI call nested; search by `ats.application.id`.

## 4. Viewer down (US2, SC-003)

Stop Phoenix, keep the endpoint set, re-score a job. Expected: scores and decisions unchanged, no errors, at most one
warning in the server log.

## 5. Evaluation traces (US3, SC-007)

With tracing on: `python -m evals run interview_grader --sample 5 --repeats 1`. Expected: the report names the run id;
in Phoenix, filter `ats.eval.run_id = <run id>`; each case is a trace with its AI calls and `ats.eval.result`.

## 6. Swap the viewer (US4, SC-005)

`docker run -p 16686:16686 -p 4318:4318 jaegertracing/all-in-one`, set
`ATS_TRACING_ENDPOINT=http://localhost:4318/v1/traces`, re-score. Expected: traces appear in Jaeger at
http://localhost:16686 with no code change.
