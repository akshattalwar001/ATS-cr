# Feature Specification: OpenTelemetry Tracing

**Feature Branch**: `006-opentelemetry-tracing`

**Created**: 2026-12-22

**Status**: Implemented

**Input**: User description: "OpenTelemetry tracing for the ATS. Instrument the resume pipeline (read, scoring, each screening check, automatic decisions, review) and every AI step (second-opinion score, AI review, plausibility notes, the four interview agents) with OpenTelemetry traces using the official OpenTelemetry GenAI semantic conventions. Keep all tracing code in one small module so span names, attributes and the conventions themselves can change in one place as workflows change. Export over the standard OTLP protocol to a local Arize Phoenix viewer during development; the viewer must be swappable by configuration only. Show evaluation bench (spec 005) results next to the traces in Phoenix so a developer can click from an eval result to the AI calls behind it. Tracing is off unless configured, never blocks or slows the pipeline when the viewer is down, keeps tests offline, and respects masked-data-only."

## Background

The ATS runs each resume through several steps (reading the file, scoring, five integrity checks, automatic
decisions, an AI-written review) and runs AI interviews through four AI agents. Today a developer can see the
outcome of each step on the candidate page and, since spec 005, a count of AI call outcomes on the Quality page,
but cannot see one application's whole journey as a timeline: which step ran when, how long each took, which AI
model answered, how many tokens it used, and where it failed. The evaluation bench (spec 005) reports which
cases failed, but not the individual AI calls behind a failure.

This feature adds tracing: every pipeline step and AI call is recorded as a timed step in a trace, using an open,
vendor-neutral standard, and sent to a local trace viewer a developer opens in the browser.

Decisions already made by the project owner (2026-12-22):
- Use the OpenTelemetry standard with its official generative-AI naming conventions, not a vendor-specific
  naming scheme.
- Use Arize Phoenix, run locally, as the viewer during development, treated as replaceable.
- Local only for now: no hosted tracing service.

Terms used below:
- **Trace**: the record of one piece of work end to end, such as one application being processed or one
  evaluation case being run.
- **Span**: one timed step inside a trace, such as "score resume" or one AI call. Spans nest.
- **Viewer**: the program that receives traces and shows them in a browser.

## Clarifications

### Session 2026-12-22

- Q: Should a developer be able to record AI prompts and responses in traces? → A: Yes, opt-in with a separate setting, off by default; masked text only, local viewer only (FR-007).
- Q: How should evaluation results appear in the viewer? → A: As labelled traces only (set, case id, run id, expected outcome, result), which work in any viewer; no viewer-specific experiment interface (FR-016).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See one application's journey as a timeline (Priority: P1)

A developer starts the local viewer and the app with tracing turned on, then submits or re-scores an application.
In the viewer they open the trace for that application and see every step in order, nested and timed: reading the
file, scoring, each integrity check, automatic decisions and the AI review, with each AI call showing the model,
provider, operation, token counts where the provider reports them, duration and any error.

**Why this priority**: this is the core value: when something is slow, wrong or failing, the developer can see
where and why in one place, instead of reading logs.

**Independent Test**: with tracing on and the viewer running, process one application; its trace appears in the
viewer within a few seconds with one span per pipeline step and per AI call, correctly nested.

**Acceptance Scenarios**:

1. **Given** tracing is configured and the viewer is running, **When** an application is processed, **Then** one
   trace appears containing a span for each pipeline stage (read, scoring, timeline, skill history, document,
   duplicates, AI notes, automatic decisions, review) nested under one top-level span for the application.
2. **Given** an AI step runs, **When** its span is opened, **Then** it shows the operation, provider, requested
   model, the response model and token counts where the provider returns them, and the outcome (ok, failed,
   rate-limited, unreadable, skipped), named by the official generative-AI conventions.
3. **Given** a step fails, **When** its span is opened, **Then** it is marked as an error with the error type and a
   short message.
4. **Given** the application id, **When** the developer searches the viewer, **Then** they can find that
   application's trace by its id.
5. **Given** an AI interview runs, **When** the developer opens its traces, **Then** each interview step
   (preparation, follow-up, evaluation, overall report) appears with its AI call, grouped by interview.

---

### User Story 2 - Tracing never gets in the way (Priority: P1)

Tracing is off unless a developer turns it on. When it is on but the viewer is not running, or the network is
unavailable, the app behaves exactly as before: no errors, no noticeable delay, no change to any score, decision or
page. Tests run offline with no viewer.

**Why this priority**: the constitution requires that a third-party or tooling failure never blocks hiring work
(Principle IV); a tracing tool that slows or breaks scoring would be worse than none.

**Independent Test**: turn tracing on with no viewer running and process a batch of applications; every
application gets the same scores and decisions as with tracing off, and processing time does not noticeably change.

**Acceptance Scenarios**:

1. **Given** tracing is not configured, **When** the app runs, **Then** nothing is sent anywhere and no tracing
   work is done beyond negligible overhead.
2. **Given** tracing is configured but the viewer is down, **When** applications are processed, **Then** every
   application completes normally and no error reaches a recruiter or candidate.
3. **Given** the offline test suite, **When** it runs, **Then** it passes with no viewer and no network.

---

### User Story 3 - Click from an evaluation result to the AI calls behind it (Priority: P2)

A developer runs an evaluation set (spec 005) with tracing on. Each evaluation case becomes a trace that contains
the AI calls the case made, labelled with the set name, case id, run id, expected outcome and whether the case
passed. In the viewer the developer filters to the run, opens a failing case and sees exactly which AI calls it made
and what they returned in terms of outcome, model and timing.

**Why this priority**: it joins evaluation (was the answer right?) with tracing (what actually happened?) on one
screen, which is what the owner asked for.

**Independent Test**: run one small evaluation set with tracing on; in the viewer, every case of the run appears as
a trace labelled with its set, case id, run id and pass/fail, containing its AI call spans.

**Acceptance Scenarios**:

1. **Given** an evaluation run with tracing on, **When** it finishes, **Then** each case appears as a trace labelled
   with set name, case id, run id, expected outcome and result.
2. **Given** a failing case, **When** the developer opens its trace, **Then** it contains the spans of every AI call
   made for that case.
3. **Given** the evaluation report, **When** the developer reads it, **Then** it states the run id to filter by in the
   viewer.
4. **Given** tracing is off, **When** an evaluation runs, **Then** it behaves exactly as before.

---

### User Story 4 - Change the viewer or the conventions in one place (Priority: P2)

The project expects its workflows and the generative-AI naming conventions (still marked experimental by the
standard) to change. A developer can send traces to a different viewer by changing configuration only, and can
rename spans or attributes, or follow a newer version of the conventions, by editing one tracing module, without
touching the pipeline, screening, interview or evaluation code.

**Why this priority**: the owner chose the open standard precisely so that tools and workflows can change; this
story keeps that promise.

**Independent Test**: point the app at a second viewer (for example a general-purpose trace viewer) by changing
configuration only; traces appear there. Then change one attribute name in the tracing module; the new name appears
in new traces with no other file changed.

**Acceptance Scenarios**:

1. **Given** the destination setting points at a different standard-compatible viewer, **When** applications are
   processed, **Then** traces arrive there with no code change.
2. **Given** a change to the naming in the tracing module, **When** new traces are produced, **Then** they use the
   new names and no other module needed editing.
3. **Given** the tracing module, **When** it is read, **Then** it states which version of the generative-AI
   conventions it follows.

---

### Edge Cases

- **Viewer down or slow**: traces are dropped silently after a short bounded buffer; the app never waits on it.
- **Viewer started after the app**: traces sent after the viewer starts appear; earlier ones may be lost.
- **Provider returns no token counts**: the span omits token counts rather than showing zero.
- **AI step skipped (no key)**: a span is still recorded with outcome "skipped", so the timeline shows why a step
  did nothing.
- **Very long errors**: error messages on spans are truncated to a short limit.
- **Concurrent processing**: applications processed at the same time produce separate traces that never mix spans.
- **Background interview steps**: each step runs as its own request; its spans still carry the interview id so they
  can be grouped.
- **App shutdown**: traces still buffered are flushed briefly on shutdown and otherwise dropped, never blocking exit.
- **Mis-set destination** (unreachable or malformed address): tracing turns itself off with one warning in the
  server log; the app keeps working.

## Requirements *(mandatory)*

### Functional Requirements

**Recording**

- **FR-001**: The system MUST record one top-level trace per processed application, containing one nested span per
  pipeline stage: read, scoring, each of the five integrity checks, automatic decisions and review.
- **FR-002**: The system MUST record one span per AI call (second-opinion score, AI review, AI notes, and the four
  interview agents), nested under the step that made it.
- **FR-003**: AI call spans MUST carry, named by the official generative-AI conventions: operation, provider,
  requested model, response model and input/output token counts when the provider returns them, and the error type
  on failure. Each span MUST also carry the call's outcome (ok, failed, rate-limited, unreadable, skipped).
- **FR-004**: Every application-level span MUST carry the application id, and every interview span the interview
  id, so traces can be found and grouped.
- **FR-005**: Failed steps MUST be marked as errors with the error type and a message truncated to a short limit.

**Privacy (constitution Principle I and Data Protection)**

- **FR-006**: By default, traces MUST NOT contain prompt text, response text, resume text, candidate names, email
  addresses or phone numbers: only ids, names of steps, models, counts, durations and outcomes.
- **FR-007**: A developer MUST be able to turn on recording of prompts and responses in traces with a separate
  setting, off by default (owner decision, 2026-12-22). When on, the recorded content MUST be exactly the
  identity-masked text the AI receives, never raw resume text, and it stays in the local viewer. The setting's
  description MUST say that turning it on stores candidate-derived text in the viewer.

**Configuration and safety (constitution Principle IV)**

- **FR-008**: Tracing MUST be off unless a destination is configured; with it off the system MUST send nothing.
- **FR-009**: The destination MUST be set by configuration only, using the standard tracing protocol, so any
  compatible viewer can receive traces without code changes.
- **FR-010**: Sending traces MUST happen in the background with a bounded buffer; a down, slow or unreachable viewer
  MUST NOT delay, fail or change any pipeline step, score, decision, page or email.
- **FR-011**: A tracing failure of any kind MUST NOT raise into application code; at most one warning is written to
  the server log.
- **FR-012**: The offline test suite MUST pass with no viewer and no network, and tests MUST be able to inspect the
  spans produced without a viewer.

**Maintainability**

- **FR-013**: All tracing setup, span names and attribute names MUST live in one tracing module; pipeline,
  screening, interview, AI and evaluation code MUST only call that module's functions.
- **FR-014**: The tracing module MUST state the version of the generative-AI conventions it follows.
- **FR-015**: The existing AI call records used by the Quality page (spec 005) MUST keep working unchanged; tracing
  is additional, and both MUST be fed from the same place so they cannot disagree about an outcome.

**Evaluation bench (spec 005)**

- **FR-016**: With tracing on, each evaluation case MUST be recorded as a trace containing the AI calls it made,
  labelled with set name, case id, run id, expected outcome and result. Results are shown only as these labelled
  traces, using the same standard as every other trace; no viewer-specific experiment or dataset interface is used.
- **FR-017**: The evaluation report MUST state the run id used to label its traces when tracing was on.
- **FR-018**: Evaluation runs MUST behave exactly as before when tracing is off.

**Developer workflow**

- **FR-019**: The project documentation MUST explain how to start the local viewer, turn tracing on, and point it
  at a different viewer.

### Key Entities

- **Trace**: one application's processing, one interview step, or one evaluation case; identified by the viewer,
  found by application id, interview id or evaluation run id.
- **Span**: one timed step with a name, start and end time, parent span, status (ok or error) and attributes.
- **AI call span attributes**: operation, provider, requested and response model, token counts, outcome, error type.
- **Evaluation labels**: set name, case id, run id, expected outcome, result.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: With tracing on and the viewer running, a developer can find the trace of a just-processed application
  by its id within 10 seconds of processing finishing.
- **SC-002**: 100% of pipeline stages and AI calls of a processed application appear as spans in its trace.
- **SC-003**: With tracing on and the viewer down, processing a batch of 50 applications produces identical scores and
  decisions to tracing off, and takes no more than 5% longer.
- **SC-004**: A default trace (content recording off) contains no prompt, response or resume text and no candidate name, email or phone
  number (checked automatically by a test).
- **SC-005**: Switching to a different compatible viewer needs only a configuration change, demonstrated once.
- **SC-006**: Renaming a span attribute requires editing exactly one file.
- **SC-007**: From an evaluation report, a developer can open the traces of a failing case in the viewer in under one
  minute.
- **SC-008**: The offline test suite still runs with no viewer, no network and no keys.

## Development-phase decisions

Recorded from the privacy and safety checklist review (owner: "be lenient, it's development", 2026-12-22):

- Content recording, when turned on, also covers interview questions and candidate answers sent to the interview
  agents; the same masked-input rule applies.
- Trace retention is whatever the local viewer keeps; a developer clears it by deleting the viewer's data. No
  retention rule until a shared viewer is chosen.
- A destination on another machine is allowed but logs one warning at startup that traces leave this machine.
- Limits: span buffer 2,048 spans (oldest dropped when full); error messages 200 characters; content 8,000
  characters per message.
- Content recording with tracing off does nothing.
- Evaluation traces follow the same privacy rules as application traces.
- "Negligible overhead" with tracing off means no measurable change in the test suite's run time; the 5% limit of
  SC-003 is measured on the same machine against the same batch with tracing off.
- The OpenTelemetry packages are pinned in the project's dependency list; the viewer needs Phoenix 15.10.0 or later
  for the generative-AI attributes to display in its AI layout.

## Assumptions

- The local viewer runs on the developer's machine; installing it is a developer step documented in the project, not
  an application dependency, because it is a separate program.
- The standard tracing libraries the application needs are already installed with the existing dependencies.
- The generative-AI naming conventions are still marked experimental; following them through one module is the
  agreed way to absorb future renames.
- The viewer may display generative-AI attributes as plain attributes rather than in a dedicated layout; this is
  acceptable because the owner chose the vendor-neutral standard over a viewer-specific naming scheme.
- Token counts are recorded only where the provider returns them; providers that do not are not estimated.
- Production deployment, sampling strategy and long-term trace retention are out of scope until a hosted or shared
  viewer is chosen.
- Tracing third-party libraries automatically (for example the interview agent framework's own internal steps) is out
  of scope; only the application's own steps and AI calls are traced.
