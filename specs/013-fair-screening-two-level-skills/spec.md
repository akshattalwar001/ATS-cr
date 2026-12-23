# Feature Specification: Fair screening and a two-level skill model

**Feature Branch**: `013-fair-screening-two-level-skills`

**Created**: 2026-12-23

**Status**: Implemented

**Input**: Owner walkthrough feedback of 2026-12-23 (TODO.md "Walkthrough feedback", items 5 and 6), refined into an approved brief: overlapping roles must never reject a candidate on any job; skills form exactly two levels (a family made of indivisible skills), with no chains, no invented parts and no double counting; the existing library is cleaned up only after the owner approves.

**Changes earlier specs**: `specs/001-resume-integrity-screening` (overlapping full-time roles are no longer a finding) and `specs/012-semantic-skill-matching` (a new skill no longer gets suggested components; the library has exactly two levels). Where they disagree, this spec wins.

## Clarifications

### Session 2026-12-23

- Q: When a job lists a family and one of its parts, how are they combined? → A: Keep the specific skills; the family covers only its remaining parts (owner, brief approval).
- Q: (analyze) When a family is a part of another family, which side gives way? → A: The outer family keeps it as one indivisible part; the inner entry loses its own parts (DevOps keeps Docker; Docker has no parts). Replaces the earlier "inner family stays" answer.
- Q: (analyze) Should the title drop and jump checks ignore roles that overlap in time? → A: Yes. Titles are compared only between roles that follow one another.
- Q: How does the one-time re-score of all jobs start? → A: Automatically, once, in the background at the next app start (like spec 012's go-live re-score), and it can be turned off with a setting.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Overlapping roles never reject a candidate (Priority: P1)

A contractor lists two engagements whose dates overlap. Today the integrity check treats that as a factual finding and rejects the candidate automatically, even when their skills fit the job well (a Salesforce Developer candidate with 8 of 11 required skills was rejected this way). From now on, overlapping roles are treated as normal working patterns: they raise no finding and never reject anyone, on any job. Applications already rejected only for an overlap are given back to normal scoring.

**Why this priority**: Wrong automatic rejections of qualified people are the most harmful defect the owner found; they also undermine trust in automated decisions.

**Independent Test**: Process a resume with two full-time roles overlapping by six months for any job: no timeline finding is stored and the application is not rejected. Then re-score a job where an application was rejected only for an overlap: the rejection is withdrawn and audited, while a rejection a recruiter confirmed stays.

**Acceptance Scenarios**:

1. **Given** a resume with two full-time roles whose dates overlap by more than one month, **When** it is screened for any job, **Then** no timeline finding is recorded for the overlap and screening does not reject it.
2. **Given** an application rejected automatically only because of an overlap finding and not yet confirmed by a recruiter, **When** the system re-scores all jobs after this change, **Then** the overlap finding is removed, the automatic rejection is withdrawn (audited), and the application is decided by the normal rules (it may then be shortlisted automatically, suggested for review or suggested for rejection by score).
3. **Given** an application with an overlap finding and another factual finding (for example hidden text), **When** it is re-scored, **Then** the overlap finding is removed and the rejection stays, based on the remaining finding.
4. **Given** an application whose rejection a recruiter confirmed or decided, **When** the re-score runs, **Then** its status is unchanged.
5. **Given** a resume whose job titles drop or jump implausibly between roles that follow one another, **When** screened, **Then** the title checks flag it as before.
6. **Given** a senior role and a junior-titled contract that run at the same time, **When** screened, **Then** no title drop or jump is recorded between them.

---

### User Story 2 - Skills have exactly two levels, with no invented parts (Priority: P1)

A recruiter thinks of a skill family (Salesforce) as made of individual skills (Salesforce Apex, Salesforce Flow, Salesforce administration, Lightning Web Components). Each individual skill is a single unit: Apex triggers, classes and batch Apex are concepts inside Salesforce Apex, not parts of it. Today every unknown skill is turned into a family with five or six made-up parts, and parts can themselves be families (cloud → GCP → BigQuery), forming chains. From now on a skill is either a family made of individual skills or one individual skill; an individual skill is never broken down further, and no chain or loop can be created.

**Why this priority**: The invented parts let a candidate be credited "through components" from concepts, and chains make matching and scoring hard to explain.

**Independent Test**: Save a job with a skill the library does not know ("Leankor"): it is added as one individual skill with no parts. Try to add "GCP" (a family) as a part of "Cloud" on the Skill library page: it is refused with a clear message.

**Acceptance Scenarios**:

1. **Given** a job skill the library does not know, **When** the recruiter uses Fill the form or saves the job, **Then** it is added to the library as one individual skill with no parts, marked new.
2. **Given** a recruiter edits a library entry, **When** they add a part that is itself a family, or a part that would make the entry contain itself, **Then** the change is refused with a message naming the conflicting skill, and nothing is saved.
3. **Given** a recruiter turns an individual skill into a family by adding parts on the Skill library page, **When** saved, **Then** it becomes a family only if none of its parts is a family and it is not itself a part of another family; otherwise the save is refused with the reason.
4. **Given** a resume describing Apex triggers for a job requiring Salesforce Apex, **When** it is matched, **Then** Salesforce Apex is matched directly (or inferred) with the quote; it is never shown as "matched through components" from concepts.
5. **Given** a resume describing Salesforce Flow work for a job requiring the family Salesforce, **When** it is matched, **Then** Salesforce is matched through its part Salesforce Flow, as in spec 012.

---

### User Story 3 - Each resume line counts once when a job lists a family and its parts (Priority: P2)

A recruiter's job lists Salesforce and also Salesforce Apex and Salesforce Flow as required skills. Today one Apex line earns credit twice. From now on the specific skills stay as their own job skills and the family covers only its remaining parts. The recruiter sees this under "Skills as matched" and can undo it.

**Why this priority**: Double counting inflates scores and spreads the required-skill points thinly, but it only affects jobs that list overlapping skills.

**Independent Test**: Save a job requiring Salesforce, Salesforce Apex and Salesforce Flow; the form shows that Salesforce covers its remaining parts only. Score a resume whose only Salesforce evidence is one Apex line: Salesforce Apex is matched, and Salesforce is not credited from that same line.

**Acceptance Scenarios**:

1. **Given** a job listing a family and one or more of its parts in any of its skill lists, **When** the job is filled, saved or re-scored, **Then** the listed parts stay as job skills and the family is narrowed to its other parts, and "Skills as matched" says so in plain words (for example "Salesforce: counted without Salesforce Apex and Salesforce Flow, which are listed separately").
2. **Given** a narrowed family, **When** the recruiter chooses to undo the narrowing for that job and saves, **Then** the family counts all its parts again for that job and the choice is audited.
3. **Given** a narrowed family with no remaining parts, **When** the job is saved, **Then** the family is dropped from that job's list with the reason shown, since its parts are all listed separately.
4. **Given** a resume with evidence only for a separately listed part, **When** scored, **Then** that evidence credits the part and does not also credit the family.

---

### User Story 4 - The owner reviews a one-time clean-up of the existing library (Priority: P2)

The library already holds chains (16 parts that are themselves families) and job-made skills with invented parts. The system prepares a clean-up proposal that brings every entry in line with the two-level rule. The owner reviews each proposed change on a page and approves (or rejects) it before anything changes.

**Why this priority**: The new rules prevent new problems; this fixes the existing ones, but it needs a person's review because it changes how existing jobs are matched.

**Independent Test**: Open the clean-up page on the demo data: it lists each entry that breaks the rule and the proposed fix. Nothing in the library has changed. Approve one change: only that entry changes, it is audited, and affected open jobs are flagged for re-scoring.

**Acceptance Scenarios**:

1. **Given** library entries that break the two-level rule, **When** the owner opens the clean-up page, **Then** each is listed with what is wrong (a chain, invented parts) and the proposed fix (for a chain, the inner family stays a part of the outer one and becomes an individual skill; for invented parts, the entry becomes an individual skill), with the jobs that use it.
2. **Given** the clean-up page, **When** nothing is approved, **Then** the library and all jobs are unchanged.
3. **Given** a proposed change, **When** the owner approves it, **Then** that change is applied, audited with the entry and what changed, and the open jobs that use it are re-scored (or flagged for re-scoring).
4. **Given** a proposed change, **When** the owner rejects it, **Then** it is not applied, the decision is audited, and the entry stays flagged as breaking the rule until it is fixed by hand on the Skill library page.

---

### Edge Cases

- A role marked part-time, contract or freelance overlapping a full-time role: no finding (as before).
- Overlap findings stored by an earlier run on an application whose rejection a recruiter already confirmed: the finding is removed on re-score, but the confirmed decision is not changed; the candidate page still shows the recruiter's decision.
- Re-score interrupted part-way (app restarted): it continues where it stopped and never re-scores a job twice for this change.
- A job whose skills were already saved with a chain: matching uses the two-level reading (a part that is a family counts as one individual skill for that job) until the clean-up is approved.
- Two families sharing a part (Salesforce administration in several families): allowed; the part is still one individual skill.
- A recruiter lists a part twice under different names (Apex and Salesforce Apex): the library alias lookup maps both to one skill, which is listed once.
- AI unavailable when a new skill is normalised: the name is kept as typed as one individual skill (unchanged behaviour).
- The seed build produces a chain: the build refuses to write the seed and names the entries.
- An application automatically rejected for an overlap that a recruiter already overturned or decided: it is a person's decision and the re-score leaves it unchanged.
- An application whose overlap finding is removed but that still has an AI plausibility note: the rejection is withdrawn (a note alone never rejects), and the note still prevents automatic shortlisting, as today.
- Jobs closed at the time of the re-score: included; every job's applications are re-scored.
- AI unavailable during the re-score: matching falls back to keyword matching as in any re-score; the factual screening checks run in code, so withdrawals still happen.
- A clean-up proposal that no longer applies when approved (the library changed after the page was opened): refused with a notice, nothing changed.
- A rejected clean-up proposal can be approved later from the same page; both decisions stay in the audit log.

## Requirements *(mandatory)*

### Functional Requirements

**Overlapping roles**

- **FR-001**: Integrity screening MUST NOT record a finding for overlapping roles, whatever the roles are called and for every job.
- **FR-002**: The title regression and title jump checks MUST compare only roles that follow one another (never two roles that overlap by more than one month), and MUST NOT report a drop when a role running alongside the later one holds a comparable level. Every other screening check MUST behave as before.
- **FR-003**: Once after this change, the system MUST re-score every job's applications (open and closed jobs) automatically in the background at the next app start (a setting can turn this off, as for spec 012's go-live re-score). During it, stored overlap findings (timeline findings recording an overlap of roles, as opposed to title drops or jumps) MUST be removed, and an automatic screening rejection (including one based only on a title comparison between overlapping roles) not yet confirmed by a recruiter that has no factual finding left MUST be withdrawn and audited as a screening rejection withdrawal; the candidate page then shows the application as undecided with the timeline check passed, and the audit log shows the withdrawal.
- **FR-004**: The re-score MUST NOT change any decision a recruiter made or confirmed, MUST be resumable after a restart, and MUST record its start and end in the audit log.

**Two-level skill model**

- **FR-005**: Every library entry MUST be either a family (with one or more parts) or an individual skill (with no parts). Every part MUST be an individual skill; a family MUST NOT be a part of another entry; no entry MAY contain itself directly or through others.
- **FR-006**: Skill normalisation (Fill the form, Save, Re-score) MUST add a skill the library does not know as one individual skill with no parts. It MUST NOT invent parts. It MAY map an unknown name to an existing family or individual skill when the name is an alternative name of it.
- **FR-007**: Every way of creating or changing library entries (normalisation, the job form, the Skill library edit and merge actions, the seed build) MUST refuse a change that breaks FR-005 and say which skill causes the conflict.
- **FR-008**: Concepts inside an individual skill MUST NOT be stored or scored as parts. They MAY be given to the AI as hints for recognising evidence of the skill; any match still needs a verified quote.
- **FR-009**: Matching MUST report "matched through components" only for a family, through one of its parts. An individual skill is matched directly, inferred, or not found.

**No double counting**

- **FR-010**: When a job lists a family and one or more of its parts (as required or nice-to-have; must-haves earn no points and are never narrowed), the system MUST keep the listed parts as their own job skills and narrow the family to its remaining parts for that job. When no parts remain, the family MUST be dropped from that job with the reason shown.
- **FR-011**: The job form's "Skills as matched" MUST show each narrowing or drop in plain words, and the recruiter MUST be able to undo it for that job; undoing is audited.
- **FR-012**: One piece of resume evidence (a verified quote, compared after folding case and punctuation) MUST credit at most one job skill: evidence for a separately listed part credits that part and not the narrowed family. Narrowing applies across the job's lists (a part listed as nice-to-have narrows a required family).

**Library clean-up**

- **FR-013**: The system MUST offer a clean-up page, for logged-in recruiters, that lists every library entry breaking FR-005 and every job-made entry whose parts were invented by the AI, each with the problem, the proposed fix and the jobs using it.
- **FR-013a**: For a chain (a family that is a part of another family), the proposed fix MUST keep it as a part of the outer family and remove its own parts, making it an individual skill (DevOps keeps Docker; Docker has no parts). For a job-made entry with AI-invented parts, the proposed fix MUST likewise make it an individual skill.
- **FR-013b**: The starting skill library shipped with the app MUST itself satisfy FR-005, so a new or reset installation holds no chain.
- **FR-014**: The clean-up MUST change nothing until a person approves a proposed change; approving or rejecting each change MUST be audited with the entry and the change.
- **FR-015**: After an approved change, the open jobs that use the entry MUST be re-scored or flagged for re-scoring.
- **FR-016**: Until an entry is fixed, matching MUST treat any part that is itself a family as one individual skill, so no chain is ever followed.

**General**

- **FR-017**: Only identity-masked text MAY reach any AI step; the score MUST stay the fixed rules over quote-verified matches; all new tests MUST run offline.
- **FR-018**: Specs 001 and 012 MUST each carry a note pointing to this spec for the changed behaviour.

### Key Entities

- **Skill (library entry)**: a family or an individual skill; name, alternative names, parts (families only), source (seed, job, recruiter), reviewed flag.
- **Job skill list**: the job's required, nice-to-have and must-have skills, plus, per family, the parts it does not count for this job because they are listed separately (and whether the recruiter undid that).
- **Clean-up proposal**: one proposed change to one library entry: the problem, the fix, the jobs affected, and its state (proposed, approved, rejected) with who decided and when.
- **Screening finding**: unchanged, except that overlap findings are no longer created and existing ones are removed by the re-score.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 0 applications are rejected by screening because of overlapping roles, on any job, after the change.
- **SC-002**: On the demo data, all 7 applications rejected only for an overlap and not confirmed by a recruiter have their automatic rejection withdrawn after the re-score, and 0 recruiter decisions change.
- **SC-003**: After the owner approves the clean-up, 0 library entries have a part that is a family, and 0 entries have AI-invented parts; any attempt to create one is refused 100% of the time.
- **SC-004**: For a job listing a family and its parts, each resume line credits at most one job skill (verified on the skill-matching evaluation set).
- **SC-005**: A recruiter can see, for every narrowed family, why it was narrowed and undo it in one action.
- **SC-006**: The skill-matching and screening evaluation sets are updated and show no drop in correct matches for skills that were not affected.

## Assumptions

- Overlaps disappear as findings entirely; showing roles side by side as neutral information belongs to the timeline view in spec 014.
- The re-score reuses the existing resumable re-score mechanism from spec 012's go-live, as a second one-time run started automatically at app start, and calls the AI as a normal re-score does.
- The clean-up page is available to every logged-in recruiter (the app has no separate owner role); the audit log records who decided.
- A recruiter can still make an individual skill a family by hand on the Skill library page, within the two-level rule.
- Shared parts across families are allowed.
- Alternative names stay as they are; concepts are not added as alternative names unless they truly name the same skill.
