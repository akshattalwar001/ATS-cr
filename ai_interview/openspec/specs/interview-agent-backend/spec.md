## Purpose

Frontend-agnostic multi-agent backend that orchestrates the three collaborating agent teams (Preparation, Follow-up, Evaluation) and the shared interview state machine, so any frontend (CLI, web UI) drives an identical interview flow through one set of backend functions.

## Requirements

### Requirement: Preparation Team Contract
The system SHALL provide a Preparation agent that accepts `company`, `role`, and `difficulty` as inputs, uses a web-search tool to research company-specific interview information, and returns a `question` (the first interview question) and a `correct_answer` (the reference answer used for evaluation). The Preparation agent SHALL run exactly once, at interview setup.

#### Scenario: Preparation produces the first question and reference answer
- **WHEN** the interview is set up with a company, role, and difficulty
- **THEN** the Preparation agent returns a `question` and a `correct_answer`, and no interview question is shown to the user before this completes

### Requirement: Follow-up Team Contract
The system SHALL provide a Follow-up agent that accepts the previous `question`, `company`, `role`, and `difficulty` as inputs, generates a context-aware follow-up question adapted in tone/complexity to user progress, and returns a `question` and a `correct_answer`. The Follow-up agent SHALL be invoked asynchronously, started as soon as the current question is shown to the user, and awaited only when the next question is actually needed (after evaluation of the current answer completes).

#### Scenario: Follow-up runs in the background while the user answers
- **WHEN** the current question is shown to the user
- **THEN** the Follow-up agent begins generating the next question immediately, without blocking the user's ability to submit an answer to the current question

#### Scenario: Follow-up result is ready without additional wait
- **WHEN** the user submits an answer and evaluation feedback is shown
- **THEN** the next question (previously prepared by the Follow-up agent) is available immediately, with no additional generation delay

### Requirement: Evaluation Team Contract
The system SHALL provide an Evaluation agent that accepts the user's `answer`, the `correct_answer`, and the `question`, analyzes the answer for correctness, completeness, and relevance, and returns an `evaluation` containing a qualitative assessment and constructive feedback.

#### Scenario: Evaluation scores a submitted answer
- **WHEN** the user submits an answer to the current question
- **THEN** the Evaluation agent returns an `evaluation` that assesses the answer against the `correct_answer` and includes suggestions for improvement

### Requirement: Seven-Step Interview State Machine
The system SHALL implement the interview flow as a shared state machine with exactly these steps: Setup, Prep, Start, Answer, Feedback, Loop, End. This state machine SHALL be implemented once and reused by every frontend.

#### Scenario: Full interview loop executes in order
- **WHEN** a user completes setup and answers a question
- **THEN** the system proceeds Setup → Prep → Start → Answer → Feedback → Loop, returning to Answer for the next question, until the user ends the session (End)

### Requirement: Frontend-Agnostic Backend
The system SHALL expose the Preparation, Follow-up, and Evaluation agents and the interview state machine as callable functions independent of any specific frontend, such that a CLI frontend and a web UI frontend invoke the identical backend functions with no duplicated or frontend-specific interview logic.

#### Scenario: CLI and web UI share backend logic
- **WHEN** the same company/role/difficulty/answer inputs are supplied via the CLI and via the web UI
- **THEN** both frontends produce equivalent questions, reference answers, and evaluations by calling the same backend functions

### Requirement: LLM Provider Dependency
The system SHALL authenticate to Groq's API using `GROQ_API_KEY` for all three agent teams (Preparation, Follow-up, Evaluation). The system SHALL NOT require `ANTHROPIC_API_KEY` or any Anthropic API access to run.

#### Scenario: Interview runs without Anthropic credentials
- **WHEN** `GROQ_API_KEY` and `TAVILY_API_KEY` are set and `ANTHROPIC_API_KEY` is absent from the environment
- **THEN** all three agent teams run successfully and a full interview completes end to end

#### Scenario: Missing Groq credentials fails clearly
- **WHEN** `GROQ_API_KEY` is not set in the environment
- **THEN** attempting to run any agent team raises a clear, diagnosable error identifying the missing credential, before any network call is attempted

### Requirement: Consistent Output Style
The system SHALL apply a shared style guide (professional, concise, encouraging tone) and a bounded, fixed LLM sampling temperature to every Preparation, Follow-up, and Evaluation call, so output tone and structure do not drift across runs or between the three teams. The system SHALL require Evaluation's `evaluation` output to follow a fixed structure, in order: Verdict, Strengths, Gaps, Suggestion.

#### Scenario: Evaluation follows the fixed rubric
- **WHEN** the Evaluation agent produces feedback for a submitted answer
- **THEN** the `evaluation` text presents a verdict, strengths, gaps, and a concrete suggestion, in that order

#### Scenario: Bounded temperature applied to every agent call
- **WHEN** Preparation, Follow-up, or Evaluation calls its LLM
- **THEN** the call uses an explicit, low, fixed sampling temperature rather than an unset provider default
