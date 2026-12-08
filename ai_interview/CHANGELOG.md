# Changelog

Notable changes, newest first, in the [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) style. The project has no version numbers yet, so releases are dated.

## Unreleased

### Added

- Project documentation: tutorial, how-to guides, reference, explanation and architecture decision records under `docs/`.
- `kickoff()` retries each agent call up to 3 times on transient structured-output errors, and waits out rate limits of 30 seconds or less.

### Changed

- Project moved under `mock_ai/`; imports now use the package path `mock_ai.mock_interviewer`, so commands run from the repository root.
- Groq defaults are now `openai/gpt-oss-120b` (Preparation, Evaluation) and `openai/gpt-oss-20b` (Follow-up), after Groq retired the Llama 3.x models.
- `launch.bat` calls `py` instead of `python`.

### Known issues

- `launch.bat` and the Azure pipeline still assume the old layout (KI-01, KI-02 in [troubleshooting](docs/how-to/troubleshoot.md#known-issues)).

## 2026-08-11

### Added

- Azure DevOps pipeline for a text-only deploy to Azure App Service.

## 2026-08-10

### Added

- Checklist scoring: the evaluator marks criteria; code computes score and verdict, and the UI shows the checklist.
- Shared difficulty rubric, end-of-session readiness report, and scored feedback cards with bulleted strengths and gaps.
- Provider switch between Groq and Claude, with a picker in the web app.
- Research runs as fixed searches before the Preparation model call.

### Changed

- Agent backend moved from the Claude Agent SDK to CrewAI, with Groq as the default provider.

### Fixed

- Claude requests were misrouted by CrewAI's model detection and rejected for sending `temperature`.

## 2026-07-28

### Added

- First release: Preparation, Follow-up and Evaluation agents, terminal and web front ends.
- Self-hosted speech server (faster-whisper and Kokoro) replacing Vosk and browser speech.
- Windows `launch.bat`.
