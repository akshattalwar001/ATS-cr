## Purpose

Deterministic, two-stage research process that Preparation's research step follows: retrieve real job responsibilities for a given company and role, then retrieve domain-specific technical grounding for those responsibilities, without relying on LLM-decided tool-calling or touching sites that prohibit automated access.

## Requirements

### Requirement: Job Responsibilities Retrieval
The system SHALL retrieve job responsibilities for a given `company` and `role` via a web search that excludes LinkedIn, Indeed, and Glassdoor, and that is phrased to bias toward the company's own official careers page rather than a guessed domain. If the search returns no usable results, the system SHALL fall back to the LLM's own general knowledge of typical responsibilities for that role, and SHALL note the gap in the resulting research summary.

#### Scenario: Retrieval excludes restricted job boards
- **WHEN** Preparation retrieves job responsibilities for a company and role
- **THEN** the search excludes linkedin.com, indeed.com, and glassdoor.com as result sources

#### Scenario: Fallback when no results are found
- **WHEN** the job-responsibilities search returns no usable results
- **THEN** the system proceeds using the LLM's own knowledge of typical responsibilities for that role, and the research summary notes that no dedicated listing was found

### Requirement: Domain Grounding Retrieval
The system SHALL retrieve domain-specific technical grounding for the job responsibilities found above via a web search scoped to `geeksforgeeks.org`. If the search returns no usable results, the system SHALL proceed without domain grounding and SHALL note the gap in the resulting research summary.

#### Scenario: Domain search scoped to GeeksforGeeks
- **WHEN** Preparation retrieves domain grounding for a set of job responsibilities
- **THEN** the search is scoped to geeksforgeeks.org and is derived from the responsibilities already found, not a generic role-only query

#### Scenario: Gap noted when no domain content is found
- **WHEN** the domain-grounding search returns no usable results
- **THEN** the system proceeds without domain grounding, and the research summary notes that no domain-specific reference was found

### Requirement: Deterministic Two-Stage Research Sequencing
The system SHALL perform job-responsibilities retrieval and domain-grounding retrieval as direct function calls executed before the LLM is invoked, not as LLM-decided tool calls, and SHALL always perform job-responsibilities retrieval before domain-grounding retrieval.

#### Scenario: Research happens regardless of LLM tool-calling reliability
- **WHEN** Preparation runs for any company, role, and difficulty
- **THEN** both retrieval steps execute in a fixed order before the LLM produces its question, reference answer, and research summary, independent of whether the LLM would have chosen to call a search tool itself
