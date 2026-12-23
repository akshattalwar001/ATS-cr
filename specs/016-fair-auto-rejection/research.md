# Research: Screening Stops Rejecting Normal Careers

## Where "serious" is decided
- **Decision**: a pure function over the finding's kind and stored evidence.
- **Rationale**: the evidence already separates the cases (`type` is `regression`, `jump`, `total_years` or `tool_age`; `field` is `phone` or `email`). Stored findings need no update, and the rule sits in one tested place.
- **Alternatives**: a stored column (needs a backfill and can drift from the rule); setting `factual=False` on the four findings (they are facts, and screens would describe them as AI prompts); new finding kinds (breaks fingerprints, so recruiters' "checked" marks would be lost).

## Unknown or old findings
- **Decision**: anything not recognised is a note.
- **Rationale**: failing towards a person is the safe direction. Old overlap findings, dropped in specs/013, are covered by this.

## How to correct past rejections
- **Decision**: one transaction at startup from stored findings, marked done in the audit trail.
- **Rationale**: no AI cost, instant, and atomic. The specs/013 re-score does the same job through paid AI calls and is switched off on the owner's machine, where 8 waiting rejections rest partly on overlaps.
- **Alternatives**: re-scoring every job (paid, slow); asking recruiters to overturn each one (leaves the harm in place).

## Setting and column default
- **Decision**: `BOOLEAN DEFAULT FALSE`.
- **Rationale**: valid in both SQLite and Postgres. A missing value also counts as off.
