## 1. M0 — Stack, Setup & Sign-off

- [x] 1.1 Initialize the `mock_interviewer/` project structure (`agents/`, `tools.*`, `interview.*`, `cli.*`, `app.*`, `.env`, `README.md`) per design.md's project layout.
- [x] 1.2 Install and configure the Claude Agent SDK (Python), Anthropic API access, Tavily API access, and add `.env` to `.gitignore`.
- [x] 1.3 Write a "hello agent" smoke test: one Claude Agent SDK call and one Tavily web-search call both succeed.
- [x] 1.4 Document the tech-stack decisions (agent framework, LLM provider, web-search tool, UI framework, STT, TTS, deployment) and rationale in `README.md`'s "Tech Stack & Rationale" section, per design.md.
- [x] 1.5 Get team-lead sign-off on the chosen stack before proceeding to heavy implementation (playbook §9.2 rule 3).

## 2. M1 — Agent Teams (interview-agent-backend)

- [x] 2.1 Implement the Preparation agent: accepts `company`, `role`, `difficulty`; calls the web-search tool; returns `question` and `correct_answer`.
- [x] 2.2 Implement the Follow-up agent: accepts previous `question`, `company`, `role`, `difficulty`; returns `question` and `correct_answer`; implement as an `asyncio.create_task(...)` per design.md's async execution model.
- [x] 2.3 Implement the Evaluation agent: accepts user `answer`, `correct_answer`, `question`; returns a qualitative `evaluation` with feedback.
- [x] 2.4 Verify each agent is individually callable and returns exactly the fields specified in `specs/interview-agent-backend/spec.md`.
- [x] 2.5 Implement the shared 7-step interview state machine (Setup→Prep→Start→Answer→Feedback→Loop→End) as frontend-agnostic logic, per the playbook §5.3 skeleton.

## 3. M2 — CLI Loop (interview-cli)

- [x] 3.1 Implement the Phase 1 CLI entrypoint (`cli.*`) reading from stdin and writing to stdout, with no UI or voice.
- [x] 3.2 Wire the CLI to the shared interview state machine and the three agents.
- [x] 3.3 Verify the full flow (setup → question → answer → feedback → next question → ... → end) runs end-to-end in the terminal.
- [x] 3.4 Verify the async follow-up: confirm the next question is available with no perceptible generation delay after an answer is submitted (per `specs/interview-cli/spec.md`).
- [x] 3.5 Verify all tool calls used inside the Follow-up agent use async-safe clients (e.g. `httpx.AsyncClient`) so the background task doesn't block the event loop.

## 4. M3 — Web UI (interview-web-ui)

- [x] 4.1 Implement the Phase 2 Streamlit web entrypoint (`app.*`) reusing the same backend functions as the CLI — no duplicated interview logic.
- [x] 4.2 Build the setup form (company, role, difficulty).
- [x] 4.3 Build the chat-style question/answer display.
- [x] 4.4 Build the text/voice input-mode toggle (voice wiring completed in M4).
- [x] 4.5 Centralize all persisted values (current question, reference answer, chat history, pending follow-up task) in a single `SessionState` dataclass stored in `st.session_state`, per design.md's mitigation for the rerun/state-loss risk.
- [x] 4.6 Add status feedback (loading/error/success) around agent calls.
- [x] 4.7 Verify state survives UI reruns triggered by user interactions (per `specs/interview-web-ui/spec.md`).

## 5. M4 — Voice: Speech-to-Text (voice-speech-to-text)

- [x] 5.1 Add browser microphone recording in the web UI, producing audio bytes.
- [x] 5.2 Integrate Vosk (offline, no API key) to transcribe recorded audio to text.
- [x] 5.3 Route transcribed text into the existing answer pipeline with no changes to agent/evaluation logic.
- [x] 5.4 Verify a spoken answer produces feedback of equivalent quality to a typed answer (per `specs/voice-speech-to-text/spec.md`).

## 6. M5 — Bonus: Text-to-Speech (voice-text-to-speech)

- [x] 6.1 Integrate the browser-native `SpeechSynthesis` fallback (no ElevenLabs key available) to synthesize question text to audio.
- [x] 6.2 Add audio playback of synthesized questions in the web UI.
- [x] 6.3 Verify the interview continues normally with text only if TTS is unavailable or disabled (per `specs/voice-text-to-speech/spec.md`).

## 7. M6 — Docs, Deployment & Demo

- [x] 7.1 Finalize `README.md`: setup instructions, tech-stack rationale, architecture diagram, and how to run both the CLI and web UI.
- [x] 7.2 Confirm a new person can clone the repo and run it from the README alone.
- [x] 7.3 Decide and document whether the FastAPI REST wrapper is built now or deferred (per design.md's open question), and implement if in scope.
- [x] 7.4 Confirm data-governance approval for Anthropic Claude, Tavily, Vosk, and browser-native SpeechSynthesis usage with company-specific interview content.
- [ ] 7.5 Record a short end-to-end demo (text and voice) for milestone acceptance.
