# Design

## Context

See `proposal.md` for why. `shortlisting.basis()` holds the conditions for an automatic shortlist, and
`shortlisting.apply()` runs in the `decisions` step of `app/orchestration/processing.py`, already in a savepoint. `apply()`
already withdraws an unconfirmed automatic shortlist when `basis()` fails, so locking gets that behaviour without new code.

`Job.auto_shortlist` defaults to on in the model, in the form's defaults and in `_ensure_schema`, and an empty value counts as
on.

## Goals / Non-Goals

**Goals:** one place that answers "is it locked, and why?", used by both the system and the job form; any doubt means locked.

**Non-Goals:** writing the result file, defining the fairness test's pass rule, any override switch.

## Decisions

**1. A new module, `app/fairness_gate.py`, reads the result.** It returns a state (`open`, `missing`, `failed`, `unreadable`
or `outdated`) with the result's date and the sentence for the form. Anything unexpected is `unreadable`, so it can't raise.
Alternative: put it in `shortlisting.py`. Rejected, because the job form and US-28 need it too.

**2. The result is a file in the code, `app/data/fairness_result.json`.** It holds `result` ("pass" or "fail"), `date`
(YYYY-MM-DD) and `fingerprint`. It is read on every check. US-28 writes it. This is the approved stage 5 design: a pass is
reviewed and released like code. No environment variable can point elsewhere or skip the check. Alternative: a database row.
Rejected, because a pass on one database says nothing about the code running on another.

**3. The fingerprint is a hash of whole files plus the live settings.** Files: `parser.py`, `skill_matching.py`,
`skill_library.py`, `scoring.py`, `claude_client.py`, `screening/timeline.py`, `screening/base.py` and `orchestration/processing.py`, with line endings made the same so
Windows and Linux agree. They are hashed once, when the app starts, because that is the code running. The model and vote count
for `skill_match` are read on each check. Alternative: hash only chosen functions or prompts. Rejected, because a missed helper
would leave a changed scoring unlocked. The cost is that even a comment edit in these files locks it.

**4. `basis()` gains the lock, the AI second score and the matching method.** `Application.match_data["method"]` must be
`"ai"`. A missing value counts as not AI.

**5. The refusal runs first in `job_save`,** before any skill library write or AI call. It returns the form with status 409,
the typed values and the reason, and records `job_auto_shortlist_refused`. A saved change records
`job_auto_shortlist_changed`, as `auto_reject` already does. A disabled box sends no value, so saving while locked stores off.

**6. Tests that need an automatic shortlist open the lock themselves.** A shared fixture stores a matching pass and marks
stubbed matches as AI. Existing assertions stay as they are; only the set-up changes. The processing comparison script does the
same, so its recorded results stay unchanged.

## Project rules check

| Rule | How this complies |
|---|---|
| I. Masked data only | Nothing new reaches an AI |
| II. Automated decisions | Adds three conditions, removes none. Needs the owner's approval as version 3.5.0 |
| III. Explainable scoring | Scores still follow from stored matches. |
| IV. Outside failures | The check makes no network call. If it fails, scoring continues and nobody is shortlisted |
| V. Interviews | Not touched |
| VI. Audited | The refusal, the setting change and any withdrawal are recorded |
| Data protection | The result file has no candidate data. The refusal record holds the job title only |

## Risks / Trade-offs

- [An edit to a hashed file locks it, though scores are the same] → Safe side. A new fairness run is needed before it reopens.
- [A planted instruction can still raise a score] → It cannot shortlist anyone while locked, and a person decides. US-28 tries
  planted ones on the real model before a pass is possible.
- [Some AI votes fail and fewer are combined] → Still counts as AI matching. US-28 can tighten this if repeat runs show it
  matters.
- [Recruiters expect automatic shortlists] → The form gives the reason, and suggestions still appear.

## Migration Plan

No data step. The lock works from the first start with the new code. Unconfirmed automatic shortlists stay until answered or
re-scored. To undo the release, go back to the previous commit; automatic shortlisting would then be on again for jobs whose
stored setting is on.
