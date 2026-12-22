# Contract: Recruiter quality view

## `GET /recruiter/quality`

- Login required (redirects to the login page like other `/recruiter` routes).
- Query: `days` in `7`, `30`, `90`; any other value falls back to `30`.
- Audits `quality_viewed` with `detail="days=<n>"`.
- Linked from the dashboard next to the Shortlisted count.

### Content

**Automated decisions** (two blocks: automatic shortlists, automatic screening rejections), each showing
for the period:

| Shown | Source |
|---|---|
| Made | count of `auto_shortlisted` / `screening_rejected` audit rows |
| Confirmed | `shortlist_confirmed` / `screening_confirmed` |
| Overturned | `shortlist_overturned` / `screening_overturned` |
| Withdrawn by the system | `shortlist_withdrawn` / `screening_rejection_withdrawn` |
| Still unconfirmed (now) | applications with `shortlist_state="auto"` / `rejection_state="awaiting_confirmation"` |
| Overturn rate | overturned ÷ (confirmed + overturned); "not enough data" below 10; highlighted above 20% |

**AI steps**: one row per step in `ai_call` with calls, failure rate (`failed` + `unreadable`),
rate-limited share, median and 90th-percentile duration of `ok` calls. Periods before the first `ai_call`
row show "not recorded".

### Never shown

Candidate names, contact details, resume text, scores of individuals, or links to individual
applications. Counts and rates only (FR-034).

## AI call recording (internal)

```text
app/ai_calls.record(step: str, outcome: str, duration_ms: int, application_id: int | None = None) -> None
```

- Never raises; opens and closes its own session.
- Called once per AI call attempt sequence (after the product's own retries), from `llm.py`,
  `review.py`, `screening/plausibility.py` and `interview/engine.py` `_run_*`.
- Does not change any caller's return value or exception behaviour (Principle IV).
- Tests stub nothing extra: with no key the callers record `skipped`.
