## Purpose

Phase 2 chat-style Streamlit web frontend that reuses the same backend logic as the CLI — setup form, chat/question-answer display, text/voice input toggle, persistent session state, and status feedback around agent calls.

## Requirements

### Requirement: Setup Form
The web UI SHALL provide a form for the user to enter company, role, and difficulty before the interview begins.

#### Scenario: User configures an interview session
- **WHEN** the user opens the web UI
- **THEN** they can enter company, role, and difficulty and submit to start the interview

### Requirement: Chat-Style Question/Answer Display
The web UI SHALL display the interview as a conversation, showing each question and the user's corresponding answer in order.

#### Scenario: Conversation history is visible
- **WHEN** the user has answered one or more questions
- **THEN** the UI shows each prior question and answer in a chat-style history alongside the current question

### Requirement: Text/Voice Input Mode Toggle
The web UI SHALL let the user choose between typing an answer and speaking an answer.

#### Scenario: User switches input mode
- **WHEN** the user selects voice mode instead of text mode
- **THEN** the UI presents a microphone control instead of (or in addition to) a text input field

### Requirement: Persistent Session State
The web UI SHALL persist the current question, its reference answer, the chat history, and any pending follow-up question across user interactions, such that these values are not lost when the UI framework re-runs or re-renders in response to user actions.

#### Scenario: State survives a UI rerun
- **WHEN** the user submits an answer, triggering a UI rerender
- **THEN** the current question, reference answer, chat history, and pending follow-up question remain intact and correct after the rerender

### Requirement: Status Feedback During Agent Calls
The web UI SHALL show status feedback (e.g. loading, error, or success indicators) while backend agent calls are in progress or have completed.

#### Scenario: User sees a loading indicator during evaluation
- **WHEN** the user submits an answer and the Evaluation agent is processing it
- **THEN** the UI shows a loading indicator until feedback is available, and an error indicator if the call fails
