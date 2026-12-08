## Why

Interview prep today suffers from information overload, shallow (passive) review, a confidence gap from lack of practice under pressure, and limited access to real mock interviews (costly, hard to schedule). An AI-powered, multi-agent mock interviewer removes the cost and scheduling friction, personalizes practice to a target company/role/difficulty, and supports both text and voice so users can rehearse spoken answers realistically.

## What Changes

- Introduce a frontend-agnostic **agent backend** that orchestrates three collaborating agent teams — Preparation, Follow-up, Evaluation — each with a fixed input/task/return contract.
- Implement the 7-step interview state machine (Setup → Prep → Start → Answer → Feedback → Loop → End) as shared logic reused by every frontend.
- Require **async follow-up generation**: the Follow-up Team must run in the background while the user answers the current question, so the next question is ready with no wait.
- Ship a **Phase 1 CLI** (text-only, stdin/stdout) to validate the agent orchestration and async loop before any UI work starts.
- Ship a **Phase 2 web UI** (chat-style) reusing the same backend, with setup form, chat display, text/voice toggle, persistent session state, audio playback, and status feedback.
- Add **voice input (Speech-to-Text)**: browser mic recording → transcription → text handed to the existing backend unchanged.
- Add optional **voice output (Text-to-Speech)** bonus: question text → synthesized audio played in the UI.
- Research and select the technology stack (agent framework, LLM provider, web-search tool, UI framework, STT engine, TTS engine, API serving/deployment) and document rationale in the README; this is an open decision, not fixed by the architecture.

## Capabilities

### New Capabilities
- `interview-agent-backend`: The three agent teams (Preparation, Follow-up, Evaluation) with their fixed input/task/return contracts, the shared 7-step interview flow/state machine, async execution of the Follow-up Team, and exposure of this logic as a frontend-agnostic service (e.g. REST API).
- `interview-cli`: Phase 1 text-only command-line frontend that drives the shared interview flow via stdin/stdout, used to validate agent orchestration and the async loop before UI work begins.
- `interview-web-ui`: Phase 2 chat-style web frontend reusing the same backend logic — setup form, chat/question-answer display, text/voice input toggle, persistent session state (current question, reference answer, chat history, pending follow-up), audio playback, and status feedback.
- `voice-speech-to-text`: Browser microphone recording, transcription of spoken answers to text via an STT engine, and handoff of that text into the existing answer-evaluation pipeline with no backend changes.
- `voice-text-to-speech`: Optional/bonus synthesis of interview question text into spoken audio played back in the UI.

### Modified Capabilities
(none — this is a new project with no existing specs)

## Impact

- New codebase: `mock_interviewer/` with `agents/` (preparation, followup, evaluation), `tools` (web-search tool registration), shared `interview` flow/state machine, `cli` entrypoint (Phase 1), `app` web entrypoint (Phase 2), `.env` for API keys (never committed), and a `README.md` documenting the chosen stack and rationale.
- New external dependencies to be selected during stack research: an agent/orchestration framework, an LLM provider, a web-search API, a UI framework, an STT engine, and optionally a TTS engine.
- Requires provisioning of API keys/credentials for the chosen LLM provider, web-search tool, and speech services.
