# Data Model: Resume Integrity Screening

There is no migrations framework. The new table is created by `Base.metadata.create_all`. Every new
`applications` column needs a best-effort `ALTER TABLE applications ADD COLUMN ...` line in
`_ensure_schema` in `app/main.py`.

## New table: `screening_findings` (`ScreeningFinding`)

| Field | Type | Rules |
|---|---|---|
| `id` | int PK | |
| `application_id` | FK → applications.id | required. Deleted with the application (`cascade="all, delete-orphan"` on `Application.findings`). |
| `kind` | str(20) | one of `timeline`, `skill_history`, `hidden_text`, `duplicate`, `shared_contact`, `plausibility` |
| `factual` | bool | true for every kind except `plausibility`. Only factual findings can trigger rejection (FR-011a). |
| `summary` | str(300) | neutral one-line wording, for example "Two full-time roles overlap by 7 months" (FR-010) |
| `evidence` | JSON | kind-specific facts. See "Evidence shapes" below. |
| `fingerprint` | str(64) | hash of kind + normalised evidence. Used to keep recruiter notes across rescoring. |
| `related_application_id` | FK → applications.id, nullable, `ondelete SET NULL` | for `duplicate` and `shared_contact` |
| `state` | str(10) | `open` or `checked` |
| `note` | text | recruiter note |
| `checked_by` | str(255) | recruiter email |
| `checked_at` | datetime, nullable | |
| `created_at` | datetime | |

### Evidence shapes

- **timeline:**
  `{"type": "overlap" | "regression" | "jump", "roles": [{"title", "start", "end"}...], "months": n}`
- **skill_history:**
  `{"tool", "claimed_years", "release_year", "role_span_years"}`
- **hidden_text:**
  `{"method": "white" | "tiny" | "off_page" | "hidden_flag", "words": n, "sample": "<first 200 chars>"}`
- **duplicate:**
  `{"similarity": 0.0-1.0, "shared_shingles": n}`
- **shared_contact:**
  `{"field": "phone" | "email"}`. The value itself is not repeated in the evidence; it is visible on
  both candidate pages.
- **plausibility:**
  `{"quote", "reason"}`

## New columns on `applications` (`Application`)

| Column | Type | Default | Meaning |
|---|---|---|---|
| `decision_source` | str(20) | `""` | `""` (no decision yet), `recruiter`, or `screening` |
| `rejection_state` | str(30) | `""` | `""`, `awaiting_confirmation`, `confirmed`, or `overturned` |
| `auto_rejected_at` | datetime, nullable | | when screening rejected |
| `rejection_reviewed_by` | str(255) | `""` | recruiter who confirmed or overturned |
| `rejection_reviewed_at` | datetime, nullable | | |
| `screening_locked` | bool | false | set on overturn. Screening never rejects this application again. |
| `notice_sent_at` | datetime, nullable | | when the candidate notice was delivered |
| `notice_mode` | str(10) | `""` | `sent`, `dry_run`, or `failed` |
| `screened_at` | datetime, nullable | | last screening run |
| `screening_status` | str(20) | `""` | `ok`, `partial` (plausibility unavailable), `skipped` (near-empty), or `error` |
| `doc_meta` | JSON | `{}` | `{"producer", "creator", "author", "created"}` (FR-006) |
| `shingles` | JSON | `[]` | up to 2,000 int hashes of masked 5-word shingles (R3) |
| `person_key` | str(255), indexed | `""` | normalised email (R6) |

These fields already exist and are reused:

- `status`, which screening sets to `rejected`;
- `auto_status`, which screening sets to `reject`;
- `decided_by_human`, which screening leaves `False`. A recruiter decision sets it to `True` and
  `decision_source` to `recruiter`.

## State transitions: an automated rejection

```text
(scored) --factual finding, not locked, not human-decided, not near-empty--> rejected / awaiting_confirmation
awaiting_confirmation --recruiter confirms--> confirmed  (+ notice delivered: sent | dry_run | failed)
awaiting_confirmation --recruiter overturns--> overturned (status := recruiter's choice, default "new";
                                                           screening_locked := true; no notice)
confirmed --recruiter changes decision via /decide--> decision_source := recruiter (notice already sent; no recall)
```

Rules:

- Confirming is idempotent: a second confirm does not send a second notice.
- A failed notice (`notice_mode="failed"`) can be retried from the candidate page.
- The `/decide` route sets `decision_source="recruiter"`. If `rejection_state` is
  `awaiting_confirmation` and the recruiter picks anything other than `rejected`, it is treated as
  an overturn.

## Finding lifecycle

```text
open --recruiter marks checked (note optional)--> checked
any  --application rescored--> open findings deleted; checked findings whose fingerprint reappears are kept, others deleted
any  --application deleted--> deleted (cascade)
```

## Validation rules from the requirements

- Only `factual=true` findings count toward rejection (FR-011a).
- `summary` and `evidence` must not contain scores. Notices must not include findings, scores or
  resume text (FR-011c).
- `duplicate` and `shared_contact` findings are created only between different `person_key`
  values (R6, scenario 3.3).
- Both applications in a `duplicate` or `shared_contact` pair get a finding (scenario 3.1).
