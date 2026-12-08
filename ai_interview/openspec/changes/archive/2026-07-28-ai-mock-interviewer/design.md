## Context

This is a greenfield build (no existing specs in this repo). The playbook that defines the project fixes the architecture, the three-agent-team contracts, the 7-step interview flow, and the two-phase (CLI-then-UI) build order, but explicitly leaves the technology stack open for research and justification. The design below fixes the architecture per the playbook and records the stack decisions made for this change.

Stakeholders: the intern/engineer building the system, and a team lead who must sign off on the chosen stack before heavy implementation.

Constraints carried over from the proposal:
- The backend must be frontend-agnostic: CLI and web UI call the same agent functions.
- Follow-up question generation must be asynchronous and must overlap with the user answering the current question.
- Every question (from Preparation or Follow-up) must ship with its own reference answer so Evaluation always has something to grade against.
- Voice input must reuse the existing text pipeline with only a transcription step added — no backend changes for voice.

## Goals / Non-Goals

**Goals:**
- Stand up a single agent backend implementing the Preparation, Follow-up, and Evaluation teams with the exact input/task/return contracts from the proposal.
- Prove the async follow-up performance trick end-to-end: the next question is ready before the user finishes answering the current one.
- Ship a working CLI (Phase 1) before any UI work, per the fixed build order.
- Ship a chat-style web UI (Phase 2) that reuses the CLI's backend logic unchanged, with correct session-state persistence.
- Add speech-to-text so users can answer by voice, with zero changes to agent/evaluation logic.
- Add text-to-speech as an optional bonus.
- Select and document a concrete tech stack for each open layer (agent framework, LLM provider, web-search tool, UI framework, STT, TTS, deployment).

**Non-Goals:**
- Multi-user accounts, auth, or persistence beyond a single session (no database requirement).
- Production-grade scaling, rate-limiting, or multi-tenant deployment.
- Support for languages/accents beyond what the chosen STT provider offers out of the box.
- A mandated agent framework, LLM, UI, or speech engine — this design records one reasonable, justified choice per layer, not "the only correct" choice.

## Decisions

### Agent orchestration framework: Claude Agent SDK (Python)
The Claude Agent SDK is Anthropic's own first-party SDK for building agentic loops around Claude — it gives native, well-supported tool-use, async execution, and multi-turn agent orchestration without a third-party framework's abstractions or lock-in, and it pairs directly with the chosen LLM provider (Claude) with no adapter layer. Each of the three "teams" (Preparation, Follow-up, Evaluation) is implemented as its own agent loop / tool-using function built on the SDK, rather than as a CrewAI-style `Crew`/`Task` object — the "team" concept from the playbook is a naming/organizational convention over these SDK-based functions, not a framework primitive. Alternatives considered: CrewAI (nice `agents+tasks+crews` vocabulary but adds a third-party abstraction and lock-in on top of Claude that isn't needed here) and LangGraph (more powerful graph orchestration than three independent, largely-linear teams require). Rejected raw function-calling with no SDK — the Agent SDK already provides the async tool-calling and orchestration primitives needed, first-party and maintained by Anthropic.

### LLM provider: Anthropic Claude (via API)
Used for question generation, reference-answer generation, and answer evaluation across all three teams. Chosen for strong reasoning/evaluation quality, mature tool-use support, and prompt caching (keeps repeated context — role/company/difficulty — cheap across the Preparation → Follow-up → Evaluation chain). Runner-up: OpenAI GPT models — comparable quality, kept as a documented fallback since the agent framework is not tied to one provider.

### Web-search tool: Tavily Search API
Purpose-built for LLM-agent tool calling (structured, LLM-friendly results), simple integration as a tool registered with the Claude Agent SDK, and reasonable free/dev tier for company-specific research lookups. Runner-up: Google Programmable Search — richer results but heavier integration and stricter quota/cost model for this scope.

### UI framework: Streamlit
Fast to build a chat-style prototype with built-in session-state (`st.session_state`) that solves the "#1 web-UI gotcha" (script rerun wiping state) called out in the playbook, and has native widgets for audio recording/playback. Runner-up: a React + FastAPI split — better for a production-grade frontend, but slower to ship for this scope and duplicates state management the backend already owns.

### Speech-to-Text: Vosk (offline, open-source)
Switched from the originally planned Whisper API (revised during M4 implementation) because no OpenAI key was available. Vosk runs fully offline via a small (~50MB) local model — no API key, no per-request cost, no network dependency, and light enough hardware requirements (~1-2GB RAM, CPU-only) to run on any dev machine. Trade-off: noticeably lower accuracy than Whisper on a small model (occasional single-word misrecognitions in testing), acceptable for this scope. Runner-up: browser-native Web Speech API — also free and zero-latency but inconsistent cross-browser support; Vosk was chosen instead for more consistent, testable server-side behavior.

### Text-to-Speech (bonus): browser-native `SpeechSynthesis`
Switched from the originally planned ElevenLabs (revised during M5 implementation) because no ElevenLabs key was available -- same reasoning as the Vosk switch for STT. Zero-key, zero-cost, runs entirely client-side via a small injected script, and gracefully no-ops in browsers without support (satisfying the "TTS unavailable" requirement by construction). Trade-off: noticeably more robotic voice than ElevenLabs would have provided. A "Read questions aloud" checkbox lets the user disable it entirely.

### API serving / deployment: FastAPI backend around the Agent SDK, deployed as a single container
The agent backend is exposed as a REST API (FastAPI) so both the CLI (Phase 1, calling the Python functions directly in-process) and the web UI (Phase 2, calling the same functions in-process from Streamlit) share one Python package — no network hop is required between UI and backend since both run in the same process/deployment for this scope. This keeps "backend is frontend-agnostic" true (same functions, two entrypoints) without over-engineering a separate deployed service before it's needed.

### Async execution model: asyncio task for Follow-up
`followupTeam.run(...)` is scheduled as an `asyncio.create_task(...)` immediately after the current question is shown, and is `await`-ed only when the loop needs the next question (after Evaluation returns feedback for the current answer). This is the literal implementation of the pseudocode in the playbook's §5.3 skeleton.

## Risks / Trade-offs

- [Async follow-up work is not actually async-safe if the web-search or LLM client used inside the Follow-up Team blocks the event loop] → Mitigation: require all tool calls used by the Follow-up Team to use async HTTP clients (e.g. `httpx.AsyncClient`), verified in Phase 1 CLI testing before Phase 2 begins.
- [Streamlit's rerun model can still silently drop state if a value is stored outside `st.session_state`] → Mitigation: centralize all persisted values (current question, reference answer, chat history, pending follow-up task) in one `SessionState` dataclass stored in `st.session_state`, reviewed explicitly in Phase 2 code review.
- [Running backend logic in-process with Streamlit blurs the "REST API" goal from the playbook] → Mitigation: keep the agent backend as a separate importable package with a clean function-call interface; a REST wrapper (FastAPI) can be added later without touching agent/team code, satisfying "ideally exposable as a REST API" without requiring it on day one.
- [STT/TTS vendor costs or rate limits could block demoing] → Mitigation: document fallback options (browser-native APIs) in the README so voice features degrade gracefully rather than blocking the milestone.
- [Team-lead sign-off requirement (playbook §9.2 rule 3) is a process step, not a technical one] → Mitigation: flag in tasks.md as an explicit checkpoint before Phase 2 work begins.

## Migration Plan

Not applicable — this is a new, standalone project with no prior version to migrate from or roll back to.

## Open Questions

- ~~Should the FastAPI REST wrapper be built now...~~ **Resolved: deferred.** Both `cli.py` and `app.py` call the backend in-process; no second, out-of-process consumer exists yet to justify the wrapper. See README's "FastAPI REST wrapper: deferred" section.
- Confirm data-governance approval for using Anthropic Claude, Tavily, Vosk, and browser-native SpeechSynthesis with company-specific interview content (playbook §9.2 rule 2). **Still open — pending user/team confirmation.**
- ~~Final call on whether Phase 2 stays single-process...~~ **Resolved: single-process**, as a direct consequence of deferring the FastAPI wrapper above.
