## Context

The three agent teams (Preparation, Follow-up, Evaluation) are each a
hand-rolled loop on top of `claude_agent_sdk`'s `query()`/`ClaudeAgentOptions`,
requiring `ANTHROPIC_API_KEY`. That access is gone. The user wants Groq's
free-tier API as the LLM provider and CrewAI as the agent framework, replacing
the SDK entirely.

Current per-team shape that must be preserved behaviorally:
- `preparation.run(company, role, difficulty, research_notes_path) ->
  {"question", "correct_answer"}` — the only team with web-search (Tavily);
  also writes a research-notes file for the other two teams to read.
- `followup.run(previous_question, company, role, difficulty,
  research_notes_path) -> {"question", "correct_answer"}` — runs as a
  background `asyncio` task started as soon as the current question is shown.
- `evaluation.run(question, answer, correct_answer, research_notes_path) ->
  {"evaluation"}`.
- `agents/_shared.py` currently holds `PACKAGE_DIR` (SDK subprocess `cwd`) and
  `unwrap()` (SDK `ResultMessage` normalization) — both SDK-specific and
  going away.
- `interview.py`, `cli.py`, `app.py` call these three `run()` functions
  directly and are out of scope — their calling contract must not change.

## Goals / Non-Goals

**Goals:**
- Run all three teams on Groq's API via CrewAI, with no Anthropic dependency
  anywhere in the codebase.
- Preserve every `run()` function's signature and return shape exactly.
- Keep the "only Preparation gets web-search" and "research notes are the only
  channel of research context to later stages" invariants.
- Keep the whole thing on Groq's free tier (no paid model tiers assumed).

**Non-Goals:**
- No change to `interview.py`'s state machine, `cli.py`, or `app.py`.
- No change to voice (`stt.py`/`tts.py`/`model_server.py`) — untouched, unrelated.
- Not adding OpenRouter or any other provider in this change — Groq only, per
  the user's explicit choice. (A `LLM_PROVIDER`-style switch could be added
  later without disturbing this design, since CrewAI/LiteLLM already support
  many providers via the same `provider/model` string convention.)
- Not adopting CrewAI's bundled tools, memory/RAG features, or multi-agent
  crews-of-crews — each team stays a single agent with a single task, which
  is all the current architecture needs.

## Decisions

**CrewAI `Agent` + `Task` + `Crew` per team, one agent/one task each.**
Each of `preparation.py`/`followup.py`/`evaluation.py` builds a single-agent
`Crew` and calls `await crew.kickoff_async(inputs={...})`. `kickoff_async`
(not the sync `kickoff`) is required so Follow-up can still be scheduled with
`asyncio.create_task()` and genuinely run in the background while the user is
answering — this is the one piece of current behavior that would silently
break if we used the sync API from an async function.
*Alternative considered*: one multi-task `Crew` spanning all three teams. Rejected
— it would couple three independently-invoked, independently-timed calls
(one at setup, one per question in the background, one per answer) into a
single process/orchestration unit that doesn't match how `interview.py`
actually calls them.

**LLM wiring via CrewAI's `LLM` class, `model="groq/<model-name>"`.**
CrewAI routes model calls through LiteLLM; prefixing the model string with
`groq/` is LiteLLM's standard provider-routing convention and picks up
`GROQ_API_KEY` from the environment. Pass `api_key=os.environ["GROQ_API_KEY"]`
explicitly to the `LLM(...)` constructor (rather than relying on LiteLLM's
implicit env lookup) so a missing key fails immediately with a clear message
at agent-construction time instead of surfacing as an opaque error deep inside
a LiteLLM HTTP call.
*Alternative considered*: raw `openai`-SDK client pointed at Groq's
OpenAI-compatible endpoint with a hand-rolled tool-calling/JSON-retry loop
(this was the pre-CrewAI draft of this change). Superseded per the user's
explicit request to use CrewAI — and it is a genuine simplification: CrewAI's
own agent executor already handles the tool-calling loop and, combined with
`output_pydantic`, structured-output validation/retry, so `agents/_shared.py`
no longer needs to own that logic at all.

**Structured output via plain JSON text in `Task.raw`, parsed and validated
against a Pydantic model ourselves — not `Task(output_pydantic=<Model>)`.**
`PreparationOutput(question, correct_answer, research_summary)`,
`FollowupOutput(question, correct_answer)`, `EvaluationOutput(evaluation)`
still exist as the validation contract, but `agents/_shared.py`'s
`parse_structured(team, raw, model_cls)` parses `crew_output.raw` (stripping
markdown fences defensively) and calls `model_cls.model_validate(...)`
itself.
*Revised during implementation*: `output_pydantic` was the original plan and
does work for Preparation (which has a tool), but breaks every no-tool task
(Follow-up, Evaluation) on Groq specifically. CrewAI's structured-output path
for tool-less tasks goes through the `instructor` library; for any provider
reached only via CrewAI's LiteLLM fallback (Groq included — it isn't in
CrewAI's native-provider list), `instructor` misidentifies the provider as
generic `"openai"` and requests a `tool_call` mode that provider has no
registered handler for, raising `Mode Mode.TOOLS is not registered for
provider Provider.OPENAI` on every call. This was found by actually running
the migrated `cli.py` end-to-end (task 8.3), not by static reading — Preparation's
tool-having path takes a different, working route through CrewAI, which is
exactly why relying on that split by accident would have been fragile.
Parsing raw JSON text ourselves sidesteps `instructor` entirely and works
identically for all three teams regardless of tool use — confirmed directly
against Groq before rolling it out everywhere. One more parsing wrinkle found
during the full `cli.py` run: models routinely emit literal newlines inside a
JSON string value (e.g. multi-paragraph evaluation feedback) instead of
escaping them, which strict JSON disallows — `parse_structured` calls
`json.loads(text, strict=False)` to tolerate that.

**Web search stays Preparation-only, as a CrewAI `@tool`-decorated function
wrapping the existing Tavily call.** `tools.py` drops
`create_sdk_mcp_server`/`@tool` (from `claude_agent_sdk`) in favor of
`crewai.tools.tool`, and switches from `AsyncTavilyClient` to the synchronous
`TavilyClient` — CrewAI tool `_run`/callable bodies are invoked synchronously
by the agent executor, so there's no async client to await inside them. Only
the Preparation `Agent` gets `tools=[web_search]`; Follow-up and Evaluation
get no tools at all.

**Research-notes handoff moves from SDK `Write`/`Read` tools to plain Python
file I/O, outside the agent loop entirely.** Preparation's Pydantic output
carries `research_summary` as a field; the `run()` wrapper writes it to
`research_notes_path` with a plain `open(...).write(...)` after `kickoff_async`
returns, then pops it before returning `{"question", "correct_answer"}` to the
caller. Follow-up/Evaluation read that file with plain `open(...).read()` and
interpolate its contents into their `Task` description as context — no
`Read`-tool call, no extra agent turn spent on it. This is strictly simpler
than giving every team a filesystem tool for a single small file.

**`agents/_shared.py` becomes: `model_for(agent)`, `read_notes(path)`,
`groq_llm(model)`.** No more `PACKAGE_DIR` (no subprocess `cwd` to pin — CrewAI
makes plain HTTP calls, no `claude` CLI subprocess) and no more `unwrap()` (no
`ResultMessage` to normalize — CrewAI raises normal Python exceptions on
failure, which each `run()` wraps in `try/except` and re-raises as
`RuntimeError(f"{team} agent failed: {exc}")` for the same "diagnosable error"
goal the old `unwrap()` served).

**Model defaults**: `groq/llama-3.3-70b-versatile` for Preparation (needs
reliable function/tool-calling), `groq/llama-3.1-8b-instant` for Follow-up and
Evaluation (fast, cheap, no tools needed). Overridable per team via
`LLM_MODEL_PREPARATION`/`LLM_MODEL_FOLLOWUP`/`LLM_MODEL_EVALUATION` (values
expected to already include the `groq/` prefix). Documented in `.env.example`
as provisional — Groq's free-tier model catalog changes over time — with a
link to `https://console.groq.com/docs/models` to check current availability.

**`Crew(memory=False)` and no bundled `crewai_tools` dependency.** CrewAI's
memory/RAG features would otherwise pull in an embeddings backend the project
has no use for; explicitly disabling memory avoids that dependency weight and
avoids a second, unrelated place credentials/config could be needed. Install
plain `crewai` (not the `crewai[tools]` extra) since we hand-roll the one tool
we need directly against `tavily-python`, already a dependency.

**Two upstream CrewAI 1.15.x bugs required workarounds, both isolated to
`agents/_shared.py`.** (1) CrewAI unconditionally tags every message with a
`cache_breakpoint` marker meant to be stripped by provider adapters that
don't support it, but `crewai.llms.cache.strip_cache_breakpoint` is defined
and never called anywhere in this version — the raw key reaches Groq's
strict message-schema validation and every call fails outright. Worked
around with a one-line no-op patch of `crewai.llms.cache.mark_cache_breakpoint`
at import time. (2) The `output_pydantic` issue above. Both are documented
inline in `_shared.py` with enough detail to remove them once a fixed CrewAI
release lands.

## Risks / Trade-offs

- [Groq/LiteLLM function-calling reliability for the Preparation model isn't
  guaranteed by static reading] → Mitigation: default to
  `llama-3.3-70b-versatile`, which is documented to support Groq's native tool
  calling; verify with a real run in the migration's manual verification step;
  keep `LLM_MODEL_PREPARATION` overridable if it doesn't hold up in practice.
- [CrewAI is a heavier dependency than the SDK it replaces — pulls in LiteLLM,
  pydantic, and related transitive dependencies] → Mitigation: pin a recent
  stable `crewai` version in `requirements.txt` and confirm a clean install on
  Windows as part of verification; skip the `crewai[tools]` extra to avoid
  unnecessary weight.
- [CrewAI's `kickoff_async` API surface has shifted across versions
  historically] → Mitigation: pin a floor version known to have a stable
  `kickoff_async`, and catch/surface any `AttributeError` from a version
  mismatch clearly rather than silently falling back to sync `kickoff` (which
  would reintroduce the "Follow-up blocks the event loop" problem this design
  is explicitly avoiding).
- [Free-tier Groq rate limits could be hit during a long interview session
  (multiple Preparation/Follow-up/Evaluation calls in sequence)] →
  Mitigation: none needed structurally for this change — this is a usage
  characteristic to observe during manual verification, not a design flaw;
  note it in the README if it turns out to matter in practice.
- [CrewAI's default anonymous telemetry] → Mitigation: none required by this
  design, but worth a one-line callout in `.env.example`/README for a
  privacy-conscious user (CrewAI supports disabling it via its own
  documented opt-out).

## Migration Plan

1. `requirements.txt`: remove `claude-agent-sdk`, add `crewai` (pinned to a
   recent stable version).
2. Rewrite `agents/_shared.py`: `model_for(agent)`, `read_notes(path)`,
   `groq_llm(model)` (builds a `crewai.LLM` with the resolved model + explicit
   `api_key`). Drop `PACKAGE_DIR`/`unwrap()`.
3. Rewrite `tools.py`: `crewai.tools.tool`-decorated `web_search` wrapping the
   synchronous `TavilyClient`, same result-summarization behavior as today.
4. Rewrite `agents/preparation.py`: build `Agent`(with `tools=[web_search]`) +
   `Task(output_pydantic=PreparationOutput)` + `Crew(memory=False)`, call
   `kickoff_async`, write `research_summary` to `research_notes_path`, return
   `{"question", "correct_answer"}`.
5. Rewrite `agents/followup.py` and `agents/evaluation.py` similarly, no
   tools, `read_notes(research_notes_path)` interpolated into the task
   description, each with its own Pydantic output model.
6. Update `.env.example` (drop `ANTHROPIC_API_KEY`, add `GROQ_API_KEY` +
   optional `LLM_MODEL_*` overrides), `smoke_test.py` (replace the
   `claude_agent_sdk` connectivity check with a minimal CrewAI+Groq call),
   `launch.bat` (setup message), and both README files (setup steps,
   architecture diagram, tech-stack rationale).
7. Manual verification (no automated test suite beyond `smoke_test.py`
   exists): `pip install -r requirements.txt`, set `.env` with `GROQ_API_KEY`
   + `TAVILY_API_KEY`, run `python smoke_test.py`, then `python cli.py`
   through a full interview (setup → first question with research notes
   written → answer → evaluation → background follow-up appears promptly →
   loop → end, confirming `.research_notes/research_notes.md` is cleaned up).

**Rollback**: pure code revert (`git revert`/checkout the prior commit) — no
persisted state or data migration is involved, since research notes are
already session-scoped and deleted at the end of every interview.

## Open Questions

- Does `groq/llama-3.3-70b-versatile` reliably emit tool calls through
  CrewAI/LiteLLM in practice, or does Preparation need a different default
  model? To be confirmed during manual verification (step 7 above), not
  resolvable by static analysis alone.
- Exact `crewai` version to pin — resolve at implementation time to whatever
  the current stable release is, with `kickoff_async` confirmed present.
