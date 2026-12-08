# How to troubleshoot common errors

Find the message you see, then apply the fix.

| You see | Cause | Fix |
| --- | --- | --- |
| `No module named 'mock_ai'` | A script was started from inside `mock_ai/mock_interviewer/` | Run from the repository root with `python -m mock_ai.mock_interviewer.cli` or `python -m streamlit run mock_ai/mock_interviewer/app.py`. See KI-01. |
| `No module named 'crewai'` or `'dotenv'` | The command used a Python install without the project's packages; `python` and `py` can point at different installs | Activate the project's virtual environment, or install the requirements into the interpreter you're using. |
| `streamlit: command not found` | The `streamlit` script isn't on PATH | Use `python -m streamlit run ...` |
| `GROQ_API_KEY is not set (LLM_PROVIDER=groq)` (or the Anthropic one) | The key for the active provider is missing | Add it to `mock_ai/mock_interviewer/.env`, or switch provider. |
| `Unknown LLM_PROVIDER '...'` | `LLM_PROVIDER` has a typo | Use `groq` or `claude`. |
| `... agent failed: ... rate limit ...` | Groq's free-tier per-model limit is exhausted. Waits of 30 seconds or less are retried automatically; longer ones are daily limits. | Wait, use another Groq model, or switch to Claude. |
| `... agent failed: ... tool call validation failed` after 3 tries | The model kept failing the structured-output call | Run again; if it persists, override that agent's model. |
| `... agent produced invalid output: ...` | The reply didn't match the agent's schema even after CrewAI's repair attempts | Run again; check a custom `LLM_MODEL_*` override supports structured output. |
| "Spoken playback unavailable" with `WinError 10061` | The speech server isn't running | Start it ([enable voice](enable-voice.md)) or ignore it; text works. |
| `cublas64_12.dll is not found` | CUDA runtime packages missing | `pip install nvidia-cublas-cu12 nvidia-cudnn-cu12` into the same environment. |
| Overall report says "Summary unavailable" | The report agent failed; per-question feedback is unaffected | Run another session; check the provider's status. |

## Known issues

| ID | Issue | Effect | Workaround |
| --- | --- | --- | --- |
| KI-01 | Imports use the package path `mock_ai.mock_interviewer`, but `launch.bat` starts the app from inside `mock_interviewer/` | `launch.bat` fails with `No module named 'mock_ai'` | Start the two commands by hand from the repository root. |
| KI-02 | `azure-pipelines.yml` packages `mock_interviewer/` at the old location and the startup command assumes that folder is the app root | The Azure deploy fails to start | Update the packaged folder and startup command before deploying. |
| KI-03 | The provider setting and the research-notes file are process-wide | Two people using one web server at once interfere | Run one session per server until per-session isolation lands. |
| KI-04 | The web app has no sign-in | Anyone with the URL can spend your API credit | Don't expose it publicly yet. |
