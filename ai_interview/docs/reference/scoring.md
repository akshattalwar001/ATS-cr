# Scoring rules

The model never chooses a number. It marks each criterion met or not met; code computes everything below.

## Per answer

```text
score   = round(100 × criteria_met ÷ criteria_total)
verdict = correct            if score ≥ 75
          partially_correct  if score ≥ 40
          incorrect          otherwise
```

Source: `_score_and_verdict()` and `_VERDICT_BANDS` in `agents/evaluation.py`.

Because there are 3 to 6 criteria, only these scores can occur:

| Criteria | Possible scores |
| --- | --- |
| 3 | 0, 33, 67, 100 |
| 4 | 0, 25, 50, 75, 100 |
| 5 | 0, 20, 40, 60, 80, 100 |
| 6 | 0, 17, 33, 50, 67, 83, 100 |

Example from a recorded run: 1 of 5 criteria met gives 20, which is incorrect.

## Per session

| Value | Rule |
| --- | --- |
| Verdict tally | Count of each verdict across answered questions |
| Average score | `round(sum of scores ÷ questions answered)`; Python rounds halves to the nearest even number, so 62.5 becomes 62 |
| Readiness | 75 and above: Interview ready · 55 to 74: Nearly there · 35 to 54: Needs practice · below 35: Early stage |

Source: `_tally()`, `_average_score()`, `_readiness()` and `_READINESS_BANDS` in `agents/overall_evaluation.py`.

No session values are computed when the candidate ends before answering anything.
