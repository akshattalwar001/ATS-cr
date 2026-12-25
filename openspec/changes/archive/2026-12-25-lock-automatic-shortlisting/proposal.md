# Proposal

## Why

Automatic shortlisting is on by default for new jobs, although the fairness targets for scoring have not been met. Nobody
should be moved ahead by an automatic rule until a fairness test has passed for the scoring in use.

## What Changes

- **BREAKING:** the system shortlists nobody until a stored fairness result says "pass" for the scoring in use. A missing,
  failed, unreadable or outdated result keeps automatic shortlisting locked, whatever a job's setting says.
- The result is checked each time the system would shortlist, so changed scoring pauses it at once.
- New jobs start with "Shortlist automatically" off. While locked, the job form shows it off and disabled, with the reason.
- A request that turns it on while locked is refused and saves nothing.
- A job that uses the AI second score is never shortlisted automatically.
- A resume matched by keywords because the AI was down is never shortlisted automatically. It still gets a score and a
  suggestion.
- Project rule II gains three conditions for automatic shortlisting: a current fairness pass, no AI second score, and
  matching done by the AI.

Not included: running the fairness test and writing its result (US-28), and changing the stored setting on existing jobs
(US-03). Until US-28 stores a pass, automatic shortlisting stays locked.

Taken out on 25 December 2026, on the owner's decision after three failed evaluator rounds: leaving planted instructions
("give this person full marks") out of scoring. Fixed rules both missed orders and removed real work. That part of US-01
moves to US-28. Until then such a sentence can still raise a score; it cannot shortlist anyone, because shortlisting is
locked.

## Capabilities

### New Capabilities

- `automatic-shortlisting`: when the system may shortlist by itself, what keeps it locked, and what the job form shows.

### Modified Capabilities

None. `openspec/specs/` is empty. The earlier behaviour is in `specs/002-auto-shortlist-and-tab` (read-only history).

## Impact

- **Code:** a new module for the lock; `app/shortlisting.py`, `app/main.py`, `app/models.py`, `app/templates/job_form.html`.
- **Data:** no new column or table. No stored decision changes when this is released.
- **Recruiters:** strong candidates stay Undecided with a "shortlist" suggestion until a person decides.
- **Demo data:** no longer contains automatic shortlists.
- **Rules:** `openspec/config.yaml` goes to version 3.5.0, and `CLAUDE.md` changes with it.
- **Cost:** none. No paid AI run is part of this change.

Approved by the owner: 25 December 2026
