## Purpose

Phase 1 text-only command-line frontend that drives the shared interview flow via stdin/stdout, used to validate agent orchestration and the async follow-up loop before web UI work begins.

## Requirements

### Requirement: Text-Only CLI Entrypoint
The system SHALL provide a Phase 1 command-line interface that drives the full interview flow using only stdin for input and stdout for output, with no graphical UI and no voice input/output.

#### Scenario: Full interview runs via terminal I/O
- **WHEN** a user runs the CLI and provides company, role, and difficulty at the prompts
- **THEN** questions are printed to stdout and answers are read from stdin through to session end, with no UI or audio involved

### Requirement: Observable Async Follow-up in the CLI
The CLI SHALL demonstrate that follow-up question generation overlaps with the user answering the current question, such that the next question is available with no perceptible generation delay after the user submits an answer.

#### Scenario: Next question appears without delay
- **WHEN** the user submits an answer in the CLI and evaluation feedback is displayed
- **THEN** the next question is displayed immediately afterward, without a visible wait for question generation
