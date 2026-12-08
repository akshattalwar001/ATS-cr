# Agents and output schemas

Each agent is a single-agent CrewAI crew in `agents/`. Agents don't call each other; the interview engine passes typed data between them. Every output is validated against a Pydantic model through CrewAI's `output_pydantic`, and every call goes through `kickoff()` for retries.

## The four agents

| Agent | Runs | Reads | Writes | Model tier |
| --- | --- | --- | --- | --- |
| Preparation (`preparation.py`) | Once, at session start | Two Tavily searches, run as code before the model | First question, reference answer, research notes file | `preparation` |
| Follow-up (`followup.py`) | In the background when each question is shown | Previous question, research notes | Next question and reference answer | `followup` |
| Evaluation (`evaluation.py`) | After each answer | Question, reference answer, answer, research notes, difficulty rubric | Checklist and feedback; code adds score and verdict | `evaluation` |
| Overall report (`overall_evaluation.py`) | Once, when the session ends with at least one answer | Transcript, plus tally and average computed by code | Session narrative; code adds the numbers | `evaluation` |

Prompts delimit every input with XML tags, for example `<question>`, `<difficulty_tier>`, `<research_notes>`.

## Schemas

### `PreparationOutput`

| Field | Type | Notes |
| --- | --- | --- |
| `question` | str | |
| `correct_answer` | str | Reference answer |
| `research_summary` | list[str] | 3 to 6 bullets (prompted); written to the notes file, not returned |

### `FollowupOutput`

| Field | Type |
| --- | --- |
| `question` | str |
| `correct_answer` | str |

### `EvaluationOutput`

| Field | Type | Constraint |
| --- | --- | --- |
| `headline` | str | One sentence, at most 12 words (prompted) |
| `criteria` | list[`Criterion`] | 3 to 6 items, each `{criterion: str, met: bool}` |
| `strengths` | list[str] | At most 5; 2 to 3 prompted |
| `gaps` | list[str] | At most 5; 2 to 3 prompted |
| `suggestion` | str | One concrete improvement |

Added by code: `score` (int, 0 to 100) and `verdict` (`correct`, `partially_correct`, `incorrect`). See [scoring](scoring.md).

### `OverallEvaluationOutput`

| Field | Type | Constraint |
| --- | --- | --- |
| `headline` | str | |
| `overall_verdict` | str | 2 to 3 sentences citing the tally |
| `key_strengths` | list[str] | At most 4 |
| `key_areas_to_improve` | list[str] | At most 4 |
| `recommendation` | str | |

Added by code: `average_score`, `readiness`, `question_count`, `verdict_counts`. If this agent fails, the engine substitutes a fallback with `headline` "Summary unavailable".

## Difficulty rubric

All three question and grading agents insert the same text from `DIFFICULTY_RUBRIC` in `agents/_shared.py`:

| Level | Meaning |
| --- | --- |
| Easy | One well-known, self-contained concept; a textbook answer is a full pass. |
| Medium | Two or three concepts, or a familiar concept in a realistic scenario; expects a reasonable assumption and at least one tradeoff or edge case. |
| Hard | Open-ended, system-scale, several valid approaches; expects tradeoffs and edge cases unprompted, with design choices justified. |
