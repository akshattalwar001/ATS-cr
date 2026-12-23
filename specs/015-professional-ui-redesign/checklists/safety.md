# Decision, Consent and Access Checklist: Professional UI Redesign

**Purpose**: Check that the requirements on automatic decisions, consent wording, access and privacy are complete and clear
**Created**: 2026-12-23
**Feature**: [spec.md](../spec.md)

**Ownership**: `[x]` means the reviewer judges the requirement well written. It does not mean the work is built.

## Automatic decisions

- [ ] CHK001 Is it stated that every automatic decision keeps its "automatic" label and its reason? [Completeness, Spec FR-012]
- [ ] CHK002 Is Overturn required to be as visible as Confirm, not just present? [Clarity, Spec FR-012]
- [ ] CHK003 Is it specified where the decision controls sit at laptop size and on narrow screens? [Clarity, Spec FR-011]
- [ ] CHK004 Is a machine suggestion required to look different from a decision? [Consistency, Data model]
- [ ] CHK005 Are scores, suggestions, decisions and audit entries explicitly excluded from change? [Completeness, Spec FR-020]

## Consent and legal wording

- [ ] CHK006 Are the texts whose wording may not change named one by one? [Clarity, Spec FR-014, UI contract]
- [ ] CHK007 Is the limit on tidying other wording clear enough to keep legal text out of it? [Clarity, Spec Assumptions]

## Nothing lost

- [ ] CHK008 Is there a list, page by page, of the actions and information that must remain? [Completeness, Spec FR-019, UI contract]
- [ ] CHK009 Are failed, not run, pending and empty states covered, so none reads as a pass? [Coverage, Spec Edge Cases, Data model]
- [ ] CHK010 Is use without scripting covered? [Coverage, Spec Edge Cases]

## Access

- [ ] CHK011 Are contrast limits given as numbers for text, large text and outlines? [Measurability, Spec FR-017]
- [ ] CHK012 Are keyboard use, visible focus, names and touch size specified for every control? [Coverage, Spec FR-018]
- [ ] CHK013 Are the screen widths to be checked stated? [Measurability, Spec FR-015]
- [ ] CHK014 Is it required that status is never shown by colour alone? [Completeness, Spec FR-004]

## Privacy

- [ ] CHK015 Is sending candidate or company data to a new outside service ruled out? [Completeness, Spec FR-021]
- [ ] CHK016 Do the identity-masking rules of specs/014 still apply to rearranged screens? [Consistency, Spec Assumptions]

## Notes

- `/speckit-implement` reads these markers but does not change them.
