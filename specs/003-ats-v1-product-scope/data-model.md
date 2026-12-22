# Data Model: ATS Version 1 Product Scope

New columns each need a best-effort `ALTER TABLE ... ADD COLUMN` line in `_ensure_schema` (no migrations framework). New tables are created by `create_all`. Existing rows keep working with the defaults shown.

## Application (existing, extended)

| Field | Type | Default | Purpose |
|---|---|---|---|
| `screening_checks` | JSON | `{}` | Per-check result. Key per check: `timeline`, `skill_history`, `document`, `duplicates`, `plausibility`. Value: `{status, flagged, open, reason, ran_at}`. `status` is `passed`, `flagged`, `not_run` or `failed`. |
| `pipeline` | JSON | `{}` | Live and final stage state. Key per stage: `read`, `scoring`, `timeline`, `skill_history`, `document`, `duplicates`, `plausibility`, `decisions`, `done`. Value: `{state, count, reason, at}`. `state` is `pending`, `running`, `done`, `flagged` or `failed`. |
| `processing_run_id` | Integer, nullable | null | The run (if any) that brought this application in. |

Rules:
- `screening_checks.<check>.status = "passed"` only if that check actually ran and produced no finding. A check that raised, or was skipped, is `failed` or `not_run` with a reason.
- `flagged` counts all findings for the check. `open` counts those not yet marked checked. The tab label shows `open`.
- `duplicates` merges finding kinds `duplicate` and `shared_contact`. `document` is finding kind `hidden_text`.
- `pipeline` is display state only. No decision reads it.
- Nothing here changes `status`, `auto_status`, `decision_source` or any score.

## ProcessingRun (new)

One mailbox fetch. Careers-form applications do not create a run.

| Field | Type | Notes |
|---|---|---|
| `id` | Integer PK | |
| `kind` | String(20) | `mailbox` |
| `status` | String(12) | `running`, `done`, `failed` (stored). `stalled` is computed on read, never stored |
| `started_by` | String(255) | Recruiter email |
| `started_at`, `updated_at`, `finished_at` | DateTime | `updated_at` moves on every recorded step; used to detect stalls |
| `retrieve` | JSON | `{state, found, downloaded, error}` |
| `items` | JSON list | One entry per message: `{message_id, subject, outcome, application_id, reason}`. `outcome` is `ingested`, `duplicate`, `already_seen`, `no_resume`, `no_job_match` or `error`. |
| `tally` | JSON | Counts per outcome, filled as items arrive |

State transitions: `running` to `done` (all messages handled) or `failed` (the mailbox could not be reached) A `running` run with no update for 10 minutes is reported as `stalled` in the status response, without changing the stored status (for example after a server restart); a later update moves it on normally.

Rules: at most one `running` run at a time. A new fetch while one is running redirects to it. Audit rows `email_fetched` and `email_fetch_failed` are kept.

## InterviewSession (existing, extended)

| Field | Type | Default | Purpose |
|---|---|---|---|
| `proctoring_level` | String(10) | `""` | `off`, `standard`, `strict`, copied from the job at creation. Empty for pre-V1 interviews (no proctoring section). |
| `verification_planned` | Integer | 0 | Verification questions planned (copied from the job, reduced if the resume has too few claims). |
| `verification_note` | String(200) | `""` | Why fewer were asked, or why verification could not be completed. |
| `proctoring_consent_text` | Text | `""` | Exact monitoring notice shown. |
| `proctoring_consented_at` | DateTime, nullable | null | When the candidate agreed to monitoring. |
| `proctoring_waived_by` | String(255) | `""` | Recruiter who waived monitoring. |
| `proctoring_waiver_reason` | String(300) | `""` | Required when waived. |
| `integrity_rating` | String(20) | `""` | `clean`, `some_concerns`, `serious_concerns`, `unmonitored` or `unavailable`. Computed from events by fixed rules. Never read by grading. |
| `integrity_score` | Integer | 0 | Weighted event total behind the rating, shown on the report. |

## InterviewTurn (existing, extended)

| Field | Type | Default | Purpose |
|---|---|---|---|
| `kind` | String(15) | `skill` | `skill` or `verification`. All existing rows are `skill`. |
| `claim` | Text | `""` | The masked resume snippet a verification question tests. Recruiter-only. |
| `verification` | JSON, nullable | null | `{result, reason}`. `result` is `consistent`, `partly_consistent`, `not_consistent`, `unclear` or `unavailable`. |

Rules:
- Verification turns come after every `skill` turn.
- `average_score`, tally and readiness band use `skill` turns only. The overall summary agent receives only `skill` turns.
- `claim` and `verification` are never sent to the candidate's pages.

## ProctorEvent (new)

| Field | Type | Notes |
|---|---|---|
| `id` | Integer PK | |
| `session_id` | FK to InterviewSession | Deleted with the session |
| `at` | DateTime | Server time of receipt |
| `kind` | String(24) | `window_left`, `paste`, `no_face`, `multiple_faces`, `camera_lost`, `microphone_lost`, `second_window`, `device_check_failed`, `monitoring_unavailable`, `connection_lost` |
| `turn_number` | Integer, nullable | Question the event happened on |
| `duration_ms` | Integer, nullable | For events with a span, such as time away from the window |
| `technical` | Boolean | True for `connection_lost`, `monitoring_unavailable`, `device_check_failed`. Weighs 0. |
| `weight` | Integer | Weight used for the rating, fixed at write time from the weights table |
| `detail` | JSON | Small facts, for example `{chars: 420}` for a paste. Never pasted text, never video. |
| `snapshot_path` | String(500) | Optional still image saved only for face events (decision D1 default), capped per interview |

Retention: events and snapshot files are deleted at the retention limit (default 30 days after completion) or with the application. Each purge writes an audit row.

## Job (existing, extended)

| Field | Type | Default | Purpose |
|---|---|---|---|
| `proctoring_level` | String(10) | `standard` | `off`, `standard`, `strict` |
| `verification_questions` | Integer | 2 | Verification questions per interview (0 turns them off) |

## Audit actions (added)

`run_started`, `run_finished`, `proctoring_consent`, `proctoring_waived`, `proctoring_viewed` (recruiter opens events or snapshots), `proctoring_purged`, `verification_unavailable`. Existing actions are unchanged: `resume_viewed` still fires on every resume view, including the formatted view.

## Formatted resume (not stored)

Computed on request from `Application.resume_text` by `resume_format.format_resume(text)`.

```text
FormattedResume
  sections: ordered list of
    key: summary | experience | education | skills | certifications | projects | other
    entries: list of { heading, dates, lines[] }   # experience/education/projects only
    lines: list of str                              # other sections
  complete: bool        # False when any content landed in "other" or text was near-empty
  note: str             # shown when complete is False
```

Invariant: the multiset of whitespace-normalised non-blank source lines equals the multiset of lines in the output. Every source line is kept whole and unmodified. `dates` is a display label read from a line, never cut out of it.
