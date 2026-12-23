# Contract: routes and page changes

## POST `/recruiter/applications/{id}/resume-processing` (new)

- Login required (recruiter).
- If the application does not exist: 404.
- If `processing_state != "running"`: redirect to the candidate page with `?resume=not_needed`.
- If a run for it is active: redirect with `?resume=already_running`.
- Otherwise start `resume_application(id, <recruiter login>)` as a background task, audit
  `processing_resumed` (`recruiter`), redirect with `?resume=started`.

## Candidate page `/recruiter/applications/{id}` (changed)

- When `processing_state == "running"` and no run is active: a note "Processing stopped before it
  finished" with a **Resume processing** button (form POST to the route above).
- When a run is active: the existing live pipeline strip, no button.
- Flash messages for the three `resume=` values.

## Startup (changed)

- In a FastAPI startup (lifespan) hook, not at module import: create checkpoint tables (`saver.setup()`), log once
  if `GROQ_API_KEY`, `ATS_GROQ_MODEL` or `INTERVIEW_LLM_PROVIDER` is set, then, unless `ATS_RESUME_ON_STARTUP=0`, start a
  background thread that calls `resume_unfinished()`. Startup never fails because of this; errors are logged.

## Deletion (changed)

- Deleting a candidate (and with it its applications) also deletes each application's checkpoint.
