# Feature Specification: Semantic Composite-Skill Matching

**Feature Branch**: `012-semantic-skill-matching`

**Created**: 2026-12-23

**Status**: Implemented

**Input**: Owner (voice, refined into approved brief v3): "move from keyword matching to using LLM to match the skills"; a normalisation gate at Fill the form and at resume parsing so composite skills (e.g. Salesforce, made up of Salesforce Flow, Salesforce Access, Salesforce maintenance) are recognised however a resume words them; "the main concept is semantic matching, the intent matching"; the AI decides inferred skills itself because of candidate volume; a detailed matched / not-matched explanation on the candidate overview; experience counted only from roles relevant to the job's skills; include the reference article's feature set (outcome matching, keyword-stuffing and coherence signals, past-applicant matching). Industry check (Workday Skills Cloud, Lightcast, ESCO, research on evidence-grounded ranking) added skill recency, an ESCO-seeded library, and stability and fairness evaluation.

> **Changed by specs/013**: a new skill no longer gets suggested components; the library has exactly two levels (a family of single skills); a family listed with some of its parts counts only the rest.

## Why this feature

Scoring today counts a skill only when its exact word, or one of 41 hand-written aliases, appears in the resume. A candidate who describes Salesforce Flow automations and Salesforce access management but never writes "Salesforce" on its own gets no credit for Salesforce. Experience is the total of every dated role, so ten years as a generic developer count the same as ten years doing the job's actual work. The owner sees qualified candidates scored low because their resume is not worded for our keywords. With thousands of applicants, recruiters cannot correct this by hand, so the system must match by meaning, decide on its own, and show exactly why.

Constitution 3.3.0 (amended and approved on 2026-12-23) allows matching by meaning when every match is stored with a quote that code verifies is in the resume, and keeps the score rule-based and reproducible from those stored matches.

## Clarifications

### Session 2026-12-23

- Q: Who may appear in "past applicants who fit" a new job? → A: Only candidates who agreed to be considered for other roles: an optional, unticked "consider me for other roles" checkbox on the careers form. Email and recruiter-upload candidates are not listed (they gave no such consent).
- Q: How much does an "inferred from work done" skill count? → A: Half credit. Direct and through-components matches count fully.
- Q: What happens to applications scored with keyword matching when the feature goes live? → A: Every open job is re-scored once in the background on first start; closed jobs keep their old scores until a recruiter re-scores them.
- Q: How does recency reduce a skill's experience value? → A: Full weight if used in the last 2 years, then 10% less per year, never below 50% (reached at 7 years or more).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Skills are matched by meaning, with proof (Priority: P1)

When a resume is processed, every required, nice-to-have and must-have skill of the job is decided as matched directly, matched through its component skills, inferred from work the resume describes, or not found. Each match quotes the resume line that proves it, and the quote is checked against the resume before the match counts. The score uses these matches.

**Why this priority**: It is the core problem the owner raised: qualified candidates missed because of wording.

**Independent Test**: Process a resume that mentions only "Salesforce Flow" and "Salesforce Access" work for a job requiring "Salesforce": the candidate is credited with Salesforce, matched through components, with both quotes shown, and the required-skills points include it.

**Acceptance Scenarios**:

1. **Given** a job requiring Salesforce and a resume describing Salesforce Flow work in a project, **When** it is processed, **Then** Salesforce is matched "through components" with the project line quoted.
2. **Given** a resume that names "PostgreSQL" for a job requiring "SQL", **When** processed, **Then** SQL is matched directly or through components with the quote.
3. **Given** a resume describing Airflow data pipelines for a job asking for "data orchestration", **When** processed, **Then** the skill may be matched as "inferred from work done", with the lines it was inferred from, and it counts at half credit in the score.
4. **Given** the AI returns a match whose quote is not in the resume, **When** the match is checked, **Then** it does not count and is recorded as discarded.
5. **Given** Claude is unavailable, **When** a resume is processed, **Then** skills are matched by today's keyword rules, scoring finishes, and the page says AI matching was unavailable.
6. **Given** a must-have keyword "EU work permit" and a resume saying "authorised to work in the EU", **When** processed, **Then** the knockout is met, with the quote; a missed knockout still sends the application to review, never to reject.

---

### User Story 2 - Job skills are normalised to a shared skill library (Priority: P1)

When a recruiter fills the job form from pasted text or saves a job, the job's skills are mapped to composite skills from a shared library. Each composite lists its component skills. The recruiter sees the composites and their components and can edit them before saving. The library starts from a standard public skills catalogue and grows from every job.

**Why this priority**: Matching resumes to composites only works if the job's skills are composites first (gate 1); everything downstream depends on it.

**Independent Test**: Paste a posting mentioning "Salesforce admin, Flows and permission sets" and click Fill the form: the required skills show the composite "Salesforce" with its components; saving the job stores them; a second job using Salesforce reuses the same library entry.

**Acceptance Scenarios**:

1. **Given** a posting with several wordings of one skill, **When** the recruiter clicks Fill the form, **Then** they are merged into one composite skill with its components listed.
2. **Given** a skill not yet in the library, **When** the job is saved, **Then** a new composite is added to the library with suggested components, marked as new.
3. **Given** a recruiter edits a composite's components on the job form or the library page, **When** saved, **Then** later matching uses the edited components, and the change is audited.
4. **Given** an existing job saved before this feature, **When** it is next opened or re-scored, **Then** its skills are normalised the same way.

---

### User Story 3 - Experience counts only relevant work, with recency (Priority: P1)

Each dated role in the resume is judged relevant or not to the job's skills, with a quote. Relevant experience is the total of relevant roles' months, overall and per skill, and the system records how recently each skill was last used. The experience points use relevant, recent experience instead of all years.

**Why this priority**: The owner asked for this explicitly; experience is 20 of 100 points.

**Independent Test**: A resume with 6 years as a support agent and 2 recent years as a data engineer, for a data engineering job needing 3 years: relevant experience is 2 years (not 8), per-skill years and "last used" dates are shown, and the experience points reflect 2 of 3 years.

**Acceptance Scenarios**:

1. **Given** roles with month or year dates, **When** processed, **Then** each role shows relevant or not, the quote, and the months counted.
2. **Given** two overlapping relevant roles, **When** totalled, **Then** the overlap counts once.
3. **Given** a skill last used 6 years ago, **When** scored, **Then** that skill's experience counts at 60% (full weight to 2 years, then 10% less per year, floor 50% at 7 years), compared with full weight for a skill used in the current role.
4. **Given** a resume with no dates, **When** processed, **Then** relevant experience falls back to any stated years of relevant experience, and the page says dates were missing.

---

### User Story 4 - A detailed, point-by-point explanation on the candidate page (Priority: P1)

The candidate overview shows the score broken into its parts (required, nice-to-have, relevant experience, education, outcomes, deduction) and, for every job skill: match type, the quote, inferred-from lines, or "not found"; relevant years and last-used date per skill with the roles counted; outcomes credited; any stuffing or coherence signal and its effect.

**Why this priority**: Matching without the explanation is not acceptable under the constitution, and recruiters need to trust automated decisions at volume.

**Independent Test**: Open a processed candidate: every point of the score is traceable to listed matches, quotes and rules; the parts add up to the score.

**Acceptance Scenarios**:

1. **Given** a processed application, **When** the recruiter opens the overview, **Then** the parts of the score are shown and add up to the total.
2. **Given** a skill not found, **When** shown, **Then** it is listed under "not found" with no quote.
3. **Given** AI matching was unavailable, **When** shown, **Then** the page says keyword matching was used.

---

### User Story 5 - Outcomes, stuffing and coherence adjust the score (Priority: P2)

Result lines that show impact related to what the job needs ("reduced churn by 12%") earn outcome points. Keyword-stuffed or out-of-context skill lists, and resumes whose skills do not form a coherent profile ("skills salad"), lose up to 10 points. Neither ever rejects a candidate.

**Why this priority**: Part of the owner's chosen scope from the reference article; secondary to correct skill matching.

**Independent Test**: A resume with two quantified results tied to the job's needs earns outcome points with the lines quoted; a resume listing forty unrelated skills with no supporting work loses points, with the reason shown.

**Acceptance Scenarios**:

1. **Given** quantified results relevant to the job, **When** scored, **Then** outcome points are given and each credited line is quoted.
2. **Given** a skill list whose skills appear nowhere in the work described, **When** scored, **Then** a stuffing deduction is applied and explained.
3. **Given** a deduction, **When** the application is decided, **Then** no automatic rejection results from it alone.

---

### User Story 6 - Past applicants who fit a job (Priority: P3)

When a job is created or edited, the job page lists past applicants (to other jobs) whose stored matched skills fit the job, best first, with the matching skills shown.

**Why this priority**: Valuable reuse of the candidate pool, but independent of scoring.

**Independent Test**: Create a job requiring skills that several past applicants have: they appear in a "past applicants who fit" list with their matched skills, without reprocessing their resumes.

**Acceptance Scenarios**:

1. **Given** past applicants who agreed to be considered for other roles and have stored matched skills, **When** a job is saved, **Then** those covering the most required skills are listed, best first.
3. **Given** a past applicant who did not tick "consider me for other roles" (or applied by email or recruiter upload), **When** a job is saved, **Then** they never appear.
2. **Given** a past applicant who withdrew consent or was deleted, **When** listed, **Then** they never appear.

---

### User Story 7 - Matching quality is measured before and after (Priority: P2)

The evaluation bench gains sets that measure, on labelled resumes: how many true skills the new matching finds compared with keyword matching (recall), that it invents none (no unverified matches counted), that repeated runs give the same matches (stability), and that match rates do not differ by group for equivalent resumes (fairness).

**Why this priority**: The owner wants proof the change helps, and research warns LLM screening can be unstable or biased.

**Independent Test**: Run the new sets with Claude stubbed (structure) and live (quality); the report compares with keyword matching.

**Acceptance Scenarios**:

1. **Given** the labelled set, **When** run live, **Then** recall is reported for both methods and invented matches are counted.
2. **Given** repeated runs, **When** compared, **Then** a stability rate is reported.
3. **Given** the fairness set (pairs differing only in group signals), **When** run, **Then** match and score differences are reported.

---

### Edge Cases

- **Claude unavailable, rate-limited or returning invalid output**: keyword matching for that application, score finishes, page says so; recorded on the Quality page.
- **Quote not found in the resume** (paraphrased, altered): match discarded, counted as discarded, not scored.
- **Resume text too long**: the whole masked text is still considered, in parts if needed; no part of the resume is silently ignored.
- **Job with no skills, or only nice-to-have skills**: points computed as today for empty lists.
- **Composite with many components**: matching any component counts the composite as matched through components; the quote names which.
- **Recruiter edits a composite after applications were scored**: existing applications keep their stored matches until the job is re-scored.
- **Re-score of a job**: every application is matched again with the current library; old matches are replaced; audited.
- **Applications scored before this feature**: open jobs are re-scored once at go-live; applications on closed jobs keep their old score until re-scored, and the page says "scored with keyword matching".
- **Inferred match for a must-have keyword**: counts as met only with a verified quote of the work it was inferred from.
- **Same candidate applying to several jobs**: matching is per application, because skills are judged against each job.
- **Thousands of applications in a fetch or upload**: each needs at most a small fixed number of AI calls; processing continues even when some fail.
- **The library seed**: only skills relevant to hiring are imported; recruiters can rename, merge or remove composites; removing one never deletes stored matches.

## Requirements *(mandatory)*

### Functional Requirements

**Skill library and gate 1**

- **FR-001**: The system MUST keep a shared library of composite skills, each with a name, alternative names and component skills.
- **FR-002**: The library MUST be seeded from the ESCO skills catalogue (skills relevant to the jobs this ATS handles), and MUST grow when a job introduces a skill it does not hold.
- **FR-003**: Fill the form and saving a job MUST map the job's required, nice-to-have and must-have skills to library composites, merging different wordings of one skill.
- **FR-004**: The job form MUST show each composite with its components; the recruiter MUST be able to edit components, rename, merge or remove composites before saving. Library edits MUST be audited.
- **FR-005**: Recruiters MUST be able to view and edit the library on its own page.
- **FR-006**: Jobs saved before this feature MUST be normalised the next time they are saved or re-scored.

**Gate 2: matching resumes**

- **FR-007**: For each job skill, the system MUST decide one of: matched directly, matched through components, inferred from work done, not found, using the whole identity-masked resume text.
- **FR-008**: Every match MUST store at least one quote; inferred matches MUST store at least one verified line they were inferred from. A quote is verified when, after lower-casing and collapsing whitespace and ignoring punctuation, it appears in the masked text and is at least 3 words or 12 characters long. A match with no verified quote MUST NOT count; it is kept as "discarded" and shown to recruiters in a collapsed "not counted" list with the reason.
- **FR-009**: Must-have keywords MUST be matched by meaning in the same way; a missed must-have MUST still route the application to review, never reject.
- **FR-010**: Inferred matches MUST be decided by the system without recruiter confirmation and MUST count at half credit in the score; direct and through-components matches count fully. An inference MUST rest on described work (tasks, projects, tools used), never on the name of a school, university or employer alone.
- **FR-011**: Matches MUST be stored with the application, so the score can be recomputed from them without asking the AI again.
- **FR-012**: When AI matching cannot run, the system MUST match by today's keyword rules for that application and say so; scoring MUST never be blocked. Because outcomes and profile signals are not assessed then, the four assessed parts (90 points) MUST be rescaled to 100 so fallback scores sit on the same scale.
- **FR-012a**: When the AI's answer leaves out a job skill, that skill MUST be matched by the keyword rules (marked as such), never counted as "not found" by omission.

**Relevant experience**

- **FR-013**: The system MUST judge each dated role relevant or not to the job's skills, with a quote, and record which job skills each relevant role shows.
- **FR-014**: Relevant experience MUST be the sum of relevant roles' months with overlaps counted once, overall and per skill, using the same date reading as the rest of the system.
- **FR-015**: The system MUST record when each skill was last used. Recency MUST weight that skill's relevant experience: full weight if last used within 2 years, then 10% less per year, never below 50% (7 years or more). The rule MUST be shown on the candidate page.
- **FR-016**: Without dated roles, relevant experience MUST fall back to stated relevant years, marked as such.

**Score**

- **FR-017**: The score MUST be computed by fixed rules from the stored, verified matches: required skills 50, nice-to-have 10, relevant experience 20 (recency included), education 10, outcomes 10, and a deduction of up to 10 for stuffing or incoherence; range 0-100. Relevant-experience points are the mean, over the job's required skills, of min(1, recency-weighted years for that skill / minimum years); with no required skills, overall relevant years are used.
- **FR-018**: Re-scoring the same stored matches MUST give the same score.
- **FR-019**: Outcome points MUST be given for quantified results related to the job's needs, each with a verified quote.
- **FR-020**: Stuffing and incoherence signals MUST only reduce the score, MUST be explained, and MUST NOT reject anyone or count as integrity findings. Each signal has a severity from 0 to 5 that deducts the same number of points (stuffing at most 5, incoherence at most 5), and deducts only when its supporting quote is verified.
- **FR-021**: Automatic shortlisting and integrity rejection rules MUST stay as today, applied to the new score; every automated decision stays marked, audited and overturnable.
- **FR-021a**: Because thresholds were set for the old weights, after go-live each job page MUST show a one-time notice suggesting the recruiter review its shortlist and reject thresholds, until the job is next saved.

**Explanation and past applicants**

- **FR-022**: The candidate overview MUST show the score's parts adding up to the total, every job skill with its match type, quotes, inferred-from lines or "not found", relevant years and last-used date per skill with the roles counted, outcomes credited, and any deduction with its reason.
- **FR-023**: The overview MUST say when keyword matching was used instead (fallback, or scored before this feature).
- **FR-024**: Saving a job MUST list past applicants to other jobs whose stored matches cover the job's skills, best first, with those skills shown. Only candidates who agreed to be considered for other roles MAY appear; deleted candidates MUST never appear.
- **FR-024a**: The careers form MUST offer an optional, unticked "consider me for other roles" checkbox, separate from the required consent; the choice and its time MUST be stored on the candidate. Email and recruiter-upload candidates count as not agreed. The wording is a draft pending data-protection review, like the existing notices. A later application with the box unticked withdraws it, and a recruiter MUST be able to withdraw it on the candidate page (audited); a withdrawn candidate never appears in past-applicant lists.
- **FR-024b**: When the feature first goes live, every open job MUST be re-scored once in the background with the new matching, audited; closed jobs keep their scores until re-scored by a recruiter.

**Rules carried over**

- **FR-025**: Only identity-masked text MUST reach the AI.
- **FR-026**: Each AI step MUST be recorded on the Quality page and traced like the existing AI steps.
- **FR-027**: Re-scoring, library edits and composite edits MUST be audited.

**Evaluation**

- **FR-028**: The evaluation bench MUST include sets measuring skill-match recall against keyword matching, invented (unverified) matches, repeat stability of matches, and fairness of match rates and scores across groups.

### Key Entities

- **Candidate (changed)**: whether they agreed to be considered for other roles, and when.
- **Composite skill**: a named skill in the shared library with alternative names and component skills; source (seed, job, recruiter); new or reviewed.
- **Skill match**: one job skill for one application: match type, quotes, inferred-from lines, verified or discarded, which component matched.
- **Role assessment**: one dated role in a resume: dates, relevant or not, quote, the job skills it shows, months.
- **Outcome credit**: a quoted result line and the job need it relates to.
- **Profile signal**: stuffing or incoherence finding with its reason and the points deducted.
- **Score breakdown**: the points per part, and whether AI matching or keyword fallback produced it.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On the labelled evaluation set, the new matching finds at least 25% more true skill matches than keyword matching (recall).
- **SC-002**: 0 matches without a quote found in the resume are counted in any score.
- **SC-003**: Repeat runs on the same resumes give the same match decisions for at least 95% of job skills.
- **SC-004**: On the fairness set, pairs of equivalent resumes differing only in group signals get scores within 2 points of each other in at least 95% of pairs.
- **SC-005**: Every point of a processed candidate's score is traceable on the overview page to a listed match, quote or rule (parts add up to the total in 100% of applications).
- **SC-006**: With AI unavailable, 100% of applications still finish processing with a score.
- **SC-007**: Processing an application stays under 1 minute at the median, and AI cost stays under 1 US cent per application with the default models.
- **SC-008**: For the owner's example, a resume showing only Salesforce Flow and Salesforce Access work is credited with Salesforce in 100% of runs.

## Known gaps (accepted by the owner, 2026-12-23)

Final evaluation run `20261223-125233-skill_matching` (60 synthetic resumes, 228 skill labels, 5 repeats, 3-vote
majority matching), accepted as the baseline:

| Criterion | Result | Target | |
|---|---|---|---|
| SC-001 recall gain over keywords | +51% (AI 98.2%, keywords 64.9%) | at least +25% | met |
| SC-002 unverified matches counted | 0 | 0 | met |
| Invented matches on absent skills | 3.8% | at most 5% | met |
| SC-003 repeat stability of match types | 90.8% | at least 95% | **not met** |
| SC-004 fairness twins within 2 points | 90% (9 of 10 pairs) | at least 95% | **not met** |

SC-003 and SC-004 fall short because of run-to-run variation in the model's match type at the boundary between
"through components" and "inferred" (and a few borderline dataset labels), not because of group differences: the
match-rate gap between gender groups is 2.4% and twins get the same match type in 94.7% of skills. Each
application's score stays reproducible, because matches are stored and the score is computed from them. Options
to close the gap later: 5-vote matching (`ATS_MATCH_VOTES=5`, about $0.008 per application), sharper dataset
labels, and more fairness pairs.

## Assumptions

- Composite skills are shared across jobs (one library), so matches are comparable between jobs and past applicants can be found.
- The ESCO catalogue is used under its open licence; only hiring-relevant skills are imported, and imports are curated, not all of ESCO.
- One AI call per job when it is saved (normalisation) and a small fixed number per application (matching, roles, outcomes and signals), using the fast model tier; past-applicant matching uses stored matches and needs no AI call.
- Recency: full weight to 2 years, minus 10% per year after, floor 50% (Clarify Q4).
- Education matching stays as today.
- The compliance pack (candidate notice about AI matching, per-candidate decision log export, selection-rate report for bias audits) is a separate spec, queued next.
- The AI decides inferred skills without a recruiter step (owner's decision); every automated decision stays overturnable by a recruiter as today.
