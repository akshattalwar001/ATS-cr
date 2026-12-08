# Configuration reference

All settings are environment variables, read from `mock_ai/mock_interviewer/.env` locally (template: `.env.example`) or from App Service application settings in the cloud. `.env` is git-ignored.

## Environment variables

| Variable | Required | Default | Purpose |
| --- | --- | --- | --- |
| `LLM_PROVIDER` | No | `groq` | Provider for all agents: `groq` or `claude`. The web app's setup form overrides it per session. |
| `GROQ_API_KEY` | When provider is `groq` | none | Groq API key |
| `ANTHROPIC_API_KEY` | When provider is `claude` | none | Anthropic API key; the account needs credit |
| `TAVILY_API_KEY` | Yes | none | Tavily key for Preparation's research |
| `LLM_MODEL_PREPARATION` | No | per provider, below | Model override for Preparation |
| `LLM_MODEL_FOLLOWUP` | No | per provider, below | Model override for Follow-up |
| `LLM_MODEL_EVALUATION` | No | per provider, below | Model override for Evaluation and the overall report |
| `MODEL_SERVER_URL` | For voice | `http://127.0.0.1:8000` (in the template) | Address of the local speech server |

## Default models

Set in `_DEFAULT_MODELS` in `agents/_shared.py`.

| Agent | Groq | Claude |
| --- | --- | --- |
| Preparation | `groq/openai/gpt-oss-120b` | `claude-sonnet-5` |
| Follow-up | `groq/openai/gpt-oss-20b` | `claude-haiku-4-5` |
| Evaluation | `groq/openai/gpt-oss-120b` | `claude-haiku-4-5` |
| Overall report | uses Evaluation's model | uses Evaluation's model |

## Behaviour fixed in code

| Setting | Value | Where |
| --- | --- | --- |
| Temperature | 0.3 on Groq; not sent on Claude (newer models reject it) | `build_llm()` |
| Claude provider routing | Forced to `anthropic`, bypassing CrewAI's model-name detection | `build_llm()` |
| Retry attempts per agent call | 3 | `kickoff()` |
| Longest rate-limit wait retried | 30 seconds | `_MAX_RATE_LIMIT_WAIT` |
| Search results per query | 5 | `tools.py` |
| Excluded research domains | linkedin.com, indeed.com, glassdoor.com | `find_job_responsibilities()` |
| Speech server address | 127.0.0.1:8000 | `model_server.py` |
| Research notes file | `.research_notes/research_notes.md`, deleted at session end | `interview.py` |
| Web theme | Dark, purple accent | `.streamlit/config.toml` |
