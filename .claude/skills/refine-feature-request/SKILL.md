---
name: "refine-feature-request"
description: "Turns a raw feature request for this ATS project into a clear, structured feature brief, shows it to the user, and waits for their approval before any spec work starts. It is the first step of build-feature: run it whenever the user asks to build, add, create, implement, support or change a feature or behaviour (\"I want to build X\", \"add X\", \"make the system do X\"), before openspec-propose. Also use when the user asks to refine, sharpen or clean up a feature idea or prompt. Not for resuming a spec already in progress, typo fixes, refactors, dependency bumps, questions, or bug fixes that restore specified behaviour."
argument-hint: "The feature request in the user's own words"
user-invocable: true
disable-model-invocation: false
---

# Refine a feature request before building it

## User Input

```text
$ARGUMENTS
```

Feature requests usually arrive as one quick sentence. OpenSpec then builds a whole plan from that
sentence, so any guess made there is repeated in the plan, the tasks and the code. This skill fixes
that at the cheapest moment: it rewrites the request into a short brief, the user corrects it, and
only the approved brief goes to `build-feature`.

The brief is a rewrite, not a design. Do not plan code, pick files or write anything to `openspec/`.

## 1. Gather just enough context

Read quickly, do not research deeply:
- `CLAUDE.md` (workflow, invariants, conventions) and the project rules in `openspec/config.yaml`.
- The names in `openspec/specs/` and `openspec/changes/`, and the folders in `specs/` (read-only
  history), to spot an existing feature this request changes or repeats.
- Only the code or templates the request names directly, when that helps you describe today's
  behaviour in one line.

## 2. Write the brief

Use this template. Keep it to about one screen. Write in plain, non-technical language the user would
use; refer to screens and actions, not functions.

```markdown
## Feature brief: <short name>

**Your request:** "<the user's words, verbatim>"

**Goal:** <one or two sentences: what problem this solves and for whom>

**Who uses it:** <recruiter / candidate / HR interviewer / system / owner>

**Today:** <one line on current behaviour, or "Nothing like this exists yet">

**What changes:**
- <user-visible behaviour 1>
- <user-visible behaviour 2>

**In scope:** <bullets>
**Out of scope:** <bullets: things a reader might assume are included but are not>

**Rules it must respect:** <only the CLAUDE.md invariants this feature actually touches, e.g. masked
text only for AI, automated decisions overturnable and audited, audit() for user actions, offline tests>

**Done when:**
- <checkable outcome 1>
- <checkable outcome 2>

**Related spec:** <the openspec/specs/ or old specs/ folder if this changes or overlaps one, else "New feature">

**Assumptions I made:** <each guess you filled in, so the user can correct it>

**Open questions:** <at most 3, only ones that change what gets built; "None" is fine>
```

Guidelines:
- **Stay faithful.** Every item must trace back to the request or a stated rule. If you add
  something the user did not say, it goes under "Assumptions I made", never silently into scope.
- **Prefer an assumption to a question.** Pick a sensible default and list it; ask only when the
  answer would change the feature materially. build-feature's clarifying questions handle finer detail later.
- **Flag conflicts.** If the request would break an invariant (for example an AI note rejecting a
  candidate, unmasked resume text reaching an AI, resume-aware interview grading), say so at the top
  of the brief and propose a compliant version.
- **Flag bundles.** If the request is really several independent features, say so and propose which
  one to brief first; build-feature runs one feature per cycle.

## 3. Ask for approval

Show the brief in chat, then ask one question with `AskUserQuestion`:
"Approve this brief and start the spec cycle?" with the options **Approve** and **Request changes**.
If there are open questions, ask them in the same `AskUserQuestion` call (up to 3 extra questions),
so the user answers everything in one go.

- On **Request changes** or any comment: update the brief, show the full new version, and ask again.
  Repeat until approved.
- Never start `build-feature`'s next phase, or write any file, before the user picks Approve.

## 4. Hand off

Once approved:
1. Say in one line: "Brief approved."
2. Pass the **full approved brief** (not the original one-liner) back to `build-feature`
   as the feature description, together with answers to any open questions. If you were invoked on your own
   rather than from build-feature, invoke the `build-feature` skill with the approved brief as its
   arguments and note that refinement is already done, so it does not run again.
