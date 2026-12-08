## 1. Dependencies

- [x] 1.1 In `mock_interviewer/requirements.txt`, remove `claude-agent-sdk` and add `crewai` (pin to a recent stable version with a confirmed `kickoff_async` API).

## 2. Shared plumbing (`agents/_shared.py`)

- [x] 2.1 Remove `PACKAGE_DIR` and `unwrap()` (both `claude_agent_sdk`-specific).
- [x] 2.2 Add `model_for(agent: str) -> str` resolving `LLM_MODEL_PREPARATION`/`LLM_MODEL_FOLLOWUP`/`LLM_MODEL_EVALUATION` env overrides, defaulting to `groq/llama-3.3-70b-versatile` (preparation) and `groq/llama-3.1-8b-instant` (followup, evaluation).
- [x] 2.3 Add `read_notes(path: str) -> str` — plain-text read of the research-notes file, returning a placeholder string if the file doesn't exist.
- [x] 2.4 Add `groq_llm(model: str) -> LLM` — builds a `crewai.LLM` with the given model string and `api_key=os.environ["GROQ_API_KEY"]` (raise a clear `RuntimeError` if the env var is missing, before constructing the LLM).

## 3. Web-search tool (`tools.py`)

- [x] 3.1 Remove the `claude_agent_sdk` `create_sdk_mcp_server`/`@tool` registration and the MCP content-envelope return shape.
- [x] 3.2 Add a `crewai.tools.tool`-decorated `web_search(query: str) -> str` wrapping the synchronous `TavilyClient` (not `AsyncTavilyClient`), preserving the existing result-summarization format (title/snippet/URL per result, capped at 5 results).

## 4. Preparation team (`agents/preparation.py`)

- [x] 4.1 Define `PreparationOutput` Pydantic model: `question: str`, `correct_answer: str`, `research_summary: str` (all required).
- [x] 4.2 Build an `Agent` with `llm=groq_llm(model_for("preparation"))` and `tools=[web_search]`.
- [x] 4.3 Build a `Task` (no `output_pydantic` -- see design.md's revised "Structured output" decision; parse `result.raw` via `parse_structured` instead) with an `expected_output` requiring raw JSON matching `PreparationOutput`, description instructing research via the tool, then a question + reference answer + concise research summary, calibrated to `company`/`role`/`difficulty`.
- [x] 4.4 Build a `Crew(memory=False)` with that single agent/task; in `run()`, `await crew.kickoff_async(inputs={...})`, wrap any exception as `RuntimeError(f"Preparation agent failed: {exc}")`.
- [x] 4.5 Write `research_summary` to `research_notes_path` via plain `open(...).write(...)`, then return only `{"question", "correct_answer"}` (pop `research_summary` from the dict first).

## 5. Follow-up team (`agents/followup.py`)

- [x] 5.1 Define `FollowupOutput` Pydantic model: `question: str`, `correct_answer: str`.
- [x] 5.2 Build an `Agent` with `llm=groq_llm(model_for("followup"))`, no tools.
- [x] 5.3 Build a `Task` (no `output_pydantic` -- required raw-JSON `expected_output` + `parse_structured` instead, see design.md) interpolating `read_notes(research_notes_path)` and `previous_question`/`company`/`role`/`difficulty` into the description.
- [x] 5.4 Build a `Crew(memory=False)`; `run()` stays `async def` and calls `await crew.kickoff_async(...)` so `interview.py`'s `asyncio.create_task(followup.run(...))` still runs Follow-up in the background without blocking. Wrap exceptions as `RuntimeError(f"Follow-up agent failed: {exc}")`.

## 6. Evaluation team (`agents/evaluation.py`)

- [x] 6.1 Define `EvaluationOutput` Pydantic model: `evaluation: str`.
- [x] 6.2 Build an `Agent` with `llm=groq_llm(model_for("evaluation"))`, no tools.
- [x] 6.3 Build a `Task` (no `output_pydantic` -- required raw-JSON `expected_output` + `parse_structured` instead, see design.md) interpolating `question`/`answer`/`correct_answer` and `read_notes(research_notes_path)` into the description.
- [x] 6.4 Build a `Crew(memory=False)`; `run()` calls `await crew.kickoff_async(...)`, wraps exceptions as `RuntimeError(f"Evaluation agent failed: {exc}")`.

## 7. Config and docs

- [x] 7.1 `mock_interviewer/.env.example`: remove `ANTHROPIC_API_KEY`; add `GROQ_API_KEY` and commented-out `LLM_MODEL_PREPARATION`/`LLM_MODEL_FOLLOWUP`/`LLM_MODEL_EVALUATION` overrides, noting Groq's model catalog can change (link `https://console.groq.com/docs/models`) and that Preparation specifically needs a tool-calling-capable model.
- [x] 7.2 `mock_interviewer/smoke_test.py`: replace `check_claude_agent_sdk()` with a minimal CrewAI+Groq connectivity check (single agent/task, no tools, "reply with pong"), printing the resolved model used.
- [x] 7.3 `mock_interviewer/launch.bat`: update the missing-`.env` message to reference `GROQ_API_KEY` and `TAVILY_API_KEY` instead of `ANTHROPIC_API_KEY`.
- [x] 7.4 `mock_interviewer/README.md`: update the `agents/_shared.py` project-layout line, the setup-steps API-key bullets (swap in `GROQ_API_KEY` from `console.groq.com`), the architecture diagram (swap "Claude Agent SDK -> Anthropic Claude API" for CrewAI + Groq, and correct the pre-existing inaccuracy showing Follow-up with `+ web_search (Tavily)` when it never had search access), and the "Agent orchestration"/"LLM provider" Tech Stack rows.
- [x] 7.5 Root `README.md`: update the `cp .env.example .env` setup line to reference the new env vars.

## 8. Verification

- [x] 8.1 `pip install -r requirements.txt` completes cleanly on Windows.
- [x] 8.2 Set `.env` with `GROQ_API_KEY` and `TAVILY_API_KEY` (no `ANTHROPIC_API_KEY`); run `python smoke_test.py` and confirm both the Tavily search and the Groq/CrewAI call succeed.
- [x] 8.3 Run `python cli.py` through a full interview: setup, first question generated with `.research_notes/research_notes.md` written, submit an answer, evaluation feedback shown, background follow-up question appears without a long wait, loop through at least one more question, end the session, and confirm the research-notes file is deleted afterward. Confirmed with a 3-question run (Google / Software Engineer / easy) -- feedback on Q1 explicitly referenced the research notes, and `.research_notes/research_notes.md` was gone after ending.
- [x] 8.4 Specifically confirm Preparation's web-search tool call actually fires against the configured Groq model (not silently skipped). Confirmed it fires -- but not 100% reliably: one run hit Groq's `tool_use_failed` (`groq/llama-3.3-70b-versatile` emitted a malformed `<function=...>` call format Groq's own parser rejected), while a retry succeeded and produced a company-specific research summary that Evaluation later referenced. This is the flakiness design.md's Open Questions section already anticipated -- `run()` surfaces it as a clear `RuntimeError` rather than silently degrading, and `LLM_MODEL_PREPARATION` is there to override if this proves too frequent in practice. Two additional upstream-bug workarounds and one JSON-parsing fix (`strict=False`, for literal newlines in multi-line feedback strings) were needed and are documented in `agents/_shared.py` and design.md.
