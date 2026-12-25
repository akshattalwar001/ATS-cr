---
paths:
  - "app/pipeline.py"
  - "app/parser.py"
  - "app/scoring.py"
  - "app/llm.py"
  - "app/review.py"
  - "app/orchestration/**"
  - "tests/processing_snapshot.py"
---

# Scoring pipeline

Kept separate from the web layer so the careers form and email intake share it. `process_application(app_id)` runs as a background task. Since specs/011 it runs a checkpointed LangGraph graph (`app/orchestration/processing.py`): `read -> scoring -> screening -> decisions -> review -> finish`, each node with its own DB session, same stages and writes as before.

- **Checkpoints** (`app/orchestration/checkpoints.py`): LangGraph's SqliteSaver or PostgresSaver on the app database (tables created when the saver is first built), thread `application-<id>`, written synchronously after each node, masked text and step results only, deleted when the run finishes, on re-score and with the candidate.
- **Resume**: a stopped run leaves `Application.processing_state="running"`. `resume_application()` continues from the first unfinished node (finished nodes never re-run); at startup `resume_unfinished()` drops orphan checkpoints and resumes runs one at a time; the candidate page offers **Resume processing** (`POST /recruiter/applications/{id}/resume-processing`). An unreadable or missing checkpoint restarts from `read`. One run per application at a time (`app/orchestration/__init__.py`, single worker). Audited as `processing_resumed` (`auto` or recruiter, and the node) and `processing_restarted`.
- `tests/processing_snapshot.py` and `tests/data/processing_baseline.json` prove the graph gives the same outcomes as the old sequential pipeline on the demo data.

1. `parser.extract_text` reads PDF, DOCX or TXT. `parse_resume` finds years of experience and education. `mask_identity` removes name (whole words only; any part inside profile links), email, phone (never year ranges) and demographic details. `candidate_name` finds the name on uploaded and emailed resumes, skipping headings, roles and skills. Only masked text reaches scoring and any AI.
2. Graph node `matching` runs gate 2 (above); node `scoring` calls `scoring.score_from_matches` on the stored matches. A missed must-have routes to review. `decide` maps the score to shortlist, review or reject using the job's thresholds.
3. `llm.llm_score` (Claude, per-job `use_llm`) is averaged in when available; it returns `None` on any failure.
4. `review.generate_review` (Claude) writes the narrative, after screening and automatic decisions; it returns `""` on any failure.
5. Near-empty extracted text (`MIN_WORDS`) goes to review, not a low score.
