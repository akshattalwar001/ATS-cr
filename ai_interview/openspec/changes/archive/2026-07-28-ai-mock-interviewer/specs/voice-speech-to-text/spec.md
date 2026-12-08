## ADDED Requirements

### Requirement: Browser Microphone Recording
The system SHALL allow the user to record a spoken answer directly in the browser, capturing the audio as audio bytes.

#### Scenario: User records a spoken answer
- **WHEN** the user selects voice input mode and speaks into the microphone
- **THEN** the system captures the recorded audio as audio bytes for transcription

### Requirement: Transcription Reuses the Existing Answer Pipeline
The system SHALL transcribe recorded audio to text using a speech-to-text engine and pass the resulting text into the same answer-evaluation pipeline used for typed answers, without any changes to agent or evaluation logic.

#### Scenario: Spoken answer is evaluated like a typed answer
- **WHEN** a user's spoken answer is transcribed to text
- **THEN** that text is submitted to the Evaluation agent exactly as a typed answer would be, producing feedback of equivalent quality
