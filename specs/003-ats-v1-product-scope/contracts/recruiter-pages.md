# Contract: Recruiter Pages and Status Endpoints

All routes below require a recruiter login (`current_user`), unless stated. Pages are server-rendered HTML. JSON is used only for status polling.

## Candidate profile

`GET /recruiter/applications/{id}?tab=<tab>`

| `tab` | Content |
|---|---|
| `overview` (default) | Header, automated-decision banners and their actions, **scorecard** (score breakdown beside the screening summary), decision form, notes |
| `resume` | Formatted resume, switch to original text and file, download link |
| `timeline`, `skill_history`, `document`, `duplicates`, `plausibility` | Check tab (see below) |
| `interview` | Interview list, set up, invite, then proctoring and verification sections when present |

Rules:
- Unknown `tab` falls back to `overview`.
- The header (name, job, score, decision) renders on every tab.
- Each check tab label carries the count of open findings.
- A pipeline strip renders under the header while any stage is `pending` or `running`.
- Viewing the resume tab fires `resume_viewed`. Viewing a tab with findings fires `findings_viewed` as today.
- Existing POST routes (`decide`, `shortlist/confirm`, `shortlist/overturn`, `screening/confirm`, `screening/resend-notice`, `screening/overturn`, `findings/{id}/check`) keep their URLs and redirect back with the tab preserved.

### Scorecard lines (Overview)

One line per check, in this order: Timeline, Skill history, Document, Duplicates, AI notes.

```text
<label>  <status chip>  <flagged count>  -> link to ?tab=<check>
```

Status chip values: `Passed`, `Flagged`, `Not run`, `Could not run`, `Pending` (screening not finished), and `Not recorded` for applications screened before this release. Below the lines: overall outcome `Clear`, `Items to verify`, or `Rejected automatically`.

### Check tab body

```text
Status chip, last run time
What this check examines (fixed plain-language text from CHECKS)
If status is not_run or failed: the reason, never a "passed" message
If passed: "This check ran and found nothing."
Findings (each): summary, evidence block, checked state, "Mark checked" form
```

Evidence blocks by check:
- `timeline`: each role with title, employer if known, start and end dates.
- `skill_history`: the claim next to the limit it breaks (release year, or dated span).
- `document`: the hidden words and how they were hidden (white, tiny, off-page).
- `duplicates`: link to the other application and the matching passage, or the shared contact detail.
- `plausibility`: the quoted passage, labelled "A prompt for a person, not a fact. This never causes a rejection."

Candidates never see any of these pages.

## Resume tab

`GET /recruiter/applications/{id}?tab=resume[&view=original]`

- Default view is formatted. `view=original` shows the plain extracted text and the embedded original file.
- The notice "could not be fully organised" appears when `FormattedResume.complete` is false.

## Processing run

### Start

`POST /recruiter/fetch-email` creates a `ProcessingRun` and redirects `303` to `/recruiter/runs/{run_id}`. If a run is already `running`, redirects to that one. Audit: `run_started`.

### Page

`GET /recruiter/runs/{run_id}` renders the pipeline page: stage columns, overall progress bar, per-resume rows, and the final tally and candidate list when finished. Works for a finished run (shows the result).

### Status

`GET /recruiter/runs/{run_id}/status` returns JSON. Safe to poll every 1 to 2 seconds.

```json
{
  "id": 12,
  "status": "running",
  "updated_at": "2026-12-17T10:15:30Z",
  "retrieve": {"state": "done", "found": 14, "downloaded": 12, "error": ""},
  "progress": {"resumes_done": 5, "resumes_total": 12, "steps_done": 41, "steps_total": 84},
  "tally": {"ingested": 5, "duplicate": 1, "no_job_match": 1, "no_resume": 0, "error": 0},
  "items": [
    {
      "message_id": "m1",
      "subject": "Application: Data Analyst",
      "outcome": "ingested",
      "reason": "",
      "application_id": 88,
      "candidate": "A. Example",
      "score": 71.5,
      "screening": "items_to_verify",
      "decision": "new",
      "stages": {
        "read":        {"state": "done"},
        "scoring":     {"state": "done"},
        "timeline":    {"state": "flagged", "count": 1},
        "skill_history": {"state": "done"},
        "document":    {"state": "running"},
        "duplicates":  {"state": "pending"},
        "plausibility": {"state": "pending"},
        "decisions":   {"state": "pending"},
        "done":        {"state": "pending"}
      }
    }
  ]
}
```

Rules:
- `state` is one of `pending`, `running`, `done`, `flagged`, `failed`. `failed` adds `reason` (short, no stack trace).
- `screening` is one of `clear`, `items_to_verify`, `rejected`, or empty while screening is unfinished.
- Items for `duplicate`, `no_resume`, `no_job_match` and `already_seen` have no `application_id` or `stages`, and show their `outcome` with a reason.
- Findings detail is never returned, only counts and states.
- `status` is returned as `stalled` (computed, never stored) when the stored status is `running` and there has been no update for 10 minutes.
- 404 for an unknown run.

### Application pipeline strip

`GET /recruiter/applications/{id}/pipeline` returns the `stages` object above plus `"finished": true|false`. Used by the profile strip, including for careers-form applications.

## Job form

`POST /recruiter/jobs/save` accepts two new fields: `proctoring_level` (`off`, `standard`, `strict`) and `verification_questions` (0 to 5). Invalid values fall back to the defaults.

## Interview report additions

`GET /recruiter/interviews/{id}` (existing) gains, only when the data exists:
- **Proctoring** section: rating, weighted total with the weights table, event timeline grouped by question, snapshots (each view audited as `proctoring_viewed`), waiver notice if any, "monitoring unavailable" notice if applicable.
- **Verification** section: each claim tested, answer summary, result, and the note if fewer were asked.

`POST /recruiter/interviews/{id}/proctoring/waive` with required `reason`. Allowed only while status is `ready`. Audit: `proctoring_waived`.
