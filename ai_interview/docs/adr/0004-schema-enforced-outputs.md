# 0004. Enforce agent outputs with Pydantic schemas

- Status: Accepted
- Date: 2026-08-10

## Context

Free-text outputs changed shape between runs: a paragraph where the UI needed a list, a missing field, a verdict phrased differently. An interim hand-written JSON parser was fragile.

## Decision

Every agent declares a Pydantic output model and uses CrewAI's `output_pydantic`. The schema is generated from the class on every call. Claude enforces it through Anthropic's structured outputs or a forced tool call; Groq through function calling via the `instructor` library. `unwrap()` raises a named error if validation still fails, so partial data never reaches the engine. List lengths are bounded with `max_length` so feedback cards can't sprawl.

## Consequences

- Changing the contract means changing the class; there is no separate schema to keep in sync.
- The UI can rely on field types: bullets come from lists, not from splitting paragraphs.
- Validation failures surface as clear errors instead of odd output, at the cost of an occasional failed call.
