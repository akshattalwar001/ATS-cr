# Why results are consistent

A single prompt asking a model to "interview me and score my answer" drifts: the questions come from general knowledge, "medium" means something different each run, and the same answer can get a different score with no record of why. This system removes each source of drift with a design decision. Where code can do a step, it does; the model handles only the steps that need judgement.

| Decision | Drift it removes | Where |
| --- | --- | --- |
| One shared difficulty rubric | The question writer and the grader reading "hard" differently | `DIFFICULTY_RUBRIC`, `agents/_shared.py` |
| Research runs as code before the model | Skipped searches, wrong searches, broken tool calls | `agents/preparation.py`, `tools.py` |
| One research channel | Later questions and grading drifting from the facts the interview started with | Research notes file |
| Schema-checked outputs | Missing fields, free text where a list is expected | `output_pydantic`, `unwrap()` |
| Checklist scoring in code | Scores that move run to run; scores nobody can explain | `_score_and_verdict()` |
| Typed hand-offs | Stages re-parsing formatted display text | Transcript dicts in `interview.py` |
| Automatic retries | One provider glitch ending a session | `kickoff()` |

## The scoring idea in one line

Asking a model for one overall number is the step where model graders are least consistent. Asking it whether a specific, concrete criterion is met is far easier to answer the same way twice. So the model checks boxes and code does the arithmetic: [scoring rules](../reference/scoring.md).

## What this doesn't prove yet

The design makes scores repeatable and explainable. It doesn't yet show they agree with expert human graders. The planned next step is a labeled set of 30 to 50 answers, re-checked on every prompt or model change.

Rationale for each decision: [architecture decision records](../adr/README.md).
