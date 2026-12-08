# CLAUDE.md

> **Moved into the ATS (Dec 2026).** The interview engine and agents now live in `app/interview/` and are served by the ATS's FastAPI routes; the Streamlit app and CLI were removed. Only `mock_interviewer/model_server.py` (optional voice server, now on port 8001), these docs and `openspec/` remain here as history. See the repository root `CLAUDE.md`.

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

`mock_ai_system`: an AI-powered mock interview simulator. A multi-agent Claude backend (Preparation, Follow-up, Evaluation) drives a text-only CLI and a voice-enabled Streamlit web UI, with speech-to-text/text-to-speech served locally on the user's own GPU.

The actual project lives entirely in `mock_interviewer/` — treat that as the working directory for almost everything below. The repo root only holds top-level docs and `openspec/`.

## Commands

All commands run from `mock_interviewer/`:

```bash
cd mock_interviewer
pip install -r requirements.txt
cp .env.example .env            # fill in ANTHROPIC_API_KEY and TAVILY_API_KEY

python cli.py                   # text-only CLI, no model server needed
python -m streamlit run app.py  # web UI (use -m; the bare `streamlit` script has PATH issues)
python model_server.py          # separate terminal, left running: serves STT/TTS on 127.0.0.1:8000
python smoke_test.py            # verifies one Claude Agent SDK call + one Tavily call succeed
```

Windows: `mock_interviewer/launch.bat` starts the model server and web UI together in two windows.

There is no lint config and no automated test suite beyond `smoke_test.py` (a manual connectivity check for the two external APIs, not a unit/integration suite).

## Architecture

Everything funnels through `interview.py`, a frontend-agnostic state machine driving the flow:

```
Setup -> Prep -> Start -> Answer -> Feedback -> Loop -> End
```

- `cli.py` and `app.py` (Streamlit) both call `interview.run_interview(...)` directly, in-process — no network hop, no REST layer. A FastAPI wrapper was deliberately deferred (see `mock_interviewer/README.md`'s "FastAPI REST wrapper: deferred" section) since both consumers are in-process; don't add one speculatively.
- The only things that differ between frontends are the `get_user_answer` / `show_question` / `show_feedback` callbacks passed into `run_interview` (stdin/stdout vs. chat widgets). Voice answers reuse the same `get_user_answer` callback after transcription — agent logic never needs to know whether input was typed or spoken.

Three agent teams live in `agents/`, each its own Claude Agent SDK loop (`claude-agent-sdk`, model `claude-sonnet-5`):

- `agents/preparation.py` — the **only** agent with web-search access (Tavily, via `tools.py`'s `research_server`). Researches the company/role, produces question 1 + reference answer, and writes a single research-notes file (`.research_notes/research_notes.md`) that Follow-up and Evaluation read via the `Read` tool. This is the sole channel of research context to later stages — they never get `web_search` themselves.
- `agents/followup.py` — runs as a background `asyncio` task while the user is answering the current question, so the next question is usually ready by the time they finish (see `interview.py`'s Step 3/Step 6 comments).
- `agents/evaluation.py` — grades the user's answer against the reference answer.
- `agents/_shared.py` — `unwrap()` normalizes SDK `ResultMessage` failures into a diagnosable `RuntimeError` (the SDK's own `result.result` is `None` on failures like `error_max_turns`). `PACKAGE_DIR` is pinned to `mock_interviewer/` and passed as every agent's `cwd` — Streamlit launches from the repo root while `cli.py` usually runs from `mock_interviewer/`, and that difference in cwd previously changed how much an agent explored, enough to blow the turn budget in one case but not the other. Always pass `PACKAGE_DIR` as `cwd` when adding new agent calls.

Each agent call uses `output_format={"type": "json_schema", ...}` for structured output and a deliberately generous `max_turns` (e.g. 30 for Preparation) — these agents search, may re-search on thin results, write files, and sometimes need a retry to produce valid structured output; too tight a turn budget fails with `error_max_turns`.

Research notes are session-scoped: `interview.py`'s `_clear_research_notes()` deletes `.research_notes/research_notes.md` when an interview ends (in a `finally` block), so nothing persists between sessions.

Voice stack (`stt.py`, `tts.py`) are thin HTTP clients calling `model_server.py`, a separate FastAPI process the user runs themselves on their own GPU (`faster-whisper small, int8_float16` for STT, `Kokoro-82M` for TTS, both self-hosted — chosen after Vosk/browser-TTS proved insufficient, see `mock_interviewer/README.md`'s Tech Stack table). If the model server isn't running, text-mode interviews and the CLI are unaffected; voice features degrade to a clear "unavailable" message rather than erroring.

## Conventions

- `.env` (git-ignored) holds `ANTHROPIC_API_KEY`, `TAVILY_API_KEY`, `MODEL_SERVER_URL` (defaults to `http://127.0.0.1:8000`). Never commit it — `.env.example` is the template.
- This was built as a spec-driven OpenSpec project (`openspec/` at the repo root, schema: spec-driven). Completed milestones are archived under `openspec/changes/archive/` (e.g. `2026-07-28-ai-mock-interviewer` for the original build, `2026-07-28-self-hosted-voice-models` for the STT/TTS revision) — check there for the original proposal/design/task rationale behind the current architecture before proposing a redesign. Current specs live under `openspec/specs/` (`interview-agent-backend`, `interview-cli`, `interview-web-ui`, `voice-speech-to-text`, `voice-text-to-speech`).
