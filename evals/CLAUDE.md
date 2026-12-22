# Evaluation bench

Loaded when working under this folder. Project-wide invariants stay in the root CLAUDE.md.

## Evaluation bench (`evals/`)

- Run on demand with `python -m evals`; `pytest.ini` collects only `tests/`, so the offline suite never calls a model. The harness's own logic is tested offline in `tests/test_evals_*.py`.
- `evals.isolation.isolate()` points `DATABASE_URL` and `UPLOAD_DIR` at a temporary folder before `app` is imported, so a run never touches `ats.db`. Sets that need the pipeline call `pipeline.process_application` there.
- Datasets are synthetic only. The loader refuses real-looking emails (anything but example.com/.org/.net or .test) and phone numbers outside 555-0100–0199. Every case has an expected outcome known from how it was built (`source: "construction"`) and a `basis`. There is no human labelling yet.
- Sets call the product's own functions with the same masking: Evaluation/Preparation/Follow-up/Overall agents, `generate_review`, `llm_score`, `process_application`. Interview grading stays resume-blind.
- AI judges (`evals/judges/*.md`) are unverified: their metrics are shown but never decide pass or fail. `judges check` measures control-case accuracy, repeat consistency and flip rate.
- Each report records models, prompt fingerprints (hash of the prompt-building function) and dataset versions, and compares every metric with the accepted baseline.
- Rebuild a dataset with its `build.py` (for example `python evals/datasets/interview_grader/build.py`).
