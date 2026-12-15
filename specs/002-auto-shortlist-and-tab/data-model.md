# Data Model: Automatic Shortlisting and Shortlisted Tab

No new tables. One new column on `jobs` and five on `applications`, each added with a best-effort
`ALTER TABLE ... ADD COLUMN` line in `_ensure_schema` (there is no migration tool).

## Job (`jobs`)

| Field | Type | Notes |
|---|---|---|
| `auto_shortlist` | boolean, default true | Spec FR-009. Existing jobs are on after the column is added. Edited on the job form. |

## Application (`applications`)

Existing fields reused: `status`, `auto_status`, `decided_by_human`, `decision_source` (gains the
value `"shortlist"`), `score`, `breakdown`.

| Field | Type | Notes |
|---|---|---|
| `shortlist_state` | string(12), default `""` | `""` (never auto-shortlisted), `auto` (system shortlisted, no person has acted), `confirmed`, `overturned`, `withdrawn` |
| `auto_shortlisted_at` | datetime, nullable | When the system last shortlisted it |
| `shortlist_reviewed_by` | string(255), default `""` | Recruiter who confirmed or overturned |
| `shortlist_reviewed_at` | datetime, nullable | When they did |
| `shortlist_locked` | boolean, default false | Set on overturn; the system never shortlists this application again |

## State transitions

```text
new/undecided --(qualifies after scoring)--> shortlisted, state auto, decision_source "shortlist"
auto --(recruiter Confirm)--> shortlisted, state confirmed, decided_by_human, decision_source "recruiter"
auto --(recruiter sets another status, or Overturn)--> that status, state overturned, shortlist_locked
auto --(rescore: no longer qualifies)--> new, state withdrawn, audited
auto --(screening rejects it)--> rejected, state withdrawn, decision_source "screening"
withdrawn --(rescore: qualifies again, not locked)--> auto
person shortlists directly --> shortlisted, decided_by_human, decision_source "recruiter", state ""
```

A person's decision (`decided_by_human`) and a confirmed shortlist are never changed by the system.

## Audit actions (append-only `AuditLog`)

`auto_shortlisted` (detail: score and threshold), `shortlist_confirmed`, `shortlist_overturned`
(detail: new status), `shortlist_withdrawn` (detail: reason), `shortlist_error`, `shortlisted_viewed`.

## Derived values for the tab

Source label: `shortlist_state == "auto"` is "System, not confirmed"; `confirmed` is "Person,
confirmed"; anything else shortlisted is "Person". Shortlist time: `auto_shortlisted_at` for system
shortlists, otherwise `shortlist_reviewed_at` or the application's creation time.
