## ADDED Requirements

### Requirement: Consistent Output Style
The system SHALL apply a shared style guide (professional, concise,
encouraging tone) and a bounded, fixed LLM sampling temperature to every
Preparation, Follow-up, and Evaluation call, so output tone and structure do
not drift across runs or between the three teams. The system SHALL require
Evaluation's `evaluation` output to follow a fixed structure, in order:
Verdict, Strengths, Gaps, Suggestion.

#### Scenario: Evaluation follows the fixed rubric
- **WHEN** the Evaluation agent produces feedback for a submitted answer
- **THEN** the `evaluation` text presents a verdict, strengths, gaps, and a
  concrete suggestion, in that order

#### Scenario: Bounded temperature applied to every agent call
- **WHEN** Preparation, Follow-up, or Evaluation calls its LLM
- **THEN** the call uses an explicit, low, fixed sampling temperature rather
  than an unset provider default
