# Quickstart: validating the Claude + LangGraph migration

## Prerequisites

```powershell
.venv\Scripts\Activate.ps1
pip install -r requirements.txt          # adds langgraph + checkpoint savers, drops crewai/litellm
```

`.env`: `ANTHROPIC_API_KEY` set; remove `GROQ_API_KEY`, `ATS_GROQ_MODEL`, `INTERVIEW_LLM_PROVIDER`.
Settings: [data-model.md](./data-model.md#settings-env).

## 1. Offline tests (no keys)

```powershell
pytest
```

Expected: all pass, including the new `test_claude_client.py`, `test_processing_graph.py` and
`test_interview_graph.py`. `test_processing_graph.py` covers identical outcomes versus the
pre-migration expectations, resume after a stop at each node, checkpoint deleted on finish, one active
run per application, and unreadable-checkpoint restart.

## 2. No Groq or CrewAI left (SC-007)

```powershell
git grep -n -i -E "groq|crewai|litellm" -- app tests evals requirements.txt .env.example ':!evals/reports' ':!evals/datasets' ':!app/parser.py' ':!app/screening/tool_years.py'
```

Expected: no dependency on Groq or CrewAI. The only matches allowed are deliberate mentions: the
removed-settings warning in `app/main.py` and its note in `.env.example`, the legacy-setting test in
`tests/test_claude_client.py` and a docstring in `tests/test_interview_graph.py`. Excluded paths hold
data, not dependencies: resume skill vocabulary ("crewai" is a skill candidates list) in
`app/parser.py` and `app/screening/tool_years.py`, and historical eval reports and datasets.

## 3. Identical outcomes on demo data (SC-002)

Run the comparison test in `test_processing_graph.py`, which seeds the demo data with AI stubbed and
compares score, suggestion, status, findings and shortlist state per application with the recorded
pre-migration values. Expected: 0 differences.

## 4. Live check in the app

```powershell
python seed.py
uvicorn app.main:app --reload
```

- Apply to an open job on the careers site; open the candidate page: score, decision and an AI review.
- New job: paste a posting (30+ words), **Fill the form**: empty fields filled.
- Quality page: each step listed with calls and outcomes.
- Stop the server while an application is processing (or use the test hook), start it again: the
  application finishes on its own and the audit log shows `processing_resumed` (`auto`).
- With an application left unfinished, open its page: **Resume processing** finishes it.

## 4b. Phoenix (SC-009, FR-023 to FR-025)

Start Phoenix (`docker run ... arizephoenix/phoenix`, see CLAUDE.md), set `ATS_TRACING_ENDPOINT` and
`ATS_PHOENIX_URL`, restart the app. Process one application and finish one interview, then in Phoenix
(`http://localhost:6006`, project `ats`):
- Traces: one per application run and per interview step; every LLM span shows provider `anthropic`,
  the model and token counts.
- Sessions: `application-<id>` holds both the interrupted and the resumed run; `interview-<id>` holds
  every interview step.
- Confirm an automatic shortlist on the candidate page: the "recruiter decision" annotation appears on
  the latest application trace.
- Counts match the Quality page for the same calls.

## 5. AI interview end to end (SC-004)

Shortlist a candidate, **Set up** and **Send invitation**, open the link from `outbox/`, agree, answer
every question, finish, read the report. Then force a failure (unset the key mid-interview), see the
error, restore the key, **Retry**: only that step re-runs.

## 6. Evaluation bench (SC-005, costs money)

```powershell
python -m evals run review --estimate-only
python -m evals run review
python -m evals run screening
python -m evals run interview_grader
```

Expected: each report compares with the current baseline; pass rates within 5 points or better. If
acceptable, `python -m evals baseline accept <run_id>` for each.
