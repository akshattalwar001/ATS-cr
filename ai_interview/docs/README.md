# Documentation

The docs follow the [Diátaxis](https://diataxis.fr) framework: four kinds of page for four different needs. Pick the column that matches what you're doing right now.

| | For learning | For working |
| --- | --- | --- |
| **Doing** | [Tutorials](#tutorials): a guided first run | [How-to guides](#how-to-guides): steps for one task |
| **Understanding** | [Explanation](#explanation): how and why | [Reference](#reference): facts to look up |

## Tutorials

- [Your first interview](tutorials/first-interview.md): install, configure and run a complete interview in about 15 minutes.

## How-to guides

- [Switch the LLM provider or a model](how-to/switch-llm-provider.md)
- [Enable voice answers and spoken questions](how-to/enable-voice.md)
- [Deploy the text-only app to Azure App Service](how-to/deploy-to-azure.md)
- [Troubleshoot common errors](how-to/troubleshoot.md), including known issues

## Reference

- [Configuration](reference/configuration.md): environment variables and defaults
- [Agents and output schemas](reference/agents-and-schemas.md): what each agent receives and returns
- [Scoring rules](reference/scoring.md): score, verdict and readiness formulas
- [Project layout and commands](reference/project-layout.md)

## Explanation

- [Architecture](explanation/architecture.md): components, one interview end to end, threading in the web app
- [Why results are consistent](explanation/why-results-are-consistent.md)
- [Architecture decision records](adr/README.md): the trade-offs behind the design

## Keeping these docs current

Docs live next to the code and change in the same commit as the behaviour they describe. See [CONTRIBUTING.md](../CONTRIBUTING.md#documentation).
