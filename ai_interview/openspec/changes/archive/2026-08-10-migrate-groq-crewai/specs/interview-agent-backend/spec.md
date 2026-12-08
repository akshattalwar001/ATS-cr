## ADDED Requirements

### Requirement: LLM Provider Dependency
The system SHALL authenticate to Groq's API using `GROQ_API_KEY` for all
three agent teams (Preparation, Follow-up, Evaluation). The system SHALL NOT
require `ANTHROPIC_API_KEY` or any Anthropic API access to run.

#### Scenario: Interview runs without Anthropic credentials
- **WHEN** `GROQ_API_KEY` and `TAVILY_API_KEY` are set and `ANTHROPIC_API_KEY`
  is absent from the environment
- **THEN** all three agent teams run successfully and a full interview
  completes end to end

#### Scenario: Missing Groq credentials fails clearly
- **WHEN** `GROQ_API_KEY` is not set in the environment
- **THEN** attempting to run any agent team raises a clear, diagnosable error
  identifying the missing credential, before any network call is attempted
