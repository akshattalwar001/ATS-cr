# Contributing

## Set up

Follow the [quick start](README.md#quick-start), then run the connectivity check from the repository root:

```bash
python -m mock_ai.mock_interviewer.smoke_test
```

Run everything from the repository root; the package imports as `mock_ai.mock_interviewer`.

## Before you open a change

- Run one interview end to end in the front end you touched.
- If you changed scoring, check the result against [the scoring rules](docs/reference/scoring.md).
- There is no automated test suite yet. Unit tests for scoring, readiness bands and schemas are the first ones wanted.

## Ground rules

- Never commit `.env` or any key. Add new settings to `.env.example` and [configuration](docs/reference/configuration.md).
- Keep `interview.py` free of UI imports. Front-end behaviour belongs in the callbacks.
- Anything a number can be computed from goes through code, not the model. See [why results are consistent](docs/explanation/why-results-are-consistent.md).
- Every new agent output gets a Pydantic schema and goes through `kickoff()` and `unwrap()`.

## Documentation

Docs change in the same commit as the behaviour they describe. Put a page where its reader needs it:

| You're writing... | Put it in |
| --- | --- |
| A guided first experience | `docs/tutorials/` |
| Steps to get one task done | `docs/how-to/` |
| Facts to look up (settings, schemas, rules) | `docs/reference/` |
| How or why something works | `docs/explanation/` |
| A choice a future contributor might reopen | A new record in `docs/adr/` |

Larger features start as an OpenSpec change proposal under `openspec/`.

## Commit messages

One imperative summary line under about 70 characters ("Add checklist scoring to evaluation"), then a short body explaining why. Add a line to [CHANGELOG.md](CHANGELOG.md) under Unreleased for anything a user would notice.
