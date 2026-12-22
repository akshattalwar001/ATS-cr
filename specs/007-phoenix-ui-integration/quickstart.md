# Quickstart: Phoenix UI Integration

1. `pytest` passes offline (Phoenix client stubbed).
2. Phoenix running (spec 006 quickstart). In `.env`: `ATS_TRACING_ENDPOINT=http://localhost:6006/v1/traces` and
   `ATS_PHOENIX_URL=http://localhost:6006`.
3. `python -m evals run screening --sample 8` → the report prints a Phoenix experiment link; Phoenix **Datasets** shows
   `ats-eval-screening-v1` with an experiment named by the run id; each row links to its trace; the **ats-evals** project
   shows the case traces with an "eval result" annotation.
4. Run it again → a second experiment on the same dataset; compare them.
5. Re-score a job in the app, then overturn an automatic shortlist → the application's trace in project **ats** shows a
   "recruiter decision" annotation; **Sessions** shows `application-<id>` with both traces.
6. Stop Phoenix and repeat step 3 → same results and exit code; the report says Phoenix could not be updated.
