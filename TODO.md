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

- [ ] **Compliance pack for AI matching (after the composite-skill spec).** Candidate notice text that AI matching is
      used and what it does, an exportable per-candidate decision log (matches, quotes, points), and a selection-rate
      report by stage to support bias audits. Reason: CV screening and ranking are high-risk under the EU AI Act
      (Annex III; start date disputed between 2 Aug 2026 and 2 Dec 2027, check with counsel), and NYC Local Law 144
      requires an independent yearly bias audit, a public summary and candidate notice when a tool is the sole or
      highest-weighted factor. Added 2026-12-23.

## Development workflow

- [ ] **Worker and evaluator loop for building features.** A worker agent does the work and a separate evaluator
      agent checks it; the loop repeats with the evaluator's feedback until it approves (the evaluator-optimizer
      pattern). The evaluator decides on the owner's behalf from its context (CLAUDE.md rules, the approved brief and
      spec as "done when" checks, test and lint results) and comes to the owner only for decisions with a big impact
      across the project (for example architecture, data model, public API, new dependency) or when it hits the
      round limit without passing. Best practices: keep the evaluator separate from the worker, make the pass bar
      concrete and machine-checkable where possible, and cap the number of rounds. Likely a skill next to
      build-feature. Added 2026-12-23; parked by the owner.

## Next spec (queued by the owner, 2026-12-23)

- [x] **Skill matching by composite skills, using Claude instead of exact keywords.** Done in specs/012 (2026-12-23). Today scoring matches keywords,
      mostly from the resume's skills section, so candidates who have the skills but word them differently are missed.
      - **Gate 1, job autofill:** when a posting is pasted and **Fill the form** is clicked, Claude normalises the
        job's skills to composite skills (for example "Salesforce" made up of Salesforce Flow, Salesforce Access,
        Salesforce maintenance and so on), so every later step works from the same names.
      - **Gate 2, resume parsing:** Claude reads the whole resume (projects and experience, not only the skills
        section) and normalises what it finds to the same composite skills; a candidate who lists only "Salesforce"
        but describes Salesforce Flow work in a project is credited.
      - Matching then compares composite skills instead of exact keywords.
      - **Watch:** the constitution (Principle III) requires `rule_score` to stay deterministic and explainable, and
        Principle II says an AI output alone must not shortlist or reject. Options for the spec: keep the score
        rule-based over the normalised skills (Claude only extracts and normalises, with the evidence shown to the
        recruiter), or amend the constitution with the owner's approval. Masked text only, as always. Measure the
        change with the evaluation bench (score agreement before and after, and the expert-graded benchmark below).
      - **Feature set to consider** (from the owner's reference, dreamshift.net "ATS semantic search 2026", a resume
        service's article, vendor claims unverified). What we already have is marked:
        - Meaning-based matching: embed resume chunks (each bullet, title, skill cluster) and the job, and compare by
          meaning so different wording still matches ("led cross-functional initiatives" ~ "managed interdepartmental
          projects"). Fits as layer 1: embeddings propose composite-skill matches, Claude confirms with a quoted line.
        - Whole-resume parsing, chunk by chunk, not only the skills section (the owner's gate 2).
        - Adjacent-skill inference (Eightfold's "capability graph": Airflow work suggests dbt/Snowflake). Show as an
          inferred skill with its evidence, never counted as a stated one without a recruiter's say.
        - Outcome-based matching: credit results-oriented lines ("reduced churn by 12%") that match the job's outcomes.
        - Ranking with a short "why they matched" summary per candidate (we have the AI review; add the matched skills
          and evidence).
        - Keyword-stuffing and hidden-text detection (we have the hidden-text check in integrity screening; consider
          out-of-context skill lists and unusual term density).
        - Coherence: a scattered "skills salad" scores lower than a focused profile.
        - Retrieval over the candidate database (RAG), for "find past applicants who fit this job".
        - The article does not cover a skill taxonomy, proficiency or recency, or bias controls; our design needs
          all four (composite skills are a taxonomy; the fairness eval set covers bias).

## Accuracy against human judgement

- [ ] **Expert-graded resume benchmark.** Have the head of HR (or a few recruiters) blind-grade about 100 real resumes
      against their jobs, without seeing the system's score, using a shared rubric. Compare the system with those
      grades (agreement on shortlist/review/reject, ranking, top-10 overlap) and keep a frozen test set. The evaluation
      bench's case format already accepts expert labels (`expected` entries with `source: "expert"`, specs/005).
      Added 2026-12-22; deferred by the owner.
- [ ] **Turn on the live overturn rate.** Recruiters confirm or overturn at least 10 of the automatic shortlists and
      10 of the automatic screening rejections waiting in the app (26 on 22 Dec 2026), so `/recruiter/quality` can
      show a real overturn rate instead of "Not enough data". Added 2026-12-22.
