# Data Model: Job Form Autofill

No database change. No new column, so no `_ensure_schema` line.

## AutofillResult (in memory only)
| Field | Type | Notes |
|---|---|---|
| outcome | `ok` / `failed` / `rate_limited` / `unreadable` / `skipped` | same outcome set as `ai_calls.OUTCOMES` |
| fields | dict | cleaned values for: `title`, `location`, `description`, `required_skills` (list), `nice_skills` (list), `knockouts` (list), `min_years` (float), `education_level` |
| truncated | bool | pasted text was cut to the limit |

## Form values `v` (template input)
The values dict for `job_form.html`: every job form field as a display value (skill lists joined with ", "). Built from a Job (Edit), defaults (New) or the posted form (Autofill).

**Merge rule (FR-015)**: for each AI field, use it only when the posted value is empty, or equals its default (`min_years` 0, `education_level` ""). Returns the list of field names filled.

## Existing records written
- `AuditLog(action="job_autofill", detail="<outcome>; filled: a, b, c")`. Outcome is one of `filled`, `nothing_found`, `failed`, `too_short`, `unavailable`. No pasted text.
- `AICall(step="job_autofill", outcome=..., duration_ms=...)` via `ai_calls.record`. Not written for `too_short`.
