# Feature Specification: Phoenix UI Integration

**Feature Branch**: `007-phoenix-ui-integration`

**Created**: 2026-12-22

**Status**: Implemented

**Input**: User description: "So the evaluation will be populated into project evaluators, data set evaluators, all evaluators, the tabs in Phoenix UI, right? Like the data sets... Yeah, do it. I want to be able to see what's going on using the UI as much as possible. So if there's something else we can hook up to the Phoenix UI as well, do it."

## Background

Spec 006 sends traces to the local Phoenix viewer in the open, vendor-neutral format, and shows evaluation results
only as labelled traces (a decision recorded in spec 006's clarifications). The owner now wants as much as possible to
be visible in Phoenix's own screens, beyond the trace list: its Datasets, Experiments, Annotations and Sessions views.
Those screens are fed through Phoenix's own interface, not the open tracing standard, so this feature is deliberately
Phoenix-specific. It is kept in one optional module so the rest of the system stays viewer-neutral, as spec 006
requires.

Decision recorded (owner, 2026-12-22): use Phoenix-specific features where they make more visible in the UI; spec
006's "labelled traces only" stays true for the tracing layer, and this feature adds a separate, optional Phoenix
layer on top.

## Clarifications

### Session 2026-12-22

- Q: Should recruiter confirm/overturn actions show up in Phoenix? → A: Yes. Each confirm or overturn of an automatic shortlist or rejection becomes a human annotation on that application's latest trace (User Story 5, FR-013–FR-015).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See each evaluation set as a Phoenix dataset and each run as an experiment (Priority: P1)

A developer runs an evaluation set with Phoenix running. In Phoenix's Datasets screen they find one dataset per
evaluation set (for example "ats-eval-interview_grader"), holding the synthetic cases with their inputs and expected
outcomes. Inside it, every run of the bench appears as an experiment named by its run id, with one row per case
showing the outcome, the pass/fail result and the case's metric scores. Two runs can be compared side by side, and
each row links to that case's trace.

**Why this priority**: this is the screen the owner asked for: evaluation results in Phoenix's own datasets and
experiments views, comparable run against run.

**Independent Test**: with Phoenix running, run one small evaluation set; Phoenix's Datasets screen shows the set's
dataset, and the dataset has one experiment for the run with one row per case, each with a result and a link to its
trace.

**Acceptance Scenarios**:

1. **Given** Phoenix is running and an evaluation set has never been sent, **When** a run finishes, **Then** a dataset
   for that set exists in Phoenix with one example per case (input, expected outcome, basis, case id).
2. **Given** the dataset exists, **When** another run of the same dataset version finishes, **Then** it is added as a new
   experiment on the same dataset, so runs can be compared.
3. **Given** the dataset version changed (cases added, disputed or fixed), **When** a run finishes, **Then** a Phoenix
   dataset for the new version is created and the experiment is recorded there.
4. **Given** an experiment row, **When** the developer opens it, **Then** it shows the case's result (passed, failed,
   could not run), the reason, the metrics available for that case, and a link to the case's trace.
5. **Given** the run's report, **When** the developer reads it, **Then** it gives the link to the experiment in Phoenix.

---

### User Story 2 - Results as annotations on traces (Priority: P1)

Each evaluation case's trace carries its result as an annotation, so the trace list in Phoenix can be filtered and
coloured by pass or fail without opening experiments.

**Why this priority**: annotations make the trace screen itself show quality, which is the "see as much as possible"
ask.

**Independent Test**: after an evaluation run, the case traces in Phoenix show a "result" annotation with label passed,
failed or could not run.

**Acceptance Scenarios**:

1. **Given** an evaluation run with tracing on, **When** it finishes, **Then** every case's root span has an annotation
   named "eval result" with the result as its label and the reason as its explanation.
2. **Given** a set whose per-case metrics exist (for example agreement), **When** it finishes, **Then** those metrics
   are added as scored annotations too.

---

### User Story 3 - Interviews and re-scores grouped as sessions (Priority: P2)

In Phoenix's Sessions screen, each AI interview appears as one session containing all its steps (preparation, each
evaluation, summary) in order, and each application appears as a session containing every time it was processed or
re-scored.

**Why this priority**: an interview spans several requests; seeing it as one session shows its whole story.

**Independent Test**: run an interview step and process an application twice; the Sessions screen shows one session
for the interview and one for the application with two traces.

**Acceptance Scenarios**:

1. **Given** an interview, **When** its steps run, **Then** their traces share one session id derived from the interview.
2. **Given** an application processed twice, **When** the developer opens its session, **Then** both traces are there in
   order.

---

### User Story 4 - Separate projects for the app and the bench (Priority: P3)

Application traces and evaluation traces land in separate Phoenix projects ("ats" and "ats-evals"), so test runs never
clutter the live picture.

**Independent Test**: after one application and one evaluation run, Phoenix's Projects screen lists both projects with
their own traces.

**Acceptance Scenarios**:

1. **Given** the app and the bench both send traces, **When** the Projects screen is opened, **Then** "ats" holds
   application and interview traces and "ats-evals" holds evaluation traces.

---

### User Story 5 - Recruiter feedback on traces (Priority: P2)

When a recruiter confirms or overturns an automatic shortlist or rejection, Phoenix shows it as a human annotation on
that application's most recent processing trace, so a developer can filter for traces where people disagreed with the
system and see exactly what the AI and the checks did.

**Why this priority**: recruiter overturns are the best real signal that something went wrong; putting them on the
trace makes the cause visible.

**Independent Test**: process an application that is shortlisted automatically, overturn it on the candidate page; its
trace in Phoenix shows a "recruiter decision" annotation labelled "overturned", made by a human.

**Acceptance Scenarios**:

1. **Given** an application processed with tracing on, **When** a recruiter confirms or overturns its automatic decision,
   **Then** its latest trace gets a human annotation named "recruiter decision" with label confirmed or overturned, the
   decision kind (shortlist or rejection) and the new status.
2. **Given** Phoenix is down or not configured, **When** a recruiter decides, **Then** the decision works exactly as
   before and nothing is shown to the recruiter.
3. **Given** the annotation, **When** it is read, **Then** it holds no candidate name or contact details and no free-text
   note from the recruiter.

### Edge Cases

- **Phoenix not running or unreachable**: the run still completes and writes its report; the report says Phoenix
  could not be updated; nothing raises.
- **Phoenix client not installed**: the Phoenix layer turns itself off with one message; everything else works.
- **Tracing off but Phoenix configured**: datasets and experiments are still recorded; experiment rows have no trace
  link and no trace annotations are made.
- **Very large inputs** (resume text, PDF cases): the dataset example stores a short readable input (text truncated,
  or the file name for document cases), never real personal data (datasets are synthetic).
- **Same run sent twice**: re-sending updates rather than duplicating where Phoenix allows it.
- **Phoenix with login turned on**: an API key setting is supported; without it the layer reports the failure.

## Requirements *(mandatory)*

### Functional Requirements

**Datasets and experiments**

- **FR-001**: After each evaluation run, the system MUST ensure a Phoenix dataset exists per evaluation set, named after
  the set, with one example per active case holding a readable input, the expected outcome, the basis and the case id.
- **FR-002**: Each local dataset version MUST map to its own Phoenix dataset (for example
  "ats-eval-interview_grader-v1"), so experiments are only ever compared on identical cases; a new version creates a
  new Phoenix dataset automatically.
- **FR-003**: Each run MUST be recorded as a Phoenix experiment on that dataset, named by the run id and carrying the
  run's configuration (models, prompt fingerprints, dataset version, sample, repeats).
- **FR-004**: Each case MUST be recorded as an experiment run with its outcome, start and end time, error when it could
  not run, and its trace id when tracing was on.
- **FR-005**: Each case's result (passed, failed, could not run) and reason MUST be recorded as an evaluation on its
  experiment run, plus each per-case metric the set provides.
- **FR-006**: The run report MUST include the Phoenix experiment link per set, or say why Phoenix was not updated.

**Annotations**

- **FR-007**: With tracing on, each evaluation case's root span MUST get an "eval result" annotation (label, reason),
  and scored annotations for per-case metrics.

**Sessions**

- **FR-008**: Interview step traces MUST carry a shared session id per interview, and application traces a shared
  session id per application, using the attribute the viewer uses for sessions.

**Projects**

- **FR-009**: Evaluation runs MUST send traces to a separate project from the application by default.

**Safety and isolation**

- **FR-010**: All Phoenix-specific calls MUST live in one module; it MUST be off unless a Phoenix address is configured
  and its client library is installed, and any failure MUST be reported, never raised.
- **FR-011**: Phoenix datasets MUST contain only the synthetic evaluation data; nothing from the product database is
  ever sent.
- **FR-012**: The offline test suite MUST pass with no Phoenix running, with the Phoenix client stubbed.

**Recruiter feedback**

- **FR-013**: The system MUST remember the trace id of each application's most recent processing.
- **FR-014**: Confirming or overturning an automatic shortlist or rejection MUST add a human annotation to that trace
  (label confirmed or overturned, decision kind, new status), in the background and without affecting the decision.
- **FR-015**: The annotation MUST NOT include candidate names, contact details or the recruiter's free-text note.

### Key Entities

- **Phoenix dataset**: one per evaluation set; examples are cases.
- **Phoenix experiment**: one per run per set; runs are cases with outcome, result evaluation and trace link.
- **Annotation**: a label/score attached to a case's root span.
- **Session**: a group of traces sharing a session id (one interview, or one application).

## Success Criteria *(mandatory)*

- **SC-001**: After a run with Phoenix up, the developer can open the run's experiment from the report link and see
  every case's result in under one minute.
- **SC-002**: Two runs of the same set appear as two experiments on one dataset and can be compared in Phoenix.
- **SC-003**: Every case row in an experiment links to its trace when tracing was on.
- **SC-004**: With Phoenix stopped, a run completes with the same results and exit code as without the Phoenix layer.
- **SC-005**: Removing the Phoenix layer requires deleting one module and one call; tracing keeps working unchanged.

## Assumptions

- Phoenix runs locally (spec 006 setup), version 23.x or later, with authentication off for local development; an API
  key setting covers the authenticated case.
- The official Phoenix client library is added as a development dependency of the bench.
- The session attribute (`session.id`) is understood by Phoenix and ignored harmlessly by other viewers, so adding it
  to spans does not break spec 006's neutrality.
- Running Phoenix's own evaluators or prompt playground against the product is out of scope; this feature only records
  what the bench already measured.
