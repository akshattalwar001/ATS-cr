# Architecture decision records

Each record captures one significant decision: the context, what was decided, and the consequences. Records use the Nygard format (Status, Context, Decision, Consequences). A record is never edited to reverse a decision; a new record supersedes it.

| # | Decision | Status | Date |
| --- | --- | --- | --- |
| [0001](0001-crewai-single-agent-crews.md) | Single-agent CrewAI crews with a switchable provider | Accepted | 2026-08-10 |
| [0002](0002-research-as-code.md) | Run research as code before the model, not as agent tools | Accepted | 2026-08-10 |
| [0003](0003-single-research-channel.md) | One research-notes file as the only research channel | Accepted | 2026-07-28 |
| [0004](0004-schema-enforced-outputs.md) | Enforce agent outputs with Pydantic schemas | Accepted | 2026-08-10 |
| [0005](0005-checklist-scoring-in-code.md) | Score from a checklist, computed in code | Accepted | 2026-08-10 |
| [0006](0006-frontend-agnostic-engine.md) | A UI-free interview engine driven by callbacks | Accepted | 2026-07-28 |
| [0007](0007-self-hosted-speech.md) | Self-hosted speech models on a local GPU | Accepted | 2026-07-28 |

Add a record when you make a choice a future contributor might reopen. Copy the newest file, take the next number, and link it here.
