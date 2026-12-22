# Data Model: Phoenix UI Integration

## Product database

| Entity.field | Type | Rules |
|---|---|---|
| `Application.trace_id` | string(32), default "" | hex trace id of the latest processing; set only when tracing is on |
| `Application.trace_span_id` | string(16), default "" | hex id of that trace's root span (`ats.process_application`) |

Both get `ALTER TABLE` lines in `_ensure_schema`.

## Phoenix objects (written by `app/phoenix_ui.py`)

| Object | Name / fields |
|---|---|
| Dataset | `ats-eval-<set>-v<version>`; example input `{case_id, summary}`, output `{expected}`, metadata `{case_id, basis}` |
| Experiment | name = run id; metadata = run config (models, fingerprints, dataset version, sample, repeats) |
| Experiment run | output `{result, reason}`; start/end = case span times; `trace_id` when tracing on; `error` for could_not_run |
| Evaluation | `result` (label passed/failed/could_not_run, score 1/0); one per per-case metric (score) |
| Span annotation (eval) | name `eval result`, kind CODE, label = result, explanation = reason (≤ 500 chars) |
| Span annotation (recruiter) | name `recruiter decision`, kind HUMAN, label `confirmed`/`overturned`, metadata `{kind, new_status}` |
| Span attribute | `session.id` = `application-<id>` / `interview-<id>` |
