# Research: Phoenix UI Integration

## R1. Client library
- **Decision**: official `arize-phoenix-client` (installed: 5.1.1). Verified methods on the installed package:
  `datasets.create_dataset/get_dataset/list`, `experiments.create/log_run/log_evaluation/get_experiment_url`,
  `spans.log_span_annotations/add_span_annotation`. `log_run` accepts a `trace_id`, linking an experiment row to its
  trace.
- **Rationale**: lets the bench record what it already measured, without Phoenix re-running anything
  (`run_experiment` would re-execute tasks).
- **Sources**: [arize-phoenix-client on PyPI](https://pypi.org/project/arize-phoenix-client),
  [client reference](https://arize-phoenix.readthedocs.io/projects/client/).

## R2. One module
- **Decision**: `app/phoenix_ui.py` is the only importer of `phoenix.client`; used by the bench and by the recruiter
  feedback hook. Off unless `ATS_PHOENIX_URL` is set and the client imports; `PHOENIX_API_KEY` passed when set.
  Every public function catches everything and returns a status string for reports.

## R3. Dataset per version
- **Decision**: Phoenix dataset name `ats-eval-<set>-v<version>`; created on first use; examples carry input summary,
  expected outcome, `case_id`, basis. Example ids mapped back by `case_id` in metadata.
- **Rationale**: experiments compare only identical cases; no destructive edits in Phoenix.

## R4. Experiments, runs, evaluations, annotations
- **Decision**: per run and set: `experiments.create(dataset_id, experiment_name=run_id, experiment_metadata=config)`;
  per case `log_run(output={result, reason}, start/end from the case span, trace_id, error for could_not_run)`, then
  `log_evaluation(name="result", label, score=1/0, explanation=reason)` and one scored evaluation per per-case metric.
  With tracing on, `spans.log_span_annotations` puts an "eval result" annotation (CODE) on each case root span.

## R5. Sessions and projects
- **Decision**: `session.id` = `interview-<id>` on interview step spans and `application-<id>` on application spans,
  named in `app/tracing.py` (neutral attribute, Phoenix groups by it). The evals CLI defaults
  `ATS_TRACING_SERVICE=ats-evals`, which also selects the Phoenix project.
- **Source**: [Phoenix sessions](https://arize.com/docs/phoenix/tracing/how-to-tracing/setup-tracing/setup-sessions).

## R6. Recruiter feedback
- **Decision**: new columns `Application.trace_id` (32 hex) and `Application.trace_span_id` (16 hex) set when the
  application's root span is open (`tracing.current_ids()`). Decision routes call
  `phoenix_ui.annotate_decision(app, kind, label, new_status)`, which posts a HUMAN annotation "recruiter decision" on
  that span from a daemon thread, so the request never waits.
