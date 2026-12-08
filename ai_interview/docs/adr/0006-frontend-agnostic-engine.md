# 0006. A UI-free interview engine driven by callbacks

- Status: Accepted
- Date: 2026-07-28

## Context

The project needed a terminal version first and a web version second, with identical interview behaviour. A REST layer between them was considered.

## Decision

`interview.py` holds the whole session flow and imports no UI library. Front ends pass five callbacks into `run_interview()`. Both front ends call it in-process. A REST API is deferred until a second, out-of-process consumer needs one.

## Consequences

- One set of rules for both front ends; voice reuses the text path after transcription.
- The web app needs a worker thread and two queues, because Streamlit's rerun model can't host the loop directly.
- Adding a REST wrapper later doesn't touch agent code.
