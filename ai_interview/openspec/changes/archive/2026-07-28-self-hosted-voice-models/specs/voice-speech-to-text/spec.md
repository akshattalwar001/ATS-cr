## MODIFIED Requirements

### Requirement: Transcription Reuses the Existing Answer Pipeline
The system SHALL transcribe recorded audio to text using a self-hosted speech-to-text model reached over HTTP, and pass the resulting text into the same answer-evaluation pipeline used for typed answers, without any changes to agent or evaluation logic.

#### Scenario: Spoken answer is evaluated like a typed answer
- **WHEN** a user's spoken answer is transcribed to text
- **THEN** that text is submitted to the Evaluation agent exactly as a typed answer would be, producing feedback of equivalent quality

#### Scenario: Transcription service is unreachable
- **WHEN** the user submits a recorded answer and the speech-to-text service cannot be reached
- **THEN** the UI displays a clear error indicating transcription is unavailable, the recording is NOT submitted to the Evaluation agent, and the user may retry or switch to text input

#### Scenario: Transcription returns no speech
- **WHEN** the speech-to-text service responds successfully but the transcript is empty
- **THEN** the UI prompts the user to record again and does NOT submit an empty answer to the Evaluation agent
