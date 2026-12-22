# Privacy and Safety Checklist: OpenTelemetry Tracing

**Purpose**: Test whether the spec 006 requirements on masked data, content recording, non-blocking behaviour, offline
tests and viewer swapping are complete, clear and consistent before implementation.
**Created**: 2026-12-22
**Feature**: [spec.md](../spec.md) | [plan.md](../plan.md)

**Ownership**: reviewer-owned. `[x]` means the reviewer judged the requirement well written; it does not mean the
feature is built.

## Requirement Completeness

- [x] CHK001 - Does the spec list every kind of personal data that must never appear in a default trace (names, emails, phones, resume text, prompts, responses), and does it cover candidate data in interview answers too? [Completeness, Spec §FR-006]
- [x] CHK002 - Are requirements defined for what content recording captures for interview agents, whose inputs include candidate answers rather than resume text? [Gap, Spec §FR-007]
- [x] CHK003 - Is a retention or clean-up expectation stated for traces held by the local viewer when content recording was on? [Gap, Assumption]
- [x] CHK004 - Are requirements stated for what happens to spans buffered in memory when the app stops? [Completeness, Spec §Edge Cases]
- [x] CHK005 - Does the spec require the evaluation traces to follow the same privacy rules as application traces? [Gap, Spec §FR-016]

## Requirement Clarity

- [x] CHK006 - Is "the identity-masked text the AI receives" defined precisely enough to rule out recording any intermediate or raw text? [Clarity, Spec §FR-007]
- [x] CHK007 - Is "a short limit" for error messages quantified? [Ambiguity, Spec §FR-005]
- [x] CHK008 - Is "a short bounded buffer" quantified (size or time) so dropping behaviour is predictable? [Ambiguity, Spec §Edge Cases]
- [x] CHK009 - Is "negligible overhead" with tracing off defined measurably? [Clarity, Spec §US2 AC1]
- [x] CHK010 - Is "no noticeable delay" in US2 consistent with the 5% limit in SC-003? [Consistency, Spec §US2, §SC-003]

## Requirement Consistency

- [x] CHK011 - Do FR-006 (no content by default) and FR-007 (opt-in content) state the same set of excluded fields when content recording is on (for example, are names still excluded if they appear inside a masked prompt)? [Consistency, Spec §FR-006, §FR-007]
- [x] CHK012 - Is the "one place feeds both" rule (FR-015) consistent with spans for skipped AI steps described in the edge cases? [Consistency, Spec §FR-015, §Edge Cases]
- [x] CHK013 - Are viewer-neutral requirements (FR-009, FR-016) consistent with the assumption that the viewer may show attributes plainly? [Consistency, Spec §Assumptions]

## Acceptance Criteria Quality

- [x] CHK014 - Can SC-004 (no personal data in default traces) be checked objectively, with the fields to search for listed? [Measurability, Spec §SC-004]
- [x] CHK015 - Is the baseline for SC-003's 5% limit defined (same machine, same batch, tracing off)? [Measurability, Spec §SC-003]
- [x] CHK016 - Is SC-006 ("exactly one file") measurable given that new pipeline steps would also need a call site? [Clarity, Spec §SC-006]

## Scenario and Edge Case Coverage

- [x] CHK017 - Are requirements defined for a mis-set destination that points at a non-local host, given "local only for now"? [Gap, Spec §Edge Cases]
- [x] CHK018 - Is the behaviour specified when content recording is on but tracing is off? [Edge Case, Gap]
- [x] CHK019 - Are failures of the tracing setup itself at startup (not just export) covered? [Coverage, Spec §FR-011]
- [x] CHK020 - Are concurrent evaluation cases covered by the "never mix spans" requirement? [Coverage, Spec §Edge Cases]

## Dependencies and Assumptions

- [x] CHK021 - Is the minimum viewer version needed to display the generative-AI attributes stated as an assumption? [Assumption, Spec §Assumptions]
- [x] CHK022 - Is the reliance on libraries "already installed" made explicit as a version requirement, so an upgrade of another library cannot remove them? [Dependency, Spec §Assumptions]

## Notes

- Reviewed 2026-12-22 by the assistant at the owner's request, leniently for the development phase. Gaps were
  answered with one-line rules in spec.md "Development-phase decisions" (CHK002, 003, 004, 005, 007, 008, 009, 015,
  017, 018, 021, 022). CHK010, 011, 012, 013, 016, 019, 020 accepted as adequate for now.
- Revisit this checklist before tracing is used with real candidate data or a shared viewer.
- `/speckit-implement` reads this checklist's state but never changes the markers.
