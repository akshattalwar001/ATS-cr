# Research: Automatic Shortlisting and Shortlisted Tab

Decisions made while planning, with the alternatives considered.

## R1. What qualifies an application

**Decision**: Qualify when `auto_status == "shortlist"` after scoring, word count is at least
`MIN_WORDS`, the application has no `ScreeningFinding` rows at all, `Job.auto_shortlist` is on,
`status == "new"`, `decided_by_human` is false, and `shortlist_locked` is false.

**Rationale**: `scoring.decide()` already encodes "score at or above the shortlist threshold and no
knockout missed" and is the explainable rule recruiters see on the candidate page. Reusing it
guarantees the automatic decision matches the suggestion label and adds no second threshold.

**Alternatives**: a separate "auto threshold" per job (rejected: two numbers to explain, FR-012
forbids other attributes); allowing AI notes as non-blocking (rejected: the spec says any finding,
factual or note, sends the application to a person).

## R2. Where it runs

**Decision**: In `process_application`, after `run_screening` and before the AI review, inside its
own try/except that audits `shortlist_error` and continues.

**Rationale**: Findings and any automatic rejection exist by then, so rejection wins (FR-014) simply
because a rejected application is no longer `new`. Placing it before `generate_review` keeps the
decision independent of the slow AI call.

**Alternatives**: a separate background job (rejected: extra moving part, and a window where an
application looks undecided).

## R3. Marking the decision and the recruiter's response

**Decision**: Reuse the screening pattern. `decision_source = "shortlist"` and
`shortlist_state` in `auto` / `confirmed` / `overturned` / `withdrawn`, with timestamps and the
reviewer. Confirm sets `decided_by_human=True`, `decision_source="recruiter"` and state `confirmed`.
Overturn sets the new status, `decided_by_human=True`, `shortlist_locked=True`, state `overturned`.

**Rationale**: Setting `decided_by_human` on confirm and overturn means screening's rejection rule,
the rescore path and the shortlisting rule all already refuse to touch the application. The
decide route handles the same transitions when a recruiter uses the main decision form.

**Alternatives**: a separate confirmation table (rejected: more schema for no extra behaviour).

## R4. Withdrawal

**Decision**: On every scoring run, if the state is `auto` and the application no longer qualifies
(threshold raised, new finding, setting turned off, score dropped), set `status="new"`,
`decision_source=""`, state `withdrawn`, and audit `shortlist_withdrawn` with the reason. A
confirmed or human-decided application is never touched. A withdrawn application that qualifies
again may be shortlisted again.

**Rationale**: Matches FR-008. Withdrawal only touches decisions the system itself made and no
person confirmed.

**Interaction with screening**: `apply_rejection_rule` rejects an application whose state is `auto`
the same way as any `new` one, and marks its shortlist state `withdrawn`. Because it only skips
human-decided applications, a confirmed shortlist is safe.

## R5. The tab

**Decision**: `GET /recruiter/shortlisted` with optional `job` and `source=system` query
parameters, a navigation entry named "Shortlisted" beside Jobs, and a count card on the dashboard.
Sorted by the time it was shortlisted, newest first. Source column: "System (not confirmed)",
"System (confirmed)" or "Person".

**Rationale**: Mirrors the existing `/recruiter/screening` queue page; one query, no new client
code. "Here" in the request is the Jobs workspace, so navigation plus the dashboard are the two
entry points.

## R6. Job setting and existing data

**Decision**: `Job.auto_shortlist` boolean, default true. `_ensure_schema` adds the column with
default 1, so existing jobs are on (FR-009). No backfill: applications scored before this ships
are shortlisted only when next re-scored ("Re-score all" on the job page).

**Rationale**: A silent backfill would change many candidates at deploy time without an audit
trail tied to a scoring run.

## R7. Tests that currently assume high scorers stay undecided

**Decision**: Existing tests that assert `status == "new"` for a high-scoring clean resume (in
`tests/test_screening_flow.py` and `tests/test_app.py`) are pinned by creating their job with
`auto_shortlist=False`, or updated where the test is about the new behaviour. New behaviour has
its own tests.

**Rationale**: Keeps old tests about what they were about, and adds explicit coverage of the new
rule.
