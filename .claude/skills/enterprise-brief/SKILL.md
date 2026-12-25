---
name: "enterprise-brief"
description: "Write the recurring enterprise-readiness brief for the ATS project owner / CEO (who sells to enterprise clients): a short Claude Doc showing what changed since the last brief and how each change moves the ATS closer to enterprise-ready, with evidence (numbers, live screenshots without candidate data), a before/now scorecard, risks and next steps. Use when the user asks for the brief, the update, the status report or the artifact 'of what has been done' for the boss/CEO/owner, or for the twice-weekly update. Not for technical changelogs or PR descriptions."
argument-hint: "Optional: focus or period (e.g. 'since Monday', 'include market position')"
user-invocable: true
disable-model-invocation: false
---

# Enterprise-readiness brief

## Arguments

```text
$ARGUMENTS
```

The reader is the project owner / CEO who sells the ATS to enterprise clients. App users are recruiters at client
companies; AI interviews are run by client HR. The brief is a **brief**: one page a busy executive reads in five
minutes, not a technical write-up. Every item answers "why does an enterprise buyer care?".

## 1. Find the starting point

1. Read `briefs/history.md`. The last entry gives the previous brief's date, link and scorecard ("Now" column). That
   scorecard becomes this brief's "Before" column. No history → "Before" = the state before the first brief.
2. Collect what changed since that date, from the repository only (never invent):
   - `git log --since=<last date> --oneline` and the commit bodies;
   - folders in `openspec/changes/archive/` dated since then, and what each `proposal.md` changed (in plain
     words). Work before 25 December 2026 is in `specs/*/spec.md` with Status Implemented;
   - test count: run `pytest -q` and note the total (compare with the last entry);
   - evaluation results: the newest reports in `evals/reports/` (status, key metrics, failing areas) and accepted
     baselines in `evals/baselines/`;
   - open risks: the previous brief's risks, plus anything new in the reports.
3. If nothing user-visible changed, say so in a short brief rather than padding it.

## 2. Optional live run for screenshots (ask first)

Screenshots make the brief credible. Before running anything that touches real data, ask the user:
- Fetching the hiring inbox processes **real candidates** and marks emails read: only with the user's yes.
- Otherwise use synthetic runs: `python -m evals run <set> --sample 8` with tracing on.

To capture: start Phoenix (`docker start ats-phoenix`, or the command in CLAUDE.md), start the app with the
`ats-traced` launch configuration, then screenshot with the browser tools:
- `/recruiter/quality` (decisions and AI step health): aggregates only, safe;
- Phoenix: Projects, one trace tree, a dataset experiment: no candidate content by default, safe;
- **Never** use screenshots of candidate pages, run pages or anything showing a real name, email, phone or resume
  text. Synthetic test names are fine.
Copy screenshots into `.archify/brief-<date>/` (untracked) before uploading.

## 3. Create the doc (Claude Docs)

Follow the artifact server's guidance for documents: create from the Docs type with the title
`ATS enterprise readiness update, <D Mon YYYY>`, bind it with one `batch` birth (title, byline
`<?claude block asof?> · <?claude block me?>`, one pending block per section), give the user the link, then fill one
section per `update` while they watch. Uploads go last (images inserted after the words).

Sections, in this order, each opening with its point:

1. **Headline**: 2–3 sentences on the single most important change for an enterprise buyer, then at most 4 bullets.
2. **Enterprise readiness scorecard**: table with Buyer area · The buyer's question · Before (dropdown) · Now
   (dropdown) · What changed. Areas: Proven accuracy, Fairness evidence, AI observability, Human control, Safe change,
   Data protection, plus any area a new feature opened (e.g. Certifications, Integrations, Candidate rights). Values:
   Missing / Partial / In place. Only move a rating with evidence.
3. **What shipped**: table Shipped · What it does · Why a buyer cares (one line each), then the screenshots under
   "Seen live" with one-line alt text each.
4. **What the measurements showed**: table Area · Result · Target · Verdict, numbers from reports only, with sample
   sizes.
5. **Risks and open items**: table Risk · Why it matters to a buyer · Plan. Carry over unresolved ones.
6. **Next steps**: 3–5 numbered items.
7. *(When asked or when new)* **Market position**: what competitors advertise vs us, in 3–5 bullets.

Style: plain words, no code names, file paths or jargon (say "test bench", "tracing dashboard", "privacy filter");
numbers with units and sample sizes; sentences under 25 words; no hype.

## 4. Record it

Append to `briefs/history.md`: date, doc link, the scorecard's Now values, test count, open risks (one line each).
Tell the user the link and the two or three things worth reading first. Offer to share nothing automatically: the doc
stays private until the user shares it.
