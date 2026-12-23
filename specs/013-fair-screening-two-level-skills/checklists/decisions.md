# Automated Decisions & Scoring Fairness Checklist: Fair screening and a two-level skill model

**Purpose**: Unit tests for the requirements on automated decisions, audit, deterministic scoring and the library clean-up (spec 013)
**Created**: 2026-12-23
**Feature**: [spec.md](../spec.md) · [plan.md](../plan.md)

**Ownership**: reviewer-owned. `[x]` means the reviewer judged the requirement well written, not that it is built. `/speckit-implement` reads these markers and does not change them.

## Requirement Completeness

- [ ] CHK001 - Are the conditions under which an automatic screening rejection is withdrawn stated completely (unconfirmed, overlap was the only factual basis)? [Completeness, Spec §FR-003]
- [ ] CHK002 - Is it specified what happens to an application that was automatically rejected for an overlap and then overturned by a recruiter before the re-score? [Gap, Spec §FR-004]
- [ ] CHK003 - Is the outcome defined for an application whose rejection is withdrawn and that then qualifies for automatic shortlisting? [Completeness, Spec §US1 scenario 2]
- [ ] CHK004 - Are audit requirements listed for every new user-visible or automated action (withdrawal, keep-whole toggle, clean-up approve/reject, refused edits, re-score start/end)? [Completeness, Spec §FR-004, §FR-011, §FR-014; Plan §Constitution Check]
- [ ] CHK005 - Is it defined what the candidate page shows after a withdrawal, so a recruiter can see the earlier automatic rejection was reversed and why? [Gap]

## Requirement Clarity

- [ ] CHK006 - Is "the only factual basis was an overlap" defined precisely enough to tell apart an overlap finding from a title regression or jump finding of the same check? [Clarity, Spec §FR-003]
- [ ] CHK007 - Is "family" vs "individual skill" defined in terms a reviewer can check against library data (has parts or not)? [Clarity, Spec §FR-005, Data model]
- [ ] CHK008 - Is "AI-invented parts" defined by an observable property rather than by intent? [Clarity, Spec §FR-013; Research §R7]
- [ ] CHK009 - Is "one piece of resume evidence" defined (a quote, a line, an inference line) for the one-line-one-skill rule? [Ambiguity, Spec §FR-012]
- [ ] CHK010 - Is it clear whether the narrowing of a family applies across lists (a part listed as nice-to-have narrowing a required family)? [Clarity, Spec §FR-010]

## Requirement Consistency

- [ ] CHK011 - Is FR-009 ("through components" only for families) consistent with the credit rules, so that relabelling an individual skill's match as direct never changes its points? [Consistency, Spec §FR-009, §FR-017]
- [ ] CHK012 - Do the spec's statements about recruiter decisions (FR-004, US1 scenario 4) agree with constitution Principle II on confirmed automated decisions? [Consistency]
- [ ] CHK013 - Are the clean-up's chain fix (FR-013a) and the interim matching rule (FR-016) consistent, so a chain is read the same way before and after approval? [Consistency]
- [ ] CHK014 - Do specs 001 and 012 carry notes that match what this spec changes, with no remaining contradictory acceptance scenario? [Consistency, Spec §FR-018]

## Acceptance Criteria Quality

- [ ] CHK015 - Can SC-002 (7 overlap-only demo rejections withdrawn, 0 recruiter decisions changed) be measured from stored data and the audit log alone? [Measurability, Spec §SC-002]
- [ ] CHK016 - Is SC-006 ("no drop in correct matches for skills not affected") tied to a named evaluation set and a baseline to compare against? [Measurability, Spec §SC-006]
- [ ] CHK017 - Is the score's determinism stated as a checkable criterion (same stored matches and library give the same score) after the narrowing is introduced? [Acceptance Criteria, Spec §FR-017; Plan §R6]

## Scenario Coverage

- [ ] CHK018 - Are requirements defined for an application with both an overlap finding and an AI plausibility note (no factual finding left, but a note remains)? [Coverage, Spec §US1]
- [ ] CHK019 - Are requirements defined for jobs that are closed at the time of the re-score? [Coverage, Spec §FR-003; Research §R2]
- [ ] CHK020 - Is the recruiter's undo of a narrowing covered for the case where the library later changes the family's parts? [Coverage, Spec §FR-011]
- [ ] CHK021 - Are requirements defined for approving a clean-up proposal that no longer applies because the library changed after the page was opened? [Coverage, Contracts §routes]

## Edge Case & Recovery Coverage

- [ ] CHK022 - Is the behaviour specified when the re-score is interrupted, including that no job is processed twice and none is skipped? [Recovery, Spec §FR-004]
- [ ] CHK023 - Is it specified what happens when the AI is unavailable during the re-score (keyword fallback, no blocked rejections)? [Exception Flow, Gap]
- [ ] CHK024 - Is the behaviour defined when a refused library edit comes from an automated writer (gate 1, seed build) rather than a recruiter screen? [Edge Case, Spec §FR-007]
- [ ] CHK025 - Is it defined whether rejecting a clean-up proposal can be revisited (approved later) and how that is audited? [Gap, Spec §FR-014]

## Non-Functional, Dependencies & Assumptions

- [ ] CHK026 - Is the cost of the one-time re-score (AI calls per application) stated so the owner can decide on running it? [Assumption, Research §R2]
- [ ] CHK027 - Is the assumption that every logged-in recruiter may approve clean-up changes recorded with its risk (no owner role)? [Assumption, Spec §Assumptions]
- [ ] CHK028 - Is masking (Principle I) restated for every AI step this spec touches (gate 1 names only, matching masked text)? [Dependency, Spec §FR-017]

## Notes

- Generated for a reviewer before implementation. Items left unchecked are prompts for the review, not blockers by themselves.
