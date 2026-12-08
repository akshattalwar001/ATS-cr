## Why

The project no longer has Anthropic Claude API access, so the three agent teams
(Preparation, Follow-up, Evaluation) — currently built entirely on
`claude_agent_sdk` against `ANTHROPIC_API_KEY` — can no longer run. The user
wants to replace both the LLM provider (Groq's free-tier API) and the agent
framework (CrewAI, in place of the hand-rolled `claude_agent_sdk` loops), so
the backend is free to run and no longer tied to a single vendor's SDK.

## What Changes

- Replace the `claude_agent_sdk` `query()`/`ClaudeAgentOptions` agent loops in
  `agents/preparation.py`, `agents/followup.py`, and `agents/evaluation.py`
  with CrewAI `Agent`/`Task`/`Crew` constructs — one crew per team, same
  external `run(...)` function signatures and return shapes as today.
- Point every CrewAI agent's LLM at Groq's API (CrewAI routes LLM calls
  through LiteLLM, which has native Groq support) instead of Anthropic Claude
  models.
- Replace the Tavily `web_search` tool registration in `tools.py` (currently
  built on `claude_agent_sdk`'s `create_sdk_mcp_server`/`@tool`) with a
  CrewAI-compatible tool wrapping the same `AsyncTavilyClient` call, attached
  only to the Preparation crew/agent — Follow-up and Evaluation still never
  get web-search access.
- Replace the research-notes handoff currently done via the SDK's `Write`/
  `Read` filesystem tools with plain Python file I/O outside the agent loop:
  Preparation's task output includes the notes content, which is written to
  disk directly; Follow-up/Evaluation read that file directly and pass its
  contents into their task prompt as context.
- Update `requirements.txt` (drop `claude-agent-sdk`, add `crewai`),
  `.env.example` (drop `ANTHROPIC_API_KEY`, add `GROQ_API_KEY`),
  `smoke_test.py`'s connectivity check, `launch.bat`'s setup message, and both
  README files' setup instructions / architecture diagram / tech-stack
  rationale to reflect Groq + CrewAI.
- **BREAKING**: `ANTHROPIC_API_KEY` is no longer read anywhere in the project;
  `GROQ_API_KEY` is required instead. Existing `.env` files must be updated
  before the app will run.

This is an implementation/infrastructure swap only — no user-facing interview
behavior changes.

## Capabilities

### New Capabilities

None — no new user-facing capability is introduced.

### Modified Capabilities

- `interview-agent-backend`: adds a requirement covering which credentials
  the backend depends on — `GROQ_API_KEY` is now required and
  `ANTHROPIC_API_KEY` is no longer read anywhere. This is the one
  externally-visible, testable behavior change in this proposal; the
  Preparation/Follow-up/Evaluation contracts, the seven-step state machine,
  and the frontend-agnostic backend requirement are otherwise unaffected —
  only the implementation (agent framework, LLM provider) underneath them
  changes.

## Impact

- **Code**: `agents/_shared.py`, `agents/preparation.py`, `agents/followup.py`,
  `agents/evaluation.py`, `tools.py`, `requirements.txt`, `.env.example`,
  `smoke_test.py`, `launch.bat`, `mock_interviewer/README.md`, root
  `README.md`.
- **Dependencies**: remove `claude-agent-sdk`; add `crewai` (pulls in LiteLLM
  and its own dependency set).
- **APIs**: switches from Anthropic's Messages API (via `claude_agent_sdk`) to
  Groq's OpenAI-compatible chat-completions API (via CrewAI/LiteLLM).
- **Out of scope**: `interview.py`, `cli.py`, `app.py` — the state machine and
  both frontends are unaffected; they call the same `preparation.run()` /
  `followup.run()` / `evaluation.run()` functions with unchanged signatures
  and return shapes.
