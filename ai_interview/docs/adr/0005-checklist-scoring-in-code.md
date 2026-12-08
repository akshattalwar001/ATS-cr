# 0005. Score from a checklist, computed in code

- Status: Accepted
- Date: 2026-08-10

## Context

Evaluation first asked the model for a 0 to 100 score directly. One holistic number is the judgement model graders are least consistent at, and the UI showed it with more confidence than it deserved: nobody could say why an answer got 62 and not 75.

## Decision

The evaluator derives 3 to 6 concrete criteria from the reference answer and marks each met or not met. Code computes `score = round(100 × met ÷ total)` and the verdict from fixed bands (75 and above correct, 40 to 74 partially correct, below 40 incorrect). At session end, code also computes the tally, average and readiness band before the report agent writes its narrative. The UI shows the checklist under every score.

## Consequences

- The same checklist always gives the same score, and every score has a visible reason.
- Scores are coarse (for example 0, 20, 40, 60, 80, 100 with 5 criteria). That is the cost of explainability.
- Consistency is designed in but not yet measured against human graders; a labeled answer set is the planned next step.
