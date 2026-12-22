# To-do

Parked work to pick up later. Features still go through the build-feature workflow (spec first) when started.

## Accuracy against human judgement

- [ ] **Expert-graded resume benchmark.** Have the head of HR (or a few recruiters) blind-grade about 100 real resumes
      against their jobs, without seeing the system's score, using a shared rubric. Compare the system with those
      grades (agreement on shortlist/review/reject, ranking, top-10 overlap) and keep a frozen test set. The evaluation
      bench's case format already accepts expert labels (`expected` entries with `source: "expert"`, specs/005).
      Added 2026-12-22; deferred by the owner.
- [ ] **Turn on the live overturn rate.** Recruiters confirm or overturn at least 10 of the automatic shortlists and
      10 of the automatic screening rejections waiting in the app (26 on 22 Dec 2026), so `/recruiter/quality` can
      show a real overturn rate instead of "Not enough data". Added 2026-12-22.
