# To-do

Parked work to pick up later. Features still go through the build-feature workflow (spec first) when started.

## Next, in this order (owner, 2026-12-22)

1. [ ] **Migrate the AI workflow to an orchestration library** (LangGraph or the Claude Agent SDK; choice open).
       Compare both against the evaluation bench baselines and the Phoenix traces, so the move is proven not to make
       anything worse.
2. [ ] **Move to a paid AI API tier** (Groq paid tier and/or Anthropic key). The free tier ran out of daily quota on
       22 Dec 2026 (AI reviews rate-limited; a 24-answer grader run took 21 minutes with 4 cases not run). Needed for
       full bench runs, the AI judges' self-check and a pilot.
3. [ ] **Phoenix evaluators and full Phoenix coverage** (only after 1 and 2):
    - Run every evaluation set once with Phoenix on, so each has its dataset and experiment in Phoenix (today only
      `ats-eval-screening-v1` exists).
    - Set up evaluators inside Phoenix (its Evaluators tabs: project and dataset evaluators), for example an AI judge
      that checks each written review against the resume, so Phoenix scores live traces itself. Needs an AI key
      configured in Phoenix; costs per trace. New spec (Phoenix-specific, like specs/007).

## Accuracy against human judgement

- [ ] **Expert-graded resume benchmark.** Have the head of HR (or a few recruiters) blind-grade about 100 real resumes
      against their jobs, without seeing the system's score, using a shared rubric. Compare the system with those
      grades (agreement on shortlist/review/reject, ranking, top-10 overlap) and keep a frozen test set. The evaluation
      bench's case format already accepts expert labels (`expected` entries with `source: "expert"`, specs/005).
      Added 2026-12-22; deferred by the owner.
- [ ] **Turn on the live overturn rate.** Recruiters confirm or overturn at least 10 of the automatic shortlists and
      10 of the automatic screening rejections waiting in the app (26 on 22 Dec 2026), so `/recruiter/quality` can
      show a real overturn rate instead of "Not enough data". Added 2026-12-22.
