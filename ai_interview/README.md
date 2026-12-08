# AI Mock Interviewer

> **Moved into the ATS (Dec 2026).** The interview engine and agents now live in `app/interview/` and are served by the ATS's FastAPI routes; the Streamlit app and CLI were removed. Only `mock_interviewer/model_server.py` (optional voice server, now on port 8001), these docs and `openspec/` remain here as history. See the repository root `CLAUDE.md`.


Interview practice that researches the real company and role, asks calibrated questions, and grades every answer against a checklist you can read. The score is computed by code from that checklist, so every number can be explained.

```mermaid
flowchart LR
    C([Candidate]) --> UI[Web app or CLI]
    UI --> E[Interview engine]
    E --> P[Preparation] & F[Follow-up] & V[Evaluation] & R[Overall report]
    P --> T[(Tavily search)]
    P -. writes .-> N[(Research notes)]
    N -. read by .-> F & V
    P & F & V & R --> L{{LLM provider: Claude or Groq}}
```

## What it does

- **Researches before it asks.** The company's own job description and a GeeksforGeeks technical reference ground the first question.
- **Scores you can audit.** The evaluator marks 3 to 6 concrete criteria met or missed; code turns that into a 0 to 100 score and a verdict.
- **No waiting between questions.** The next question is written in the background while you answer.
- **Readiness report.** Ending the session gives an average score, a verdict tally, a readiness band and focus areas.
- **Your choice of AI vendor.** Anthropic Claude or Groq, picked per session.
- **Optional voice.** Speech-to-text and text-to-speech run on your own GPU; audio never leaves the machine.

## Quick start

You need Python 3.10 or later, a [Tavily](https://app.tavily.com) API key, and a [Groq](https://console.groq.com) or [Anthropic](https://console.anthropic.com) API key.

Run everything from the repository root (the folder that contains `mock_ai/`).

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows; on macOS/Linux: source .venv/bin/activate
pip install -r mock_ai/mock_interviewer/requirements.txt
copy mock_ai\mock_interviewer\.env.example mock_ai\mock_interviewer\.env   # then add your keys
```

Start an interview in the terminal:

```bash
python -m mock_ai.mock_interviewer.cli
```

Or in the browser:

```bash
python -m streamlit run mock_ai/mock_interviewer/app.py
```

New here? Follow the [first-interview tutorial](docs/tutorials/first-interview.md).

## Documentation

| I want to... | Read |
| --- | --- |
| Run my first interview, step by step | [Tutorial: your first interview](docs/tutorials/first-interview.md) |
| Get a specific task done | [How-to guides](docs/README.md#how-to-guides): switch provider, enable voice, deploy to Azure, troubleshoot |
| Look up settings, schemas or scoring rules | [Reference](docs/README.md#reference) |
| Understand how and why it works this way | [Architecture](docs/explanation/architecture.md) and [decision records](docs/adr/README.md) |

Full map: [docs/README.md](docs/README.md). Requirements baseline: the project SRS (shared separately).

## Project status

Working demo. Known gaps before a multi-user pilot (authentication, per-session isolation, automated tests, grader calibration) are tracked in [docs/how-to/troubleshoot.md](docs/how-to/troubleshoot.md#known-issues) and the SRS. See [CHANGELOG.md](CHANGELOG.md) for what changed and [CONTRIBUTING.md](CONTRIBUTING.md) to work on it.
