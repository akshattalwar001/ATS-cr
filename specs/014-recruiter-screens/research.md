# Research: spec 014

## 1. Where the Timeline's roles come from
- **Decision**: the fixed role reader used by screening (`screening.timeline.parse_roles`) on the resume text, titles
  passed through `mask_identity()`; stored `match_data.roles` add the skills shown, and roles only the AI found are
  added. Rows are merged when start and end agree. Stored entries with no date at all are left out, and a title that is only a date label ("Duration") takes the stored job title.
- **Rationale**: findings are made by the same reader, so they land on the right rows; it also covers applications
  scored before specs/012.
- **Alternatives**: `match_data.roles` only (misses older applications and some finding roles); a new AI call (out of
  scope and costs money).

## 2. Employer and education dates
- **Decision**: no new extraction. Employer shows where the role line names it; education is the detected level.
- **Alternatives**: new parsing fields (a separate feature).

## 3. Filtering in Python, not SQL
- **Decision**: filter the job's applications in memory.
- **Rationale**: skills and months live in a JSON column; volumes are small; the same code serves SQLite and Postgres.

## 4. What "has a skill" means
- **Decision**: the score's credit rule (above zero), so direct, components, keyword and inferred all count.
- **Rationale**: the filter and the score can never disagree; the owner chose to include inferred matches.

## 5. Years of experience
- **Decision**: `match_data.experience.overall_months`; for applications without `match_data`, the years read from the
  resume. No figure at all (no dated roles and no stated years) counts as "no data".

## 6. Progress on "Fill the form"
- **Decision**: a CSS spinner and a few lines of inline script acting only on that button's submit.
- **Alternatives**: fetch-and-replace (more script, a second code path); a progress bar (the call reports no progress).
