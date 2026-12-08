## ADDED Requirements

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
