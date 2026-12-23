# Contract: processing graph (`app/orchestration/processing.py`)

## Entry points (in `app/pipeline.py`)

```text
process_application(app_id)                # unchanged signature; the ONLY route into scoring
    -> deletes any old checkpoint, sets processing_state="running", runs the graph from `read`
resume_application(app_id, actor)          # continues an unfinished run from its checkpoint
    -> refused (returns False) if a run for app_id is active; audits processing_resumed
resume_unfinished()                        # startup, background thread: first delete orphan checkpoints (no app, or app
                                           # not running), then resume_application(id, "system") for each running row,
                                           # one at a time, oldest first
```

Both run inside `ai_calls.for_application(app_id)` and `tracing.application_span(app_id)` as today.

## Nodes, in order

| Node | Does (same as today's `_process` stage) | Writes state |
|---|---|---|
| `read` | `extract_text`, store `resume_text`; on failure: review + fail rest + jump to `finish` | — |
| `scoring` | mask, `rule_score`, optional `llm_score`, contact fields, `decide` / `MIN_WORDS` | `masked`, `score`, `breakdown`, `explanation`, `knocked_out` |
| `screening` | `collect_findings` with per-check progress, `store_and_decide` in a savepoint, error handling | — |
| `decisions` | `shortlisting.apply` in a savepoint, `shortlist_error` audit, progress mark | — |
| `review` | `generate_review`, `scored` audit, progress `done` | — |
| `finish` | `processing_state="done"`, delete checkpoint | — |

Each node opens its own DB session, loads the application, commits at the end. A node that finds the
application deleted ends the run (`finish`, which then finds nothing to update).

## Checkpoint rules

- Thread id `application-<id>`; saver from `orchestration.checkpoints.saver()`.
- State contains masked text only. `resume_text` is read from the DB inside `screening`.
- After a crash, `_record_crash` marks unfinished stages failed as today; `processing_state` stays
  `running`. A resume never calls `progress.init()`: finished stages keep their state, and each node it
  re-runs re-marks its own stages as it starts.
- Unreadable checkpoint: delete it, audit `processing_restarted`, run from `read`.
- Finished nodes never re-run on resume (LangGraph skips completed nodes), so an automated decision and its
  audit row are written at most once per run. The `screening` and `decisions` nodes reload the application
  and apply today's rules to its current state, so a recruiter decision made while the run was stopped is
  left alone, exactly as on a re-score.

## Tracing and Phoenix

- The whole run (new or resumed) sits under `tracing.application_span(app_id)`, so its session id is
  `application-<id>` in Phoenix and a resumed run joins the same Session.
- Each node opens its stage span exactly as today (`ats.stage.*`, `ats.check.*`); every Claude call
  inside is an `ai_span` with provider `anthropic`, model and usage.
- At the start of every run, new or resumed, `Application.trace_id/trace_span_id` are set to that run's
  root span, so the recruiter-decision annotation (specs/007) goes to the latest trace.

## Guarantees

- For the same input and stubbed AI, application fields and audit rows equal today's `_process` output.
- At most one active run per application (in-process registry with a lock).
- No node sets `Application.status` other than through `store_and_decide` and `shortlisting.apply`.
