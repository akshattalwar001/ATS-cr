# mock_interviewer package

> **Moved into the ATS (Dec 2026).** The interview engine and agents now live in `app/interview/` and are served by the ATS's FastAPI routes; the Streamlit app and CLI were removed. Only `mock_interviewer/model_server.py` (optional voice server, now on port 8001), these docs and `openspec/` remain here as history. See the repository root `CLAUDE.md`.


This folder is the application package: the interview engine, the four agent teams, both front ends and the optional speech server.

Run it from the repository root, not from this folder. Imports use the package path `mock_ai.mock_interviewer`, so starting a script from inside this folder fails with `No module named 'mock_ai'`.

```bash
python -m mock_ai.mock_interviewer.cli                 # terminal
python -m streamlit run mock_ai/mock_interviewer/app.py # browser
```

- Setup and overview: [../README.md](../README.md)
- What each file does: [project layout reference](../docs/reference/project-layout.md)
- How it fits together: [architecture](../docs/explanation/architecture.md)
