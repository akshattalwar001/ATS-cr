# AI interviews

Loaded when working under this folder. Project-wide invariants stay in the root CLAUDE.md.

## AI interviews (`app/interview/`)

- **Setup:** a recruiter creates an interview from a job, taken from the linked application or chosen with `job_id`. An interview without a job is rejected with 400.
- **`routes.py`:**
  - Candidate routes: `/interview/{token}` plus `begin`, `answer`, `finish`, `retry`, `status`, `question.wav` and `transcribe`. `begin` starts only when the `agree` box is posted.
  - Recruiter routes: `/recruiter/interviews*`.
  - Candidates never see scores, verdicts or reference answers.
- **`engine.py`:** one background step per request (`prepare`, then `evaluate` per answer, then `summarize`), persisted to `InterviewSession` and `InterviewTurn`.
  - `prefetch_next` writes the next question while the candidate is still answering.
  - A failing step sets `status="error"` and `error_step`, and `/retry` re-runs only that step.
  - If only the summary fails, the interview still completes.
- **`graph.py` + `agents/` (specs/011):** one LangGraph graph with four nodes, one per agent, on Claude through `app/claude_client.py`. Each agent module builds a (system, prompt) pair and has a typed output model; no tools, no memory, no checkpointer (the session rows are the state). Preparation, Evaluation and Overall use the strong tier (Sonnet), Follow-up the fast tier (Haiku); `ATS_MODEL_INTERVIEW_<AGENT>` overrides. `engine._run_*` call `graph.run(...)`; LangGraph is imported lazily so tests can stub `engine._run_*`. Interview set-up refuses with 503 when no Anthropic key is configured.
  - **Preparation:** question 1, its reference answer, and a posting-only summary (`research_notes`).
  - **Follow-up:** each next question, from the previous question. It never sees answers.
  - **Evaluation:** marks 3–6 criteria met or not met. Score and verdict are computed in Python.
  - **Overall:** writes the report text. The tally, average and readiness band are computed in Python.
- **Question sources:** only the job posting and, when personalised, masked resume snippets; there are no web lookups. The posting decides what is tested; the resume sets the scenario. Evaluation and Overall never receive the posting or any resume text. A verification assessment step (planned) may receive one masked snippet plus the answer to the question written from it, never the posting, and never affects a score, verdict, tally or readiness band; its output is for recruiters only.
- **Difficulty:** set per job (`Job.interview_difficulty`, default `medium`) and copied onto the interview when it is created. `interview_create` ignores any posted `difficulty`, so every candidate for a job gets the same tier. The tier's fixed `DIFFICULTY_RUBRIC` text goes to Preparation, Follow-up and Evaluation.
- **`candidate_context.py`:**
  - `build_context` returns up to 6 masked snippets of at most 300 characters each. Sensitive sections and bare skills lines are dropped.
  - `plan_competencies` assigns each question a skill in a fixed order.
- **`notice.py`:** the notice the candidate must agree to. The text and the time of agreement are stored (`consent_notice`, `consented_at`). The wording is a draft pending data-protection review.
- **`invite.py`:** emails the candidate their link and the notice (sending goes through `app/mailer.py`).
  - It works only for a shortlisted candidate with an email address, before the interview starts, and never includes scores or resume text.
  - It is triggered from the candidate page or the report (`POST /recruiter/interviews/{id}/invite`; `next=application` returns to the candidate page).
  - It sends through `graph_client.send_mail` (delegated, `Mail.Send`) when `INVITE_SEND=1`, and otherwise writes to `outbox/`.
  - The result is stored as `invited_at`, `invited_to` and `invite_mode`.
- **`voice.py`:** client for the optional speech server. Voice controls appear only when its `/health` answers.
- **Status updates:** pages poll `/interview/{token}/status` and reload when the step changes.
