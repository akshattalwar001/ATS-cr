## Purpose

Optional/bonus synthesis of interview question text into spoken audio played back in the web UI, enabling a voice-only or hybrid text-and-voice interview experience without blocking core functionality if unavailable.

## Requirements

### Requirement: Spoken Question Playback (Bonus)
The system MAY synthesize interview question text into spoken audio using a self-hosted text-to-speech model reached over HTTP, and play it back in the web UI, enabling a voice-only or hybrid text-and-voice interview experience. This capability is optional/stretch and its absence SHALL NOT block core interview functionality.

#### Scenario: Question is read aloud
- **WHEN** a new question is shown in the web UI and text-to-speech is enabled
- **THEN** the system plays synthesized audio of the question text through the UI's audio playback control

#### Scenario: Text-to-speech is unavailable
- **WHEN** the text-to-speech engine is unavailable or disabled
- **THEN** the interview continues normally using text display only, with no functional impact on question generation, answering, or evaluation

#### Scenario: The same question is re-rendered
- **WHEN** the UI re-renders while the current question is unchanged
- **THEN** the system SHALL NOT re-synthesize or replay audio for that question
