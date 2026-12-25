---
name: "build-feature"
description: "Mandatory entry point for building any new feature, capability, page, workflow, integration or behaviour change in this ATS project. Drives the request through one OpenSpec change in order (brief for approval, project rules check, clarify, propose, owner review, analyze, apply, test, converge, docs, archive), with gates between phases, and can resume a change already part-way through. Use whenever the user says they want to build, add, create, implement, introduce, support or change a feature or behaviour (\"I want to build X\", \"add X\", \"let's make the system do X\", \"continue the feature\"), even if they do not mention specs. Use it instead of starting openspec-propose or openspec-apply-change directly. Not for typo fixes, pure refactors with no behaviour change, dependency bumps, questions, or a bug fix that restores already-specified behaviour."
argument-hint: "Feature description, or the name of a change in openspec/changes/ to resume"
user-invocable: true
disable-model-invocation: false
---

# Build a feature the spec-driven way

## User Input

```text
$ARGUMENTS
```

Every new feature goes through one OpenSpec change. There is no "just code it" path. This skill
decides which phase comes next. For Propose, Apply and Archive it invokes the matching `openspec-*`
skill with the Skill tool: load that skill and follow it, do not work from memory. The other phases
are written out here because OpenSpec has no step for them.

## 0. Decide whether this is a feature

It is a **feature** if it adds or changes what users, candidates, recruiters or the system can do or
see: pages, routes, settings, automated decisions, AI steps, integrations, data fields, and changes
to scoring, screening, shortlisting or interviews.

It is **not a feature**, so work directly, if it is a typo or wording fix, a refactor with no
behaviour change, a dependency bump, a test-only change, a question, or a bug fix that restores
behaviour a spec already describes.

**If unsure, treat it as a feature.** When you skip the workflow, say in one line why. If the user
asks to skip phases for a feature, offer to move fast through them (sensible defaults, few
questions), but do not bypass them.

## 1. Find where the work stands

- `openspec/specs/` says how the system behaves, for areas changed since 25 December 2026.
- `openspec/changes/` holds open changes, and `openspec/changes/archive/` finished ones.
- `specs/001` to `specs/016` are **read-only history** from Spec Kit. Read them to learn how existing
  behaviour was specified. Never edit, convert or resume them.

Run `openspec list --json`. If the request matches an open change, **resume** it: run
`openspec status --change <name> --json`, count the ticked tasks, and start here:

| The change has | Start at |
|---|---|
| Some documents missing | Propose (4), for the missing ones |
| All documents, no approval recorded in `proposal.md` | Owner review (5) |
| Approval recorded, no task ticked | Analyze (6) |
| Some tasks ticked | Apply (7) |
| All tasks ticked | Test (8) |

Otherwise it is new: start at the brief (2). One change at a time: if another change is open, say so
and ask whether to finish it first. Show the user the phase list with the current position, and keep
the task list tool in step with it.

## 2. Brief (gate)

Invoke `refine-feature-request` with the user's request and wait for approval. The **approved brief**
is the feature description from then on. Skip this when resuming, or when the arguments say
refinement is already done.

## 3. Rules check and clarifying questions (gate)

**Rules check.** Read the project rules in `openspec/config.yaml` and the invariants in `CLAUDE.md`.
If the request would break one (for example, an AI note changing a decision, unmasked resume text
reaching an AI, or resume-aware grading), stop. Say which rule, and offer a version that complies or
a change to the rule. A rule change needs the owner's approval. Then edit `openspec/config.yaml`
(raise its version, add a line saying what changed) and `CLAUDE.md` in the same change.

**Clarify.** Always do this before proposing. Look for gaps that would change what gets built or how
it is tested: scope edges, who may do it, data kept and for how long, error and empty cases, emails
sent, what happens to existing records, privacy and fairness. Ask up to 5 questions with
`AskUserQuestion`, most important first, each with a recommended option. Never guess about users, law
or money. If nothing is worth asking, say so and continue. Pass the answers to Propose, so they are
written into the documents and not only in chat.

## 4. Propose, using `openspec-propose`

- Pass the approved brief and the answers. It writes `proposal.md`, `specs/`, `design.md` and
  `tasks.md` in `openspec/changes/<name>/`. Always write `design.md`: it holds the project rules
  check.
- The specs say what the system does, including error and empty cases. Each requirement has at least
  one scenario someone could test.
- **Changing behaviour that only the old `specs/` describe:** `openspec/specs/` has no text to modify
  yet, so write the full new behaviour of that requirement under `ADDED Requirements`. Do not
  back-fill anything the change does not touch.
- Run `openspec validate <name> --strict` and fix what it reports.

## 5. Owner review (gate)

Two reviews, in this order: first `proposal.md` with `specs/` and `design.md`, then `tasks.md`. For
each:

1. **Show it.** Open the files in the app's file pane (`mcp__ccd_view__show_pane`, loaded with
   ToolSearch if deferred), or give links. Summarise in chat what they contain and the decisions and
   defaults taken.
2. **Ask** with `AskUserQuestion`: **Approve** or **Request changes**.
3. **Wait.** On changes, edit with `openspec-update-change`, show it again and ask again. If the
   specs change after the tasks were written, bring the tasks into line.

After both, add one line at the end of `proposal.md`: `Approved by the owner: <date>`. If a later
edit changes what gets built, remove the line and review again.

## 6. Analyze (quality gate)

Read-only. Run `openspec validate <name> --strict`, then compare the documents and report a short
table with severities:

- **CRITICAL:** conflicts with a project rule or a `CLAUDE.md` invariant; a requirement with no task;
  documents that contradict each other on behaviour.
- **HIGH:** a requirement that can't be tested; a missing error, empty or permission case; candidate
  data, scoring or decisions touched with no test task; clashes with behaviour in `openspec/specs/`
  or the old `specs/`.
- **MEDIUM and LOW:** a task no requirement needs, vague words, inconsistent names, duplicates.

Fix CRITICAL findings and analyze again. Fix HIGH ones or get the user's explicit OK. List the rest
and carry them forward. A fix that changes what gets built goes back to the owner review.

## 7. Apply, using `openspec-apply-change`

- **Switch to Sonnet first.** On entering this phase (also when resuming here), before invoking
  `openspec-apply-change`, switch this session to Sonnet with
  `mcp__ccd_session_mgmt__set_session_model` (`session_id: "self"`, `model: "claude-sonnet-5-6"`; load
  it with ToolSearch if it is deferred). The owner asked for this as a standing rule on 2026-12-23.
  Skip it if the session is already on Sonnet. If the switch is refused or the tool is missing, tell
  the user in one line and ask them to pick Sonnet in the model picker, then continue. Phases before
  this one stay on the user's model.
- Work through `tasks.md` in order and tick each item as it is done.
- Follow the conventions in `CLAUDE.md`: record user-visible actions with `audit()`, keep live network
  calls behind thin modules, keep new tests offline.
- For a large change, report progress after each task group. Continue unless the user says otherwise.

## 8. Test

- Run `pytest`. All tests must pass and stay offline. Never weaken or delete a test to make it pass.
- If a page or route changed, run the app on a **copy** of the database and check the screens. Never
  test on the real candidate database.
- If an AI prompt, model or matching step changed, run the relevant evaluation set and compare it with
  the baseline. Evaluations cost money: run `python -m evals run <set> --estimate-only`, tell the user
  the cost and wait for a yes. If they say no, report that it was not run.
- Fix failures before continuing.

**Evaluator (gate).** Required when the change touches scoring, automatic rejection or shortlisting, name
hiding (masking), logins, or anything that reads, stores or shows candidate data. Optional otherwise.

- Launch the `evaluator` subagent fresh each round (never a fork). Give it only the change name and
  "Round N of 3". Never tell it how you built the change, what you think works or what to skip.
- It reports pass or fail per requirement, from a throwaway copy of the app. It cannot edit anything. If
  the agent type is not available, run `claude -p --agent evaluator "Change <name>. Round N of 3."`.
- Record each round in `tasks.md` as `Evaluator round N: PASS` or `FAIL (requirements ...)`, so a resumed
  session keeps count.
- On FAIL, fix the cause, run the tests and start the next round. If you think a finding is wrong, show it
  to the user; do not argue with the evaluator or reword the requirement.
- **After 3 failed rounds, stop** and ask the user, with what still fails and what you tried.
- Show the user the last report. Anything "Not tested" is listed in the final report.
- If Converge adds code afterwards, run the evaluator again on the finished change.

## 9. Converge

Read the code against every requirement, scenario and task. Report each requirement as met, partly
met or missing, with the file that shows it. Add missing work to `tasks.md` as a "Convergence" group,
then go back to Apply, Test and Converge. Stop after 3 rounds and tell the user what is still open.

## 10. Docs

- Update the guide in `.claude/rules/` for the area you changed (architecture, routes, settings, data fields,
  audit actions). `CLAUDE.md` itself changes only for new commands, invariants or conventions, or a new guide.
  Keep it under 200 lines. Document new settings in `.env.example`.
- If building it changed what was agreed, update the change's documents too.
- Update `docs/backlog.md` and `docs/roadmap.md` if they exist. They are local and never committed.

## 11. Archive, using `openspec-archive-change`

- Only when every task is ticked, the tests pass, converge has nothing missing and, where it is required,
  the last evaluator round is a PASS.
- Choose "Sync now", so `openspec/specs/` describes the new behaviour. Then run
  `openspec validate --specs`.
- Finish with the final report and tell the user what to click to check it themselves.

## Rules that apply throughout

- **Order is fixed.** No feature code before the owner has approved the tasks and Analyze has passed.
- **One feature per change.** If the request holds several independent features, propose splitting it.
- **Decisions go in the documents,** not only in chat, before you act on them.
- **Stop only at gates:** the brief, clarifying answers, the two reviews, rule conflicts, CRITICAL or
  HIGH findings, paid evaluations, failing tests that need a decision, 3 failed evaluator rounds, and the end. Between gates,
  keep going without asking "shall I continue?".
- **Git:** ask before every commit and every push. After archiving, the Stop hook
  (`.claude/hooks/spec_commit_check.py`) reminds you to ask. Do not create branches or pull requests
  unless the user asks.
- **The repo is public.** A change about a security problem that is not fixed yet stays uncommitted,
  documents included, until the fix ships.

## Final report

The change name and archive folder; phases run, and any skipped with the reason; decisions made;
findings carried forward; tasks completed; test and evaluation results; converge result; docs
updated; anything left open. Do not claim verification you did not perform.
