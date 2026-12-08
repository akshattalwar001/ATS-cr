# 0001. Single-agent CrewAI crews with a switchable provider

- Status: Accepted
- Date: 2026-08-10

## Context

The first build ran each agent as a Claude Agent SDK loop. Access to the Anthropic API was lost for a period, so the backend had to run on a free provider. Later, Claude became available again and both needed to be supported.

## Decision

Each agent is a single-agent CrewAI crew with one task and a typed output. The provider is chosen by `LLM_PROVIDER` (`groq` by default, or `claude`), with per-agent model overrides. Claude is forced through CrewAI's native Anthropic provider; Groq runs through LiteLLM.

## Consequences

- Agents are independent and small; the engine, not CrewAI, coordinates them.
- Provider choice is a setting, not a code change; the web app exposes it per session.
- Provider quirks need handling in one place, `build_llm()`: CrewAI's model-name detection misroutes newer Claude names, and newer Claude models reject `temperature`.
- Groq's free tier imposes per-model rate limits, so Follow-up uses a different Groq model from the other agents.
