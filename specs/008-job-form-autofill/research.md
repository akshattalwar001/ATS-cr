# Research: Job Form Autofill

## R1. Round trip without JavaScript
- **Decision**: the autofill card is a second submit button inside the existing job form (`formaction="/recruiter/jobs/autofill"`, `formnovalidate`), so the browser posts every current field plus the pasted text. The route re-renders `job_form.html` with merged values.
- **Rationale**: keeps the project rule of no client-side framework, and the fill-empty-only rule (FR-015) needs the typed values, which the same POST carries.
- **Alternatives**: a fetch() call that fills inputs in the browser (needs JS, rejected); a separate form (would lose typed values).

## R2. Provider and output format
- **Decision**: Groq chat completions, same URL, key and `ATS_GROQ_MODEL` as `review.py`; `response_format={"type":"json_object"}`, temperature 0, max_tokens 1200. Parse the first JSON object in the reply; if parsing fails, outcome `unreadable`.
- **Rationale**: clarification Q4; JSON mode reduces unreadable replies.
- **Alternatives**: Anthropic (rejected in Q4); free-text parsing (fragile).

## R3. Retry policy in a request
- **Decision**: at most 2 attempts; retry once on 429/5xx only when Retry-After ≤ 10 s; 30 s timeout.
- **Rationale**: the recruiter is waiting on the page (SC-005). `review.py` runs in the background and can wait longer.

## R4. Cleaning (FR-007)
- Strings trimmed; title ≤ 200 chars, location ≤ 200, description ≤ 8000.
- Skill lists: strings only, commas removed from items (the form uses comma lists), trimmed, case-insensitive de-dup keeping first spelling, ≤ 30 items, each ≤ 60 chars.
- `min_years`: number ≥ 0 and ≤ 50, rounded to 0.5; a "3-5" style string takes the lower bound; anything else dropped.
- `education_level`: one of `bachelor`, `master`, `phd`; anything else dropped (form stays "Any").

## R5. Limits (FR-009)
- Minimum 30 words to try (no AI call below). Maximum 20,000 characters sent; longer text is cut and the recruiter told.

## R6. Prompt injection
- The pasted text sits in a delimited block; the system message says to treat it as data. Output can only become form field values after cleaning, and the recruiter reviews before Save, so the worst case is a wrong value on screen.

## R7. Tracing
- `tracing.ai_span("job_autofill", "groq", MODEL)` with token usage; `sp.content()` is not called, because the pasted text is not passed through `mask_identity` and may name people.
