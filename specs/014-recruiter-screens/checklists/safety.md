# Privacy and Decision-Safety Requirements Checklist: Recruiter Screens

**Purpose**: Check that the requirements on privacy, decisions and audit are complete and clear
**Created**: 2026-12-23
**Feature**: [spec.md](../spec.md)
**Ownership**: `[x]` means the reviewer judges the requirement well written. It does not mean the work is built.

## Privacy

- [ ] CHK001 Is it stated which resume-derived text on each screen must be identity-masked? [Clarity, Spec FR-020]
- [ ] CHK002 Is it stated where the candidate's name and contact details may still appear? [Completeness, Spec FR-020]
- [ ] CHK003 Is it stated that filter values in the page address carry no candidate data? [Completeness, Contract ui.md]

## Decisions and automation

- [ ] CHK004 Is "no change to scores, suggestions, decisions or screening rules" stated as a requirement? [Completeness, Spec FR-019]
- [ ] CHK005 Are Confirm, Overturn, Mark checked, Resume processing and Decide each required to keep working? [Coverage, Spec FR-003, US1-6, SC-006]
- [ ] CHK006 Is it clear that the overlap note creates no finding, count or warning? [Clarity, Spec FR-006]

## Missing data

- [ ] CHK007 Are requirements defined so that a check that did not run is never read as a pass? [Coverage, Spec FR-010]
- [ ] CHK008 Is the treatment of candidates without data for an active filter specified, including telling the recruiter? [Completeness, Spec FR-015]
- [ ] CHK009 Is "not shown in the resume" distinct from "not yet processed"? [Clarity, Spec FR-008, Edge Cases]

## Fair use of filters

- [ ] CHK010 Is "has this skill" defined the same way for the filter as for the score? [Consistency, Spec FR-012, Research 4]
- [ ] CHK011 Is it clear that filtering only changes what is listed and never a candidate's status? [Clarity, Spec FR-014, FR-019]
- [ ] CHK012 Are inferred matches required to be visibly marked where they let a candidate through? [Coverage, Spec FR-022]
- [ ] CHK013 Is the risk of a maximum-experience filter acting as a stand-in for age considered and accepted? [Gap, Spec FR-013]

## Audit

- [ ] CHK014 Are the audit requirements for viewing candidate data on the redesigned tabs specified? [Completeness, Spec FR-021]

## Notes

- `/speckit-implement` reads these markers but does not change them.
