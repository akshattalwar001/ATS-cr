# Route Contracts: Automatic Shortlisting and Shortlisted Tab

All routes below are recruiter-only (`current_user`); an anonymous request redirects to login. No
candidate-facing route changes and no candidate page shows shortlist state (FR-013).

## New routes

| Method and path | Purpose | Success | Errors |
|---|---|---|---|
| `GET /recruiter/shortlisted?job=<id>&source=system` | The Shortlisted tab. `job` filters by job; `source=system` shows only automatic shortlists not yet confirmed. Audits `shortlisted_viewed`. | 200 page; empty message when none | `job` that does not exist gives an empty list |
| `POST /recruiter/applications/{id}/shortlist/confirm` | Confirm an automatic shortlist | 303 to the candidate page | 404 unknown; 409 when `shortlist_state != "auto"` |
| `POST /recruiter/applications/{id}/shortlist/overturn` (form `status` in new, hold, rejected; optional `note`) | Overturn an automatic shortlist | 303 to the candidate page | 400 invalid status; 404 unknown; 409 when `shortlist_state != "auto"` |

## Changed routes

| Route | Change |
|---|---|
| `POST /recruiter/applications/{id}/decide` | When the application's `shortlist_state == "auto"`: choosing `shortlisted` confirms it; any other status overturns it (sets `shortlist_locked`). Audited as `shortlist_confirmed` or `shortlist_overturned`. |
| `POST /recruiter/jobs/save` | Accepts `auto_shortlist` (checkbox). |
| `GET /recruiter` (dashboard) | Adds `shortlisted_total` and `shortlisted_unconfirmed` counts. |
| `GET /recruiter/applications/{id}` | Adds the automatic-shortlist banner when `shortlist_state == "auto"`. |
| `POST /recruiter/jobs/{id}/rescore` | Unchanged route; scoring now also runs shortlisting and withdrawal. |

## Pure module contract: `app/shortlisting.py`

| Function | Input | Output |
|---|---|---|
| `qualifies(app, job, finding_count, word_count, min_words)` | stored fields | `(bool, reason)`; reason names the first failed condition |
| `apply(db, app, job, min_words)` | session and application | `"shortlisted"`, `"withdrawn"` or `""`; adds audit rows, never commits |

## Guarantees the tests check

1. An application qualifies only when every FR-004 condition holds; each condition has its own failing case.
2. A rejected, decided or locked application is never shortlisted.
3. A recruiter's decision and a confirmed shortlist survive a re-score unchanged.
4. An unconfirmed automatic shortlist is withdrawn with an audit row when it stops qualifying.
5. Screening rejection beats shortlisting, including when an earlier shortlist gains a mirror finding.
6. No email or outbox file is produced by an automatic shortlist.
7. The Shortlisted tab lists exactly the shortlisted applications, with correct source labels and filters.
