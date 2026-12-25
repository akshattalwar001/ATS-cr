---
paths:
  - "app/tracing.py"
  - "app/phoenix_ui.py"
  - "app/ai_calls.py"
---

# Tracing (`app/tracing.py`, specs/006)

- The only module that imports OpenTelemetry (a test enforces it). Span and `gen_ai.*` attribute names live there, so renames are one-file edits.
- Traces: one per processed application (`ats.process_application` with `ats.stage.*`, `ats.check.*` and AI spans), per interview step (`ats.interview.*`) and per evaluation case (`ats.eval.case`, labelled with set, case id, run id and result).
- Off unless `ATS_TRACING_ENDPOINT` is set. Background batch export: a down viewer drops traces and never slows or changes the pipeline. `ai_calls.record()` feeds both the Quality page and the span outcome. Content only with `ATS_TRACING_CONTENT=1`, masked text only.

# Phoenix screens (`app/phoenix_ui.py`, specs/007)

- The only module that imports `phoenix.client`; optional and Phoenix-specific (tracing stays neutral in `app/tracing.py`). Off unless `ATS_PHOENIX_URL` is set; failures are reported, never raised.
- **Datasets/Experiments**: each eval set and dataset version is a dataset `ats-eval-<set>-v<version>`; each bench run is an experiment named by its run id, one row per case (result, reason, per-case metrics, link to the case trace). The report prints the experiment link.
- **Annotations**: "eval result" on each eval case trace; "recruiter decision" (HUMAN, confirmed/overturned, kind, new status; no names or notes) on an application's latest trace when a recruiter confirms or overturns an automatic shortlist or rejection. `Application.trace_id`/`trace_span_id` hold that trace.
- **Sessions/Projects**: `session.id` groups traces per application and per interview; the bench traces go to project `ats-evals`, the app to `ats`.
