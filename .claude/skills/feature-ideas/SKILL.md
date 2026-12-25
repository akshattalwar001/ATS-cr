---
name: "feature-ideas"
description: "Walks through a user story for this ATS as a recruiter and as a candidate, and suggests up to 5 additions, each marked now, later or skip. Only the ones the owner approves are added. Use after a story is written or changed (\"feature ideas for this story\", \"what is this story missing\", \"walk through this story\"), and on each group of stories in the backlog stage. Not for building anything, for new features with no story yet (use build-feature), or for bug reports."
argument-hint: "A story, its ID in docs/backlog.md, or a group of IDs"
user-invocable: true
disable-model-invocation: false
---

# Feature ideas for a story

## User Input

```text
$ARGUMENTS
```

Find what the story misses while it is still cheap to add. Suggest only; write nothing until the owner approves.

## 1. Read

- The story and its acceptance criteria. An ID is in `docs/backlog.md`. With no story, ask for one and stop.
- The features in `docs/features.md` ("Won't be in version 1" there is the "later" list), the decisions in `docs/roadmap.md`, and the invariants in
  `CLAUDE.md`.
- The screens the story touches, so you don't suggest something the app already does.

## 2. Walk through it twice

Follow the story step by step, once as each person. Note where they would get stuck, wait, worry or make a mistake.

- **Recruiter:** 40 applicants, 10 minutes, interrupted halfway. What do they need to see first? What if they click the
  wrong thing, come back tomorrow, or a colleague already did it?
- **Candidate:** applied once, on a phone, nervous. Do they know what happened, what comes next and how long it takes?
  What if they applied by email, applied twice, or their details are wrong?

If one of them never meets this story, say so in one line and skip that walk.

## 3. Choose at most 5

Fewer is better, and none is a fine answer. Keep an idea only if you can name the moment in the walk that needs it.
Drop anything that is already built, in another story or on the "later" list, and anything that breaks a project rule.

| Mark | Meaning |
|---|---|
| **Now** | The story fails its own goal, or treats a candidate unfairly, without it |
| **Later** | Useful, but the story works without it |
| **Skip** | Looks tempting and isn't worth it. Say why, so it isn't raised again |

Version 1 is frozen. Adding an acceptance criterion inside the story is fine. A **Now** idea that is a feature of its
own must name something of the same size to take out.

## 4. Show it

```markdown
**<Story ID and title>**
Recruiter: <two or three sentences: the walk, and where it snagged>
Candidate: <the same>

| # | Idea | For | The moment that needs it | Size | Mark |
|---|---|---|---|---|---|
| 1 | <plain words> | Recruiter | <step in the walk> | S | Now |
```

For a group of stories, walk through the group as one journey: up to 5 ideas in total, not per story.

## 5. Ask, then add only what was approved

Ask with `AskUserQuestion` (multi-select) which Now and Later ideas to add. No answer means none. Then:

- **Approved Now:** add it to the story as a testable acceptance criterion, or as a new story if it is a feature of its
  own, and note what came out.
- **Approved Later:** add one line under "Won't be in version 1" in `docs/features.md`.
- **Not approved or Skip:** write it nowhere.

If the story was pasted in chat, reply with the updated story instead of editing a file. `docs/` is local: never commit it.
