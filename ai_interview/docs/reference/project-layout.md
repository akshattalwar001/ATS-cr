# Project layout and commands

## Layout

```text
mock_ai/
├── README.md                    project front door
├── CHANGELOG.md · CONTRIBUTING.md
├── docs/                        this documentation
├── openspec/                    original specs and archived change proposals
└── mock_interviewer/            the application package
    ├── interview.py             interview engine: the session state machine, UI-free
    ├── cli.py                   terminal front end (Rich)
    ├── app.py                   web front end (Streamlit)
    ├── agents/
    │   ├── _shared.py           provider and model config, rubric, kickoff() retries, unwrap()
    │   ├── preparation.py       research plus first question
    │   ├── followup.py          next question, run in the background
    │   ├── evaluation.py        checklist grading; score and verdict in code
    │   └── overall_evaluation.py  session report; tally, average and readiness in code
    ├── tools.py                 Tavily searches used by Preparation
    ├── stt.py · tts.py          HTTP clients for the speech server
    ├── model_server.py          local speech server (FastAPI, GPU)
    ├── smoke_test.py            checks one LLM call and one Tavily call
    ├── launch.bat               Windows launcher (see known issue KI-01)
    ├── azure-pipelines.yml      Azure DevOps deploy (see known issue KI-02)
    ├── requirements.txt
    ├── .env.example             configuration template
    └── .streamlit/config.toml   web theme
```

## Commands

Run from the repository root, the folder that contains `mock_ai/`.

| Task | Command |
| --- | --- |
| Install | `pip install -r mock_ai/mock_interviewer/requirements.txt` |
| Interview in the terminal | `python -m mock_ai.mock_interviewer.cli` |
| Interview in the browser | `python -m streamlit run mock_ai/mock_interviewer/app.py` |
| Speech server, for voice | `python mock_ai/mock_interviewer/model_server.py` |
| Connectivity check | `python -m mock_ai.mock_interviewer.smoke_test` |

In the terminal version, enter `0` as an answer to end the interview.
