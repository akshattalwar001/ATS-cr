---
name: "build-feature"
description: "Mandatory entry point for building any new feature, capability, page, workflow, integration or behaviour change in this ATS project. Drives the request through the complete GitHub Spec Kit spec-driven development cycle in order (refine the request for approval, constitution check, specify, clarify, plan, tasks, analyze, implement, test, converge, docs) by invoking each speckit-* skill, with gates between phases, and can resume a feature already part-way through. Use whenever the user says they want to build, add, create, implement, introduce, support or change a feature or behaviour (\"I want to build X\", \"add X\", \"let's make the system do X\", \"go ahead with spec 00N\", \"continue the feature\"), even if they do not mention specs. Not for typo fixes, pure refactors with no behaviour change, dependency bumps, questions, or a bug fix that restores already-specified behaviour."
argument-hint: "Feature description, or a spec folder such as specs/005-llm-evaluation-suite to resume"
user-invocable: true
disable-model-invocation: false
---

# Build a feature the spec-driven way

## User Input

```text
$ARGUMENTS
```

In this project every new feature goes through the full Spec Kit cycle. There is no shortcut and no
"just code it" path for features. This skill is the conductor: it decides which phase comes next and
runs each phase by invoking the matching `speckit-*` skill with the Skill tool. Do not re-implement a
phase's instructions from memory. Load the phase skill and follow it, because each one holds the
templates, scripts and hooks for that phase.

## 0. Decide whether this is a feature

It is a **feature**, so this workflow is required, if it adds or changes what users, candidates,
recruiters or the system can do or see. That includes new pages, routes, settings, automated
decisions, AI steps, integrations, data fields and changes to scoring, screening, shortlisting or
interview behaviour.

It is **not a feature**, so work directly without this workflow, if it is one of these:
- a typo or wording fix
- a refactor with no behaviour change
- a dependency bump
- a test-only change
- a question or an investigation
- a bug fix that restores behaviour an existing spec already describes

**If unsure, treat it as a feature.** When you skip the workflow, say in one line why it doesn't apply.

If the user asks to skip phases or "just build it" for a feature, explain that this project requires
the spec-driven cycle and offer to move fast through it (sensible defaults, few questions). Do not
bypass it.

## 1. Find where the feature stands (resume support)

Read `.specify/feature.json` and list `specs/`. Then decide which case applies:

- **New feature**: no existing spec matches the request. Start at phase 2.
- **Resume**: the user names a spec folder or number ("spec 005"), or the request clearly matches an
  existing spec. Point `.specify/feature.json` at that folder, then pick the starting phase from what
  the folder holds:

| Folder holds | Start at |
|---|---|
| `spec.md` only | Clarify (3) |
| `spec.md` and `plan.md`, no `tasks.md` | Tasks (5) |
| `tasks.md`, no `- [x]` items | Analyze (6) |
| `tasks.md` with some items done | Implement (7) |
| `tasks.md` all done | Converge (9) |

- **Change to an existing feature**: update that feature's spec first (re-run Specify for it, or edit
  `spec.md` with the user), then continue from Clarify. Never change behaviour without the spec
  changing first.

Before any phase starts, show the user the phase list with the current position. Keep the task list
tool in step with it.

## 1b. Refine the request (new features and changes only)

For a **new feature** or a **change to an existing feature**, invoke the `refine-feature-request`
skill with the user's request before Phase A. It turns the request into a structured brief and waits
for the user to approve it. Do not start Phase A or Specify until the brief is approved. From then
on, the **approved brief** is the feature description: pass it to `speckit-specify` in Phase 2.

Skip this step when:
- **resuming** a spec already in progress (the spec already holds the approved description), or
- the arguments say refinement is already done (`refine-feature-request` invoked this skill with an
  approved brief).

## 2. Phase sequence

Run the phases in this order. After each phase, confirm its "Done When" items were met before moving
on, then give the user one line saying what was produced and which phase is next.

### Review gate (after Specify, Plan, Checklist and Tasks)
The user reviews every generated document before the cycle moves on. After each of those phases:
1. **Show it.** Open the main file in the app's file pane (`mcp__ccd_view__show_pane`, loaded with
   ToolSearch if it is deferred): `spec.md` after Specify, `plan.md` after Plan, the new checklist
   after Checklist, `tasks.md` after Tasks. If the pane can't be opened, give the file as a clickable
   link instead. Then write a short summary in chat: what it contains, the key decisions or defaults
   it took, and any other files the phase produced (e.g. `research.md`, `contracts/`).
2. **Ask.** One question with `AskUserQuestion`: "Approve <file> and move on to <next phase>?" with
   the options **Approve** and **Request changes**.
3. **Wait.** Do not start the next phase until the user picks Approve. On Request changes (or any
   comments), edit the document, show it again and ask again. Repeat until approved.
4. Record the approval in one line in chat ("spec.md approved") and continue.

### Phase A: Constitution check (before Specify)
- Read `.specify/memory/constitution.md` and `CLAUDE.md`.
- If the request would break a principle, for example letting an AI note change a decision, sending
  unmasked resume text to an AI, or making grading resume-aware, stop. Tell the user which principle
  it breaks. Offer a constitution amendment through `speckit-constitution`, which needs the project
  owner's approval, or a version of the feature that complies.
- Only invoke `speckit-constitution` when an amendment is agreed, or when no constitution exists.

### Phase 2: Specify, using `speckit-specify`
- Pass the approved feature brief from step 1b (or, when it was skipped, the user's description in
  their words), plus any decisions already made in the conversation.
- Output: `specs/<NNN>-<name>/spec.md` and `checklists/requirements.md`, with
  `.specify/feature.json` updated.
- Then run the **review gate** for `spec.md`.

### Phase 3: Clarify, using `speckit-clarify`
- Always run it. It asks the user up to 5 targeted questions and writes the answers into the spec.
- This is a **user gate**: wait for the answers. If the skill finds nothing worth asking, say so and
  continue.

### Phase 4: Plan, using `speckit-plan`
- Output: `plan.md`, `research.md`, `data-model.md`, `contracts/`, `quickstart.md`.
- The plan's Constitution Check must pass. If it fails without a justification the user accepts, go
  back to Phase A.
- Then run the **review gate** for `plan.md`.

### Phase 4b: Checklist, using `speckit-checklist` (when it adds value)
- Run it when the feature touches security, privacy, candidate data, automated decisions, AI calls or
  a legal or compliance area. In this ATS that is most features.
- Otherwise note that it was skipped and why.
- When it runs, run the **review gate** for the checklist it wrote.

### Phase 5: Tasks, using `speckit-tasks`
- Output: `tasks.md`, dependency-ordered and grouped by user story.
- Then run the **review gate** for `tasks.md`.

### Phase 6: Analyze, using `speckit-analyze`
- This is a **quality gate**. It reads the artifacts and changes nothing.
- CRITICAL findings, including any constitution conflict, must be fixed before implementing: edit
  the spec, plan or tasks, then re-run analyze.
- For HIGH findings, fix them or get the user's explicit OK to proceed.
- MEDIUM and LOW findings can be listed and carried forward.

### Phase 7: Implement, using `speckit-implement`
- Work through `tasks.md` phase by phase, checking items off as they are done.
- Follow `CLAUDE.md` conventions:
  - Every new column needs a line in `_ensure_schema`.
  - Record user-visible actions with `audit()`.
  - After changing `app/static/style.css`, bump `?v=` in `app/templates/_head.html`.
  - Keep live network calls behind thin modules.
  - New tests must run offline.
- For a large feature, stop at the end of each user-story phase to report progress. Continue unless
  the user says otherwise.

### Phase 8: Test and verify
- Run `pytest`. All tests must pass and stay offline.
- If the feature changes a page or route, run the app (`uvicorn app.main:app --reload`, or the
  preview tools) and check the changed screens.
- If the feature changes an AI prompt or model and `evals/` exists, run the relevant evaluation set
  and compare it with the baseline.
- Fix failures before continuing. Never mark a task done while its tests fail.

### Phase 9: Converge, using `speckit-converge`
- This checks the code against the spec, plan and tasks.
- If it adds a "Convergence" phase to `tasks.md`, go back to Phase 7 for those tasks, then Phase 8,
  then converge again.
- Stop after 3 converge rounds and report anything still open.

### Phase 10: Documentation sync
- Update `CLAUDE.md` for new commands, settings, architecture, routes, data fields, audit actions or
  invariants, and `.env.example` for new settings.
- If an invariant changed, update `.specify/memory/constitution.md` in the same change. This only
  happens after an approved amendment.
- Mark the spec's **Status** as `Implemented`.

## 3. Rules that apply throughout

- **Order is fixed.** Never write feature code before `tasks.md` exists and Analyze has passed.
- **One feature per cycle.** If the request contains several independent features, propose splitting
  them and run one cycle each.
- **Keep decisions in the artifacts, not only in chat.** If the user decides something mid-way, write
  it into the spec or plan before acting on it.
- **The user stops the workflow only at gates.** These are the feature brief approval, the review
  gates (spec, plan, checklist, tasks), clarify answers, constitution conflicts, CRITICAL or HIGH analyze findings, failing tests
  that need a decision, and the end. Between gates,
  keep going without asking "shall I continue?".
- **Git:**
  - Committing a finished cycle is automatic: once the spec's Status is `Implemented`, the project's
    Stop hook (`.claude/hooks/spec_commit_check.py`) has a subagent commit that feature's files,
    then you ask the user whether to push. Follow the hook's instructions; push only on a yes.
  - Otherwise do not commit, push, create branches or open pull requests unless the user asks.
  - When the user asks for a commit mid-cycle, prefer one commit per phase group: spec artifacts,
    then each user story's implementation.
- **Hooks:** each `speckit-*` skill handles `.specify/extensions.yml` hooks itself. Do not skip its
  hook steps.

## 4. Final report

When the cycle ends, report:
- the spec folder
- the phases run, and any skipped with the reason
- the clarifications decided
- the analyze findings carried forward
- the number of tasks completed
- the test result
- the converge result
- the docs updated
- anything left open

Do not claim verification you did not perform.
