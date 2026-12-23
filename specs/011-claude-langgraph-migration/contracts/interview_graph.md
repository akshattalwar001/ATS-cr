# Contract: interview graph (`app/interview/graph.py`)

```text
async run(agent: "preparation" | "followup" | "evaluation" | "overall", **inputs) -> dict
```

- One compiled `StateGraph`: `START -> router(agent) -> <node> -> END`. No checkpointer.
- Each node builds its prompt from the existing fragments in `agents/` (`STYLE_GUIDE`,
  `DIFFICULTY_RUBRIC`, `job_posting_block`, `personalisation_block`) and the same role, goal, task
  description and expected-output text the CrewAI agent used, then calls
  `claude_client.astructured(step, prompt, OutputModel, system=...)`.
- Output dicts keep today's shapes, e.g. preparation returns `{question, correct_answer, research_notes}`
  (research_summary bullets joined as today).

## Inputs per node (unchanged from the CrewAI tasks)

| Node | Step | Model tier | Receives |
|---|---|---|---|
| `preparation` | `interview_preparation` | strong | company, role, difficulty, job posting, masked candidate context, competency |
| `followup` | `interview_followup` | fast | previous question, company, role, difficulty, notes, job posting, masked context, competency |
| `evaluation` | `interview_evaluation` | strong | question, answer, reference answer, difficulty, notes. No posting, no resume. |
| `overall` | `interview_overall` | strong | company, role, difficulty, transcript of graded turns. No posting, no resume. |

## Engine boundary

`engine._run_preparation/_followup/_evaluation/_overall` keep their signatures, spans and
`ai_calls.timed` wrappers and call `graph.run(...)`. Tests that replace the `_run_*` functions are
unaffected. Failures raise to the engine, which keeps `status="error"` with `error_step` and `/retry`.

## Tracing and Phoenix

Unchanged boundaries: each engine step is one trace (`tracing.interview_span`, session
`interview-<id>`), each agent call an `invoke_agent` span from `_agent_span`, now with provider
`anthropic` and the model from `claude_client.model_for`. Inside it, `claude_client` adds the chat span
with token usage. Content is recorded only with `ATS_TRACING_CONTENT=1`, as today.
