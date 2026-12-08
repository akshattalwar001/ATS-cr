# 0003. One research-notes file as the only research channel

- Status: Accepted
- Date: 2026-07-28

## Context

Follow-up and Evaluation need the company context, but giving every agent web access multiplies cost, latency and the chance that agents work from different facts.

## Decision

Only Preparation sees raw research. It writes 3 to 6 summary bullets to `.research_notes/research_notes.md`. Follow-up and Evaluation read that file as plain text in their prompts. The engine deletes the file in a `finally` block when the session ends.

## Consequences

- Every agent in a session works from the same facts.
- Nothing carries over between sessions, even after an error.
- The path is process-wide, so two sessions on one server overwrite each other's notes. Per-session paths are needed before multi-user use (known issue KI-03).
