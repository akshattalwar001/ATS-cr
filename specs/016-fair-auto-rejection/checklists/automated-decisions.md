# Automated Decisions Checklist: Screening Stops Rejecting Normal Careers

**Purpose**: Check that the requirements for automated rejection are complete, clear and safe for candidates
**Created**: 2026-12-23
**Feature**: [spec.md](../spec.md)

**Ownership**: this is the reviewer's list. `[x]` means the reviewer finds the requirement well written, not that the code is done.

## Who can be rejected, and why

- [x] CHK001 Is every finding type assigned to exactly one group, serious or note to check? [Completeness, Spec §FR-001, §FR-002, §FR-004]
- [x] CHK002 Is the outcome defined for several notes together, and for a note alongside a serious finding? [Coverage, Spec §Edge Cases]
- [x] CHK003 Is the treatment of findings from older rules, such as overlapping roles, specified? [Coverage, Spec §US3]
- [x] CHK004 Are the requirements for near-empty resumes consistent with the new setting? [Consistency, Spec §Edge Cases]
- [x] CHK005 Is the effect of notes on automatic shortlisting stated, and consistent with the constitution? [Consistency, Spec §FR-003]

## The per-job setting

- [x] CHK006 Is the starting value defined for both new and existing jobs? [Completeness, Spec §FR-005]
- [x] CHK007 Is it clear when a change of the setting takes effect, in both directions? [Clarity, Spec §Edge Cases, §FR-009]
- [x] CHK008 Is the deciding job specified when one finding concerns applications to two jobs? [Clarity, Spec §FR-007]
- [x] CHK009 Is it stated that the AI can never change the setting? [Coverage, Spec §FR-008]

## Correcting past rejections

- [x] CHK010 Are the applications the correction may change, and those it must leave alone, both defined? [Completeness, Spec §FR-013, §FR-014]
- [x] CHK011 Is the resulting state of a corrected application specified, including its suggestion? [Clarity, Spec §FR-013]
- [x] CHK012 Are repeat runs and an interrupted run addressed? [Recovery, Spec §US3, §Edge Cases]
- [x] CHK013 Is contact with candidates and automatic shortlisting during the correction ruled out? [Coverage, Spec §FR-014]

## People stay in charge

- [x] CHK014 Are decisions made, confirmed or overturned by a person protected in every scenario? [Coverage, Spec §FR-014, §SC-005]
- [x] CHK015 Is it specified what a recruiter sees when a serious finding did not lead to a rejection? [Completeness, Spec §FR-011]
- [x] CHK016 Are the labels and the reason shown for a rejection specified consistently across screens? [Consistency, Spec §FR-010, §FR-012]
- [x] CHK017 Are audit requirements defined for setting changes, withdrawals and rejections? [Traceability, Spec §FR-008, §FR-009, §FR-014]

## Measurability and scope

- [x] CHK018 Can each success criterion be checked with a count? [Measurability, Spec §SC-001 to §SC-006]
- [x] CHK019 Is the assumption that candidate-facing notices need no change here documented? [Assumption, Spec §Assumptions]
