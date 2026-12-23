# Feature Specification: Move AI to the Claude API and LangGraph

**Feature Branch**: `011-claude-langgraph-migration`

**Created**: 2026-12-23

**Status**: Implemented

**Input**: User description (voice, transcribed): "we want to move from whatever we have now, which is like Groq, I think, and Graph. So let's migrate to LangGraph. And yeah, and Claude API." Refined into an approved brief: run every AI step on one provider (Anthropic's Claude API) and orchestrate the AI workflows (the AI interview and application processing) with LangGraph, replacing Groq and CrewAI.

## Why this feature

Today the ATS depends on two AI providers and two ways of running multi-step work:

- **Groq** writes the resume review, fills the job form from pasted text, writes integrity plausibility notes, and runs the four AI interview agents by default.
- **Claude** gives the optional per-job AI score and acts as the evaluation bench's judge.
- **CrewAI** runs the interview agents; application processing is a hand-written sequence of steps.

Two vendors means two keys, two rate-limit behaviours, two sets of model retirements to track, and Groq's free-tier limits have already forced the interview agents onto split models. The project owner wants one provider (Claude) and one orchestration library (LangGraph) for every AI workflow, so the system is simpler to run, reason about and sell to enterprise clients. This is a platform change: recruiters and candidates should see the same screens, the same decisions and the same flow. Only AI-written wording may differ.

## Clarifications

### Session 2026-12-23

- Q: Which Claude model should the AI interview agents use by default? → A: Sonnet for question writing (preparation), evaluation and overall; Haiku for follow-ups.
- Q: Should application processing gain resumable checkpoints? → A: Yes. Progress is saved after each step so a run that stops partway continues from the failed step instead of starting again.
- Q: How does a stopped run continue? → A: Automatically when the app starts, and with a "Resume processing" button on the candidate page for a stuck application.
- Q: How long is a checkpoint kept? → A: Only until the run finishes; it is deleted as soon as processing completes, and always together with its application.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Every AI step runs on Claude (Priority: P1)

The resume review, job form autofill and integrity plausibility notes are produced by Claude instead of Groq. An operator sets one AI key (the Anthropic key) and every AI feature works; the Groq key is no longer read anywhere.

**Why this priority**: It removes the second vendor, which is the main point of the request, and it is the smallest change that delivers value on its own.

**Independent Test**: With only the Anthropic key set, apply to a job, open the candidate page and see an AI review; paste a posting into New job and click Fill the form; process a resume that triggers a plausibility note. Each works, and the Quality page lists each call under its step with no Groq provider anywhere.

**Acceptance Scenarios**:

1. **Given** only the Anthropic key is configured, **When** a resume is processed, **Then** the candidate page shows an AI review written by Claude and the rule score is unchanged.
2. **Given** the Anthropic key is missing or Claude is unreachable, **When** a resume is processed, **Then** scoring, screening and shortlisting finish exactly as today, the review is empty, and the failure is recorded on the Quality page.
3. **Given** a recruiter pastes a posting of 30 or more words on New job, **When** they click Fill the form, **Then** Claude fills only the empty fields, exactly as the autofill does today.
4. **Given** a resume with an implausible claim, **When** it is screened, **Then** a plausibility note is written by Claude, shown as an AI note, and never rejects the candidate.

---

### User Story 2 - The AI interview runs as a LangGraph flow on Claude (Priority: P1)

The AI interview's four agents (preparation, follow-up, evaluation, overall) run as steps of one LangGraph flow on Claude. CrewAI is removed. Candidates and recruiters see the same interview: same notice, same questions per difficulty tier, same follow-ups, same report.

**Why this priority**: The interview is the largest AI workflow and the only one on CrewAI; removing CrewAI is half of the request.

**Independent Test**: Set up an interview for a shortlisted candidate, open the candidate link, agree to the notice, answer every question and finish; open the report. Force one step to fail and use Retry: only that step re-runs.

**Acceptance Scenarios**:

1. **Given** a job with a difficulty tier, **When** an interview is created and started, **Then** the questions are written for that tier from the job posting (and at most the allowed masked resume snippets), as today.
2. **Given** a candidate answer, **When** it is graded, **Then** the evaluation and overall steps receive no posting and no resume text, and scores, verdicts, tallies and readiness bands are still computed by the system, not by the model.
3. **Given** a step fails (for example Claude times out), **When** the failure is recorded, **Then** the interview shows status "error" with the failing step named, and Retry re-runs only that step.
4. **Given** a completed interview, **When** the recruiter opens the report, **Then** it has the same sections and fields as an interview run before the migration.

---

### User Story 3 - Application processing runs as a resumable LangGraph graph (Priority: P2)

Processing an application (read and mask the resume, rule score with optional AI score, integrity screening, automatic shortlisting, AI review) runs as a LangGraph graph started from the same single entry point used by the careers form, the hiring mailbox and recruiter upload. Every outcome stays identical: same scores, same suggestions, same automatic rejections and shortlists, same audit entries. Progress is saved after each step, so a run that stops partway (crash, restart, outage) continues from where it stopped, automatically at the next app start or when a recruiter clicks **Resume processing**.

**Why this priority**: It brings the last multi-step workflow onto the same library, but it has no visible benefit on its own and carries the most risk, so it follows the provider switch and the interview.

**Independent Test**: Run the existing test suite for scoring, screening, shortlisting, email intake and upload unchanged; process the demo data and compare each application's score, suggestion, status, findings and audit entries with a run made before the change.

**Acceptance Scenarios**:

1. **Given** the same resume and job, **When** it is processed before and after the change, **Then** the rule score, suggestion, decision, integrity findings and automatic shortlist state are identical.
2. **Given** integrity screening finds a factual problem, **When** the graph runs, **Then** the application is rejected automatically and is not shortlisted (rejection still wins).
3. **Given** a failure inside automatic shortlisting, **When** the graph runs, **Then** it is audited as a shortlist error and scoring still completes.
4. **Given** an AI step fails, **When** the graph runs, **Then** the remaining steps still run and the application is not left half-processed.
5. **Given** the app stops after rule scoring but before screening, **When** it starts again, **Then** that application continues from screening without re-running the steps already done, and ends with the same outcome as an uninterrupted run.
6. **Given** an application whose processing is unfinished, **When** a recruiter opens its candidate page, **Then** it says processing is unfinished and offers **Resume processing**; clicking it continues the run and is audited.
7. **Given** a run that completes, **When** it finishes, **Then** its saved checkpoint is deleted.

---

### User Story 4 - The evaluation bench measures the new setup (Priority: P3)

The evaluation sets that tested Groq steps (review, screening) and the interview sets run against Claude, and their results are compared with the last accepted baseline so the owner can see whether quality held, improved or dropped.

**Why this priority**: It proves the migration did not lower quality, but it costs money and depends on the other stories being done.

**Independent Test**: Estimate the cost, run the review, screening and interview sets within the spend limit, and read the comparison with the old baseline in the report.

**Acceptance Scenarios**:

1. **Given** the migration is complete, **When** the owner runs the cost estimate, **Then** it shows the expected calls and cost without calling any model.
2. **Given** a run within the spend limit, **When** it finishes, **Then** the report compares each set with the previous baseline and the owner can accept the new run as the baseline.

---

### Edge Cases

- **Claude rate limit (429) or overload**: the step retries as today (honouring the server's wait time) and then fails silently; scoring never waits indefinitely.
- **Anthropic key missing**: AI steps are skipped and recorded as failures; the app still starts and rule scoring works. The interview set-up shows a clear "AI interviews need the Anthropic key" error rather than a crash.
- **A model in settings is retired or unknown**: the step fails like any other AI failure and the error names the model.
- **Interview in progress during deployment**: an interview started before the switch can continue or be retried after it; stored interview state stays readable.
- **Applications processed before the change**: their stored scores, reviews, findings and decisions are not touched; re-scoring a job runs them through the new graph.
- **Old settings left in `.env`** (`GROQ_API_KEY`, `ATS_GROQ_MODEL`, `INTERVIEW_LLM_PROVIDER=groq`): ignored without error; the app logs once that they are no longer used.
- **Claude returns malformed structured output** (review, autofill, interview steps): handled as today's malformed Groq output: empty review, no autofill, interview step error with Retry.
- **Resume requested twice at once** (startup resume and a recruiter click, or two clicks): only one run continues; the other is told it is already running.
- **Application deleted while its run is unfinished**: the checkpoint is deleted with it and nothing resumes.
- **Job settings changed between the stop and the resume**: the resumed steps use the job's current settings, the same as a re-score would.
- **A checkpoint cannot be read** (for example after an upgrade changes the graph): the run starts again from the beginning instead of failing, and this is audited.
- **Tracing off or on**: spans for each graph step and AI call are emitted as today when tracing is on, and nothing changes when it is off.

## Requirements *(mandatory)*

### Functional Requirements

**Provider**

- **FR-001**: The resume review, job form autofill and integrity plausibility notes MUST be produced by the Claude API.
- **FR-002**: The AI interview agents (preparation, follow-up, evaluation, overall) MUST be produced by the Claude API.
- **FR-003**: No part of the system MUST call Groq or read Groq settings; the Groq client code and any Groq-only dependency MUST be removed.
- **FR-004**: The model for each AI step MUST be configurable through settings, with defaults: Claude Haiku for the review, autofill, plausibility notes, AI score and interview follow-ups; Claude Sonnet for interview question writing (preparation), evaluation and overall.
- **FR-005**: The evaluation sets that previously exercised Groq steps MUST exercise the Claude-backed steps instead.

**Orchestration**

- **FR-006**: The AI interview MUST run as a LangGraph flow whose steps correspond to today's preparation, follow-up, evaluation and overall steps; CrewAI MUST be removed from the code and dependencies.
- **FR-007**: Application processing MUST run as a LangGraph graph started only from the existing single processing entry point, so the careers form, hiring mailbox and recruiter upload all still go through it.
- **FR-008**: The processing graph MUST run the steps in today's order (read and mask, rule score with optional AI score, integrity screening, automatic shortlisting, AI review) and produce identical scores, suggestions, decisions, findings, shortlist states and audit entries for the same input.
- **FR-009**: A failing interview step MUST set the interview to "error" with the failing step named, and Retry MUST re-run only that step.
- **FR-010**: The orchestration library and the AI provider MUST sit behind thin modules imported lazily, so the test suite can replace them and runs with no network and no keys.

**Resumable processing**

- **FR-017**: Application processing MUST save its progress after each graph step, so a run that stops partway can continue from the first unfinished step without re-running finished ones.
- **FR-018**: When the app starts, it MUST resume every unfinished application run automatically, one run at a time in the background, oldest first. Starting the app MUST NOT wait for, or fail because of, these resumes.
- **FR-019**: The candidate page MUST show when an application's processing is unfinished and offer a **Resume processing** action to recruiters; resuming MUST be audited (`processing_resumed`, with whether it was automatic or by a recruiter).
- **FR-020**: Only one run per application MAY be active at a time; a second resume request for an active run MUST be refused with a clear message.
- **FR-021**: A checkpoint MUST be deleted as soon as its run completes, and together with its application; it MUST hold only masked text and step results, never the raw resume.
- **FR-022**: A checkpoint that cannot be read MUST cause the run to start again from the beginning, audited, rather than fail.

- **FR-026**: A step that already finished MUST NOT run again on resume, so an automatic rejection or shortlist, and its audit entry, is applied at most once per run.
- **FR-027**: A resumed screening or decisions step MUST apply today's rules to the application as it is at that moment: if a recruiter decided or overturned it while the run was stopped, the system MUST leave that decision unchanged, exactly as a re-score would.
- **FR-028**: At startup, any checkpoint whose application no longer exists or is no longer unfinished MUST be deleted, so no checkpoint outlives its run.

**Rules carried over unchanged**

- **FR-011**: Only identity-masked text MUST reach Claude; the interview question writers MUST receive no more resume text than today.
- **FR-012**: AI failures MUST fail silently as today (empty review, no AI score, no plausibility note, no autofill) and MUST NOT block or change rule scoring, screening or shortlisting.
- **FR-013**: Only integrity screening (reject, from factual findings) and automatic shortlisting (shortlist) MAY set an application's decision, under today's rules; no graph step or AI output may set it otherwise.
- **FR-014**: Interview grading MUST stay resume-blind and difficulty MUST still come from the job.
- **FR-015**: Each AI call MUST still be recorded for the Quality page (step, outcome, duration) and traced with its provider and model when tracing is on; graph steps MUST appear as spans in the same trace as today's stages.
- **FR-023**: When tracing to Phoenix is configured, every Claude call (review, autofill, plausibility, AI score, each interview step) and every processing-graph step MUST appear in Phoenix's `ats` project with the Anthropic provider, the model, token usage and outcome, inside one trace per application run or interview step, grouped in Phoenix Sessions per application and per interview as today. Masked prompt/response content is recorded only when content recording is switched on, as today.
- **FR-024**: A resumed processing run MUST appear in Phoenix in the same application session as the run it continues, and the application MUST point at the latest run's trace, so the recruiter-decision annotation attaches to the trace that made the automatic decision.
- **FR-025**: Evaluation runs MUST keep creating Phoenix datasets and experiments, now with Claude-backed cases, and each case MUST link to its trace.
- **FR-016**: Settings documentation MUST list the new settings and mark the removed ones; leftover removed settings MUST be ignored without error.

### Key Entities

- **AI call record**: unchanged; its provider is now always Anthropic.
- **Interview session**: unchanged fields (status, failing step, stored step outputs); its steps are now produced by the LangGraph flow.
- **Application**: unchanged; processing now runs through the graph but writes the same fields.
- **Processing checkpoint** (new): the saved progress of one application's unfinished processing run: which steps are done and their results (masked text only). Exists only while the run is unfinished; deleted when the run completes or the application is deleted.
- **Settings**: Groq key and Groq model removed; interview provider switch removed; per-step Claude model settings added.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: With one AI key configured, 100% of AI features (review, autofill, plausibility notes, AI score, every interview step) work end to end.
- **SC-002**: With AI calls replaced by fixed test responses, every application in the demo data gets identical score, suggestion, decision, findings and shortlist state before and after the change (0 differences).
- **SC-003**: The full offline test suite passes with no network access and no keys.
- **SC-004**: A complete AI interview (notice, every question, follow-ups, report) can be finished by a candidate, and a forced step failure is recovered by one Retry.
- **SC-005**: On the review, screening and interview evaluation sets, the pass rate is within 5 percentage points of the last accepted baseline or better; any larger drop is reported to the owner before the change is accepted.
- **SC-006**: Processing time per application stays within 20% of today's, measured on the demo data with AI calls stubbed.
- **SC-009**: With Phoenix running, processing one application and completing one interview shows 100% of their AI calls and graph steps in Phoenix, each with provider "anthropic" and a model name, and no call or step is missing compared with the Quality page counts.
- **SC-007**: A search of the code and dependency list finds no Groq or CrewAI reference outside history and specs.
- **SC-008**: A run interrupted at any step and then resumed ends with the same outcome as an uninterrupted run, and no completed run leaves a checkpoint behind.

## Assumptions

- "Graph" in the user's request meant CrewAI, the current agent framework (not Microsoft Graph, which stays the hiring mailbox).
- Groq is removed completely; there is no fallback provider. When Claude is down, AI steps fail silently as they do today.
- Prompts are kept as close to today's as Claude allows; changes are limited to what the provider and structured-output format require.
- Existing stored data (reviews, findings, interview turns) is not regenerated.
- Running the real evaluation sets costs money and stays within `EVAL_SPEND_LIMIT_USD`; the owner accepts the new baseline.
- The optional voice server for interviews is unchanged.
- The app runs as a single worker process, as today; the one-run-per-application guard relies on it.
- Moving off Groq's free tier means every AI call is now paid Claude usage. The owner accepts this; spending is limited by the Anthropic account's own limits, and the Quality page shows call volume per step. No new in-app spending cap is added (the eval bench keeps `EVAL_SPEND_LIMIT_USD`).
- Rollback: the new column and the checkpoint tables are additive. Reverting the code leaves them unused and harmless; no data needs converting back. Stored reviews, findings and interview turns stay readable either way.
- The constitution's wording naming Groq and CrewAI (Principles I and IV) is updated as a wording-only amendment in the documentation phase; no principle changes.
