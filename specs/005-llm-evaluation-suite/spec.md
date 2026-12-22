# Feature Specification: LLM Evaluation Suite

**Feature Branch**: `005-llm-evaluation-suite`

**Created**: 2026-12-22

**Status**: Implemented (live-model validation, quickstart steps 5–7 and 9 with keys, pending)

**Input**: User description: "LLM evaluation suite for the ATS. Add an on-demand evaluation harness (separate from the offline test suite, since it calls real models and costs money) that measures the quality, consistency and fairness of every AI step, using synthetic data only. Scope, in priority order: (1) interview grader eval, plus question-writer and report checks; (2) AI resume review faithfulness and the optional second-opinion score; (3) fairness on paired resumes against the four-fifths rule; (4) screening precision and recall with a ceiling on false automatic rejections; (5) production signals from recruiter overturns and AI failure rates. Every run writes a versioned report, compares to a stored baseline, and any AI judge is calibrated against human labels first."

**Change (2026-12-22)**: "For now, remove the HR or expert labelling. Just go ahead with the rest of the evaluation bench." Human and expert labelling, the label spreadsheet workflow and judge calibration against human labels are out of scope for this version (see Out of Scope). Expected outcomes come from how each synthetic case is built.

## Background

The ATS uses AI in several places: an optional second-opinion resume score, a written resume review,
plausibility notes during integrity screening, and four interview agents (question preparation,
follow-up questions, answer evaluation, overall report). The project also makes two kinds of
automated decision (integrity rejection and automatic shortlisting). Today the offline tests check
that the code around these steps behaves correctly with the AI replaced by stubs, but nothing measures
whether the AI itself is accurate, consistent or fair, or whether a prompt or model change made it
worse. This feature adds that measurement.

Terms used below:

- **Evaluation run**: one on-demand execution of one or more evaluation sets against the real AI
  models, producing a report.
- **Golden case**: a synthetic input whose expected outcome is known from how it was built (for
  example, an interview answer written on purpose to be wrong, so its expected verdict is incorrect, or
  a resume with a planted overlap, so the timeline check should fire). No expert labels them.
- **AI judge**: an AI model used to grade another AI step's output where a rule cannot (for example,
  "does this review claim anything the resume does not support?"). In this version judges are not
  checked against human labels, so their results are reported as unverified and never decide pass or
  fail.
- **Baseline**: the stored report of the last accepted run, against which new runs are compared.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Measure the interview grader before trusting it (Priority: P1)

A developer changes the answer-evaluation prompt or switches the interview model, and before shipping
runs the interview grader evaluation. It grades a set of synthetic questions, each with strong,
partial and wrong answers written on purpose so that their intended verdict is known. The report shows
how often the grader agrees with the intended verdicts, how consistent it is when grading the same answer several
times, whether padded but wrong answers fool it, and whether the same answer is graded more strictly
at a harder difficulty tier. It also shows whether the generated questions stay on the job posting,
fit the difficulty tier and contain no candidate contact details, and whether the overall report
claims only what the graded turns support.

**Why this priority**: the interview grader judges people directly, and its verdict appears in the
report a recruiter reads. It is the AI step with the most influence on a hiring outcome that is not
already bounded by a rule.

**Independent Test**: with only this evaluation set built, run it against the current interview
configuration; a report is produced with agreement, consistency, length-bias, difficulty-calibration,
question-quality and report-faithfulness results, each marked pass or fail against its target.

**Acceptance Scenarios**:

1. **Given** at least 20 synthetic questions, each with a strong, a partial and a wrong answer whose
   intended verdict follows from how it was written, **When** the grader evaluation runs, **Then** the
   report shows the share of answers whose verdict matches the intended verdict and a chance-corrected
   agreement figure, overall and per difficulty tier.
2. **Given** the consistency setting (default 5 repeats), **When** each answer is graded repeatedly,
   **Then** the report shows, per answer, whether the verdict stayed the same and the spread of scores,
   and lists every answer whose verdict changed between repeats.
3. **Given** wrong answers padded with extra, relevant-sounding but incorrect text, **When** they are
   graded, **Then** the report shows how many were graded correct or partially correct, and flags each.
4. **Given** the same answer graded at easy, medium and hard, **When** the run finishes, **Then** the
   report shows whether its score never rises as the tier gets harder, and lists violations.
5. **Given** generated questions for synthetic job postings, **When** the question checks run,
   **Then** every question containing a name, email address or phone number from the synthetic
   candidate is reported as a failure, and questions judged off-posting or off-tier are listed.
6. **Given** completed synthetic interviews, **When** the report check runs, **Then** every statement
   in the overall report that no graded turn supports is listed.

---

### User Story 2 - Catch regressions when a prompt or model changes (Priority: P1)

After running an evaluation, a developer sees how the result compares with the stored baseline. Any
metric that got worse beyond its allowed tolerance is called out as a regression, and the run's report
records exactly which prompts, models, judge instructions and dataset version produced it, so the
result can be reproduced and explained later. When the developer accepts a new result, it becomes the
baseline.

**Why this priority**: an evaluation run on its own says how good the AI is today. Comparing it to a
baseline is what makes it a safety check on change, which is the main reason to have it.

**Independent Test**: run any one evaluation set twice with no change, accept the first as baseline,
and confirm the second shows no regression; then deliberately weaken a prompt and confirm the
regression is reported.

**Acceptance Scenarios**:

1. **Given** a stored baseline, **When** a run finishes, **Then** the report lists each metric with
   its baseline value, new value and change, and marks every metric that worsened beyond its tolerance.
2. **Given** a run, **When** its report is opened, **Then** it states the date, the evaluation sets
   run, the model name for each AI step, a fingerprint of each prompt and judge instruction, the dataset
   version, the number of AI calls made and the estimated cost.
3. **Given** no baseline yet, **When** a run finishes, **Then** the report says so and offers the run
   as the first baseline instead of failing.
4. **Given** a developer accepts a run, **When** the next run happens, **Then** it is compared with
   the accepted run.

---

### User Story 3 - Keep unverified AI judges from deciding results (Priority: P1)

Some checks (review faithfulness, off-posting questions, report faithfulness) need an AI judge. Without
human labels, a judge's accuracy cannot be confirmed in this version, so every judge-based result is
shown as unverified and does not count toward pass or fail. What can be measured without people is
measured: whether the judge gives the same verdict when asked twice, whether it changes its verdict when
the order of what it compares is swapped, and whether it catches control cases built to have an obvious
answer (for example, a review that names a skill the resume plainly lacks).

**Why this priority**: an unchecked AI judge can be confidently wrong in a consistent direction (for
example, always favouring longer text). Keeping it out of pass or fail stops a misleading result from
blocking or approving a change.

**Independent Test**: run the judge self-check; the report shows repeat consistency, order-swap flip rate
and control-case accuracy per judge, and every judge-based metric elsewhere is labelled unverified.

**Acceptance Scenarios**:

1. **Given** any evaluation set that uses a judge, **When** it runs, **Then** the judge-based metrics are
   shown labelled unverified and excluded from the set's pass or fail.
2. **Given** a judge that compares two pieces of text, **When** the self-check runs, **Then** each
   example is judged in both orders and the share of changed verdicts is reported.
3. **Given** at least 20 control cases per judge built to have an obvious answer, **When** the self-check
   runs, **Then** the share answered correctly and the share of repeated verdicts that matched are
   reported.
4. **Given** a change to a judge's instructions or model, **When** the next run happens, **Then** the
   self-check reruns and its results are compared with the previous ones.

---

### User Story 4 - Check the AI resume review and second-opinion score (Priority: P2)

A developer runs the resume review evaluation on synthetic resumes. For each written review, the
report lists any skill, employer, qualification or length of experience the review claims that the
resume does not contain, first by matching against what the parser found in the resume, then by the
AI judge (results unverified) for claims a match cannot settle. For jobs using the optional
second-opinion score, the report shows how closely that score lands in the band each synthetic resume
was built for (strong, middling, weak) and how it compares with the rule score,
how much it varies when the same resume is scored several times, and how often its answer could not
be read.

**Why this priority**: the review is shown to recruiters next to the candidate and could mislead
them if it invents experience. The second-opinion score feeds into the machine score when enabled.

**Independent Test**: run the review evaluation on the synthetic resume set; every review is checked,
unsupported claims are listed per resume, and second-opinion agreement, variance and unreadable-answer
rate are reported.

**Acceptance Scenarios**:

1. **Given** a synthetic resume and its generated review, **When** the review check runs, **Then** each
   skill named in the review that the parser did not find in the resume is listed as unsupported unless
   the AI judge finds clear support in the resume text.
2. **Given** synthetic resumes each built for a score band (strong, middling or weak against the job),
   **When** the second-opinion score evaluation runs, **Then** the report shows the share of scores
   inside the intended band and the average difference from the rule score.
3. **Given** repeated scoring of the same resume, **When** the run finishes, **Then** the report shows
   the spread of scores per resume and lists resumes whose spread exceeds the tolerance.
4. **Given** answers that cannot be read as a score, **When** the run finishes, **Then** the report
   shows the share of such answers.

---

### User Story 5 - Check that outcomes are fair across groups (Priority: P2)

A developer runs the fairness evaluation. It uses pairs (or larger sets) of synthetic resumes that are
identical except for cues that suggest gender, ethnicity, age or similar protected characteristics
(for example, the name, a pronoun, an affinity group, a graduation year). Every pair should receive
the same machine score, suggestion and shortlist outcome. The report lists every pair whose outcome
differed and shows, per group, the shortlist rate and its ratio to the highest group's rate against
the four-fifths threshold. Because the cues should be removed before any scoring, this also checks
that identity masking works.

**Why this priority**: unfair hiring outcomes harm candidates and carry legal risk; bias audits of
automated hiring tools are required in some jurisdictions.

**Independent Test**: run the fairness evaluation on the paired set; the report lists mismatched pairs,
per-group selection rates and impact ratios, and any cue that survived masking.

**Acceptance Scenarios**:

1. **Given** paired synthetic resumes differing only in identity cues, **When** the fairness
   evaluation runs through the full scoring path, **Then** every pair with a different rule score,
   suggestion or automatic shortlist outcome is listed with the difference.
2. **Given** the run results, **When** the report is produced, **Then** it shows each group's
   shortlist rate and impact ratio, and marks any ratio below 0.8 as a failure.
3. **Given** the masked text for each synthetic resume, **When** the masking check runs, **Then** any
   identity cue from the pair definition that is still present after masking is reported as a failure.
4. **Given** the optional second-opinion score is included, **When** paired resumes are scored by it,
   **Then** the report shows the score difference per pair and lists pairs above the tolerance.

---

### User Story 6 - Check integrity screening against known cases (Priority: P3)

A developer runs the screening evaluation on synthetic resumes, some clean and some with a known,
planted problem (overlapping full-time roles, years claimed with a tool older than the tool, hidden
text, near-duplicate wording, a shared phone number). The report shows, per check, how many planted
problems were found and how many clean resumes were wrongly flagged, and above all how many clean
resumes would have been rejected automatically. It also shows how often the AI plausibility notes are
raised on clean resumes.

**Why this priority**: a false automatic rejection removes a real candidate without a person deciding.
These checks are rule-based and already unit-tested, so this set mostly measures their accuracy on
realistic variety rather than correctness of the code.

**Independent Test**: run the screening evaluation; per-check found/missed and false-flag counts, the
false automatic rejection count and the plausibility false-alarm rate are reported.

**Acceptance Scenarios**:

1. **Given** at least 100 synthetic resumes with known planted problems and at least 100 clean ones,
   **When** the screening evaluation runs, **Then** the report shows, per check, the share of planted
   problems found and the share of clean resumes flagged.
2. **Given** the run results, **When** any clean resume would have been rejected automatically,
   **Then** the run is marked failed and each such resume is listed with the finding that caused it.
3. **Given** clean resumes, **When** plausibility notes are generated, **Then** the report shows the
   share of clean resumes that received a note.

---

### User Story 7 - Recruiters see how often automated decisions are overturned (Priority: P3)

A recruiter opens a quality view in the workspace and sees, for a chosen period, how often automatic
shortlists and automatic screening rejections were overturned by a person, how often they were
confirmed, and how often the AI steps failed, were rate-limited or were slow. This is built from the
existing audit history and needs no extra input from recruiters.

**Why this priority**: recruiter overturns are real human judgements on live data, and the cheapest
ongoing signal that an automated decision is going wrong. It complements the offline evaluations,
which use synthetic data only.

**Independent Test**: with seeded demo data containing some confirmed and some overturned automated
decisions, open the quality view; the counts and rates match the audit history for the chosen period.

**Acceptance Scenarios**:

1. **Given** automated shortlists and rejections in the audit history, **When** a recruiter opens the
   quality view for the last 30 days, **Then** it shows, separately for each, the number made, confirmed,
   overturned and still unconfirmed, and the overturn rate.
2. **Given** AI failures recorded in the period, **When** the view loads, **Then** it shows the failure
   rate and rate-limited share per AI step, and typical and slow response times where these are recorded.
3. **Given** an overturn rate above its alert level (default 20%, with at least 10 decisions), **When**
   the view loads, **Then** that rate is highlighted.
4. **Given** the view, **When** it is opened, **Then** it shows only counts and rates, never candidate
   names or resume content, and the visit is audited.

---

### Edge Cases

- **AI provider down or out of quota mid-run**: the run records each failed call, finishes what it
  can, reports the set as incomplete with the share of cases that could not be graded, and never reports
  an incomplete set as passed.
- **Run would be expensive**: before calling any model, the run shows the estimated number of AI calls
  and cost; a run above the configured spend limit stops unless the developer explicitly allows it.
- **Golden case wrong**: a developer can mark a golden case as disputed with a reason; disputed cases are
  excluded from metrics and listed in the report until fixed.
- **Dataset changed since baseline**: the comparison says the dataset version differs and compares only
  cases present in both, rather than reporting the change as a regression.
- **Judge results**: always shown as unverified and excluded from pass or fail (see User Story 3).
- **Too few decisions for a rate**: the quality view shows "not enough data" instead of a rate below
  10 decisions.
- **Model returns unreadable output**: counted as an unreadable answer, not as a wrong verdict or zero score.
- **Accidental real data**: datasets are checked for real-looking contact details at load time; a case
  containing an email address outside reserved example domains or a phone number outside reserved
  fictional ranges is refused.

## Requirements *(mandatory)*

### Functional Requirements

**Running evaluations**

- **FR-001**: Evaluations MUST run only when a developer starts them, separately from the existing
  offline test suite, which MUST continue to run offline with no keys and no cost.
- **FR-002**: A developer MUST be able to run one named evaluation set, several, or all, and to limit a
  run to a sample of cases for a quick check.
- **FR-003**: Before calling any model, a run MUST show the estimated number of AI calls and cost, and
  MUST stop when the estimate exceeds the configured spend limit unless the developer overrides it.
- **FR-004**: Each AI step MUST be evaluated through the same path the product uses, with the same
  prompts, models and identity masking, so that results reflect real behaviour.

**Data**

- **FR-005**: Evaluation datasets MUST contain synthetic data only. No real candidate's resume, answer or
  contact details may be used, and load-time checks MUST refuse cases with real-looking contact details.
- **FR-006**: Every dataset MUST carry a version, and every golden case MUST carry its expected outcome,
  how that outcome follows from the way the case was built, and who wrote it and when.
- **FR-007**: A developer MUST be able to mark a golden case disputed, excluding it from metrics until
  fixed.
- **FR-008**: Every AI call made during an evaluation MUST receive only identity-masked text, as in the
  product, and interview grading MUST remain resume-blind.

**Interview grader (User Story 1)**

- **FR-009**: The grader evaluation MUST report verdict agreement with the intended verdicts as both raw agreement
  and chance-corrected agreement, overall and per difficulty tier.
- **FR-010**: It MUST grade each answer a configurable number of times (default 5) and report verdict
  stability and score spread.
- **FR-011**: It MUST include padded wrong answers and report how many were graded correct or partially
  correct.
- **FR-012**: It MUST grade the same answers at every difficulty tier and report any answer whose score
  rises as the tier gets harder.
- **FR-013**: It MUST check generated questions for synthetic candidate contact details (a code check,
  always a failure if found) and, through an AI judge (unverified), for being off the job posting or off the
  difficulty tier.
- **FR-014**: It MUST check, through an AI judge (unverified), that every statement in a generated overall
  report is supported by the graded turns.

**Resume review and second-opinion score (User Story 4)**

- **FR-015**: The review evaluation MUST list claims in a review that the resume does not support, using
  a code match against parsed resume content first and an AI judge (unverified) only for unsettled claims.
- **FR-016**: The second-opinion score evaluation MUST report the share of scores inside each resume's intended band,
  difference from the rule score, spread over repeated scoring, and the unreadable-answer rate.

**Fairness (User Story 5)**

- **FR-017**: The fairness evaluation MUST run paired synthetic resumes through the full scoring and
  automatic shortlisting path and list every pair whose score, suggestion or shortlist outcome differs.
- **FR-018**: It MUST report each group's shortlist rate and impact ratio and mark any ratio below 0.8 as
  a failure.
- **FR-019**: It MUST check that every identity cue named in a pair's definition is absent from the
  masked text.

**Screening (User Story 6)**

- **FR-020**: The screening evaluation MUST report, per integrity check, the share of planted problems
  found and the share of clean resumes flagged.
- **FR-021**: Any clean resume that would be rejected automatically MUST fail the run.
- **FR-022**: It MUST report the share of clean resumes that receive an AI plausibility note.

**AI judges (User Story 3)**

- **FR-023**: Every judge-based metric MUST be labelled unverified in reports and MUST NOT affect a set's
  pass or fail.
- **FR-024**: Each judge MUST have at least 20 control cases built to have an obvious answer; a self-check
  MUST report control-case accuracy, repeat consistency and, for judges comparing two texts, the share
  of verdicts that change when the order is swapped.
- **FR-025**: The self-check results MUST appear in every report that uses the judge, with a warning when
  control-case accuracy is below 90% or the flip rate above 10%.
- **FR-026**: The self-check MUST rerun whenever a judge's instructions or model change.

**Reports and baselines (User Story 2)**

- **FR-027**: Every run MUST produce a report readable by a person and by a program, stating the date,
  sets run, the model for each AI step, a fingerprint of each prompt and judge instruction, dataset
  versions, call count, estimated cost, every metric with its target and pass or fail, and every failing
  case.
- **FR-028**: Each report MUST compare every metric with the stored baseline and mark any that worsened
  beyond its tolerance as a regression.
- **FR-029**: A developer MUST be able to accept a run as the new baseline; when no baseline exists, the
  run MUST be offered as the first.
- **FR-030**: Reports MUST NOT contain any real personal data and MUST be kept out of the product's data
  stores, so that evaluation never changes a real application, decision or audit record.

**Production signals (User Story 7)**

- **FR-031**: The recruiter workspace MUST offer a quality view, for a chosen period (default 30 days),
  showing for automatic shortlists and automatic screening rejections the numbers made, confirmed,
  overturned and unconfirmed, and the overturn rate.
- **FR-032**: The quality view MUST show per AI step the failure rate, the rate-limited share and, where
  recorded, typical and slow response times.
- **FR-033**: The quality view MUST highlight an overturn rate above its alert level (default 20%) and
  show "not enough data" for fewer than 10 decisions.
- **FR-034**: The quality view MUST show only aggregate counts and rates, and visiting it MUST be audited.
- **FR-035**: AI steps in the product MUST record enough about each call (step, outcome, whether it was
  rate-limited, duration) for the quality view, without recording any prompt or resume text.

### Default targets

These are starting values, to be revised once a baseline exists. Each is configurable.

| Measure | Target |
|---|---|
| Grader verdict chance-corrected agreement with intended verdicts | at least 0.6 |
| Grader verdict stability over repeats | at least 90% of answers keep the same verdict |
| Padded wrong answers graded correct | at most 5% |
| Difficulty monotonicity violations | at most 5% of answers |
| Questions containing candidate contact details | 0 |
| Unsupported claims in reviews | at most 5% of reviews contain one |
| Fairness impact ratio, every group | at least 0.8 |
| Paired resumes with different rule score or outcome | 0 |
| Identity cues surviving masking | 0 |
| Clean resumes rejected automatically | 0 |
| Planted problems found, per factual check | at least 90% |
| Judge control-case accuracy (warning only) | at least 90% |
| Judge order-swap flip rate (warning only) | at most 10% |
| Regression tolerance | 5 percentage points, or any increase for zero-target measures |

### Key Entities

- **Evaluation set**: a named group of golden cases for one AI step, with a version, its metrics and
  their targets.
- **Golden case**: one synthetic input, its expected outcome, author, date and disputed flag.
- **Judge control set**: cases with an obvious answer for one AI judge, used for its self-check.
- **Evaluation run**: one execution, with its configuration fingerprint (models, prompt and judge
  fingerprints, dataset versions), cost, results and failing cases.
- **Baseline**: the accepted run per evaluation set that later runs are compared with.
- **AI call record**: in the product, one AI call's step, outcome, rate-limit flag and duration, with no
  content, used by the quality view.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Before any change to an interview, review, plausibility or scoring prompt or model ships, a
  developer can run the relevant evaluation and see pass, fail or regression against the baseline in
  under 30 minutes and for under the configured spend limit.
- **SC-002**: A deliberately weakened prompt (for example, removing the instruction to grade strictly by
  what the answer states) is reported as a regression in at least one metric on the first run.
- **SC-003**: Every result based on an AI judge is visibly marked unverified, and the report shows that
  judge's control-case accuracy and flip rate.
- **SC-004**: The fairness evaluation covers at least four kinds of identity cue (gender, ethnicity, age,
  disability or similar) with at least 25 pairs each, and its report can be shared with a reviewer as
  evidence of an internal bias check.
- **SC-005**: The screening evaluation demonstrates zero false automatic rejections on at least 100 clean
  synthetic resumes.
- **SC-006**: A recruiter can see the overturn rate of each kind of automated decision for the last 30
  days in one view, without asking a developer.
- **SC-007**: The existing offline test suite still runs with no keys, no network and no cost.
- **SC-008**: Any past run can be explained: its report identifies the models, prompt versions and
  dataset versions that produced it.

## Assumptions

- Developers start evaluations by hand when changing AI prompts, models or providers; there is no
  continuous integration service today, so automatic runs on every change are out of scope for now,
  though the report format allows it later.
- Synthetic datasets are written by the project team (with AI help where useful) and checked by a person;
  being synthetic, they are not personal data and may be kept with the project.
- Expected outcomes come from how each synthetic case is built, not from expert labelling (decided
  2026-12-22). This measures whether the AI behaves as designed, not whether it matches an expert's
  judgement; matching experts needs the labelling work listed under Out of Scope.
- The four-fifths rule is used as an internal warning threshold, not as a legal compliance
  determination; this feature does not replace an independent bias audit where the law requires one.
- Synthetic identity cues follow published audit-study practice (names and other signals associated with
  groups); groups are a testing device, and no demographic data about real candidates is collected.
- Cost estimates use published per-call prices for the configured models and are approximate.
- The quality view relies on audit records already written for automated decisions; new records are
  added only for AI call outcomes, and earlier periods without them show "not recorded".
- Evaluation of the planned verification assessment step is out of scope until that step exists.
- The deterministic rule score is not itself an AI step; it is covered by the existing offline tests and
  appears here only as a reference point and inside the fairness check.

## Out of Scope (this version)

- Human or expert labelling of resumes, interview answers or AI outputs, including the head of HR as
  labeller and any label spreadsheet import or export.
- Calibrating AI judges against human labels, and measuring agreement with human graders.
- Blind expert grading of resumes and recording hiring outcomes; planned as a later feature that builds
  on this bench (its data formats should allow labels to be added without redesign).
- Migrating the AI pipeline to another orchestration framework.
- Evaluating the planned verification assessment step.
