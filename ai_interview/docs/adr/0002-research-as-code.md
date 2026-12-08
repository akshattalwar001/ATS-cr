# 0002. Run research as code before the model, not as agent tools

- Status: Accepted
- Date: 2026-08-10

## Context

Preparation originally had web search as a tool the model could call when it chose. On Groq, tool calling produced `tool_use_failed` errors, and the model sometimes skipped or varied its searches. What the interview is based on changed from run to run.

## Decision

`agents/preparation.py` calls two fixed searches in plain Python before the model runs: the company's role responsibilities (excluding LinkedIn, Indeed and Glassdoor, whose terms prohibit automated access) and a GeeksforGeeks domain reference. Both results go into the prompt. An empty result is stated as a gap; the model must not invent context.

## Consequences

- Every session is grounded in the same two searches.
- One fewer failure mode: no model-driven tool calls during research.
- The model can't decide to search again on thin results. Better queries are a code change.
