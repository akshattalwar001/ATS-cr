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

## Walkthrough feedback (owner, 2026-12-23)

Noted during the owner's end-to-end run-through; to be implemented together once the run-through is done.

- [ ] **Show progress while Fill the form runs.** Clicking **Fill the form** on the New job page
      (`app/templates/job_form.html:30`, `POST /recruiter/jobs/autofill`) gives no sign that anything is happening
      until the page reloads, and the Claude call plus skill normalisation can take several seconds. Show a loading
      bar or spinner with a short status ("Reading the posting…"), and disable the button so it can't be clicked
      twice. No client-side framework: a small inline script on submit is enough. Raised by the owner, 2026-12-23.
- [ ] **Explore parallel resume processing (exploration first, no build yet).** Today every resume goes through the
      graph one at a time: a mailbox fetch or upload loops over files in one background job (`app/runs.py`,
      `bulk_upload.py:148`, `email_intake.py:141`), careers-form and Re-score tasks queue in one worker, and only the
      3 skill-matching votes run in parallel (`skill_matching.py:419`). No Batch API is used. A 50-resume upload takes
      about 50 × one resume, mostly waiting on Claude. Explore and measure: a small worker pool (3–5 resumes at once)
      within Anthropic rate limits; the Message Batches API for bulk, non-urgent work like Re-score (about half the
      cost, results in minutes to hours); and what each needs (SQLite single-writer waits, the per-application run
      lock, checkpoints, run-page progress, Quality page rate-limit counts). Output: timings before and after on a
      fixed set, and a recommendation. Raised by the owner, 2026-12-23.
- [ ] **Filter and sort panel on the job's candidate list** (`/recruiter/jobs/{id}`, `job_candidates` in
      `app/main.py:746`, `candidates.html`). Today the list is always sorted by score, highest first, and the only
      filters are the status tabs (All, To review, Reject queue, Shortlisted, Hold, Rejected). Add a filter panel the
      recruiter can combine with those tabs:
      - **Score:** sort highest → lowest (and back), plus a minimum/maximum score range.
      - **Skills:** pick one or more of the job's skills and show only candidates matched on them, from the stored
        verified matches in `Application.match_data` (say whether inferred and keyword matches count, and show
        "all of" vs "any of").
      - **Experience:** minimum (and maybe maximum) years, from the relevant-experience months in `match_data`
        (fall back to the parsed years for candidates scored before spec 012).
      Server-rendered (query string, no client framework), filters kept in the URL so a view can be shared, and a
      "clear filters" link. Raised by the owner, 2026-12-23. New behaviour: goes through build-feature.
- [ ] **Candidate page: redesign for HR and recruiters, and always show the Timeline and Skill history data.** The
      candidate page (`/recruiter/applications/{id}`, `app/templates/application/`) needs a UI/UX pass aimed at the
      real user, an HR or recruitment person rather than an engineer: clearer layout, less jargon, the key facts first.
      Specifically, the **Timeline** and **Skill history** tabs (`_check.html`) today show details only when the
      integrity check found a problem; when it passes the recruiter sees just "This check ran and found nothing".
      Always show the underlying data so the recruiter can see what the candidate has done:
      - **Timeline:** the candidate's dated roles and education in order (title, employer, start–end, length, gaps),
        with any finding highlighted on it, from the parsed roles / `match_data` roles.
      - **Skill history:** for each job skill, how long and how recently the candidate used it and in which roles
        (the months-with-recency already computed in `match_data`), with any finding highlighted.
      Masked data only where the page already shows masked data; no new AI call. Raised by the owner, 2026-12-23.
      New behaviour: goes through build-feature.
- [x] **Overlapping jobs must not trigger anything.** Done in specs/013 (2026-12-23). Today the timeline check (`app/screening/timeline.py:174`,
      `find_issues`) flags two "full-time" roles that overlap by more than one month, and because `timeline` is a
      factual check, one such finding **rejects the application automatically**. A role is treated as part-time only
      if its line says contract, freelance, consultant, part-time and similar, so a contractor who lists two
      concurrent engagements without those words is rejected. The owner's rule: overlapping roles are normal (contract
      work, several engagements at once) and should not raise a finding at all, and certainly not reject. This applies to every job, system-wide, not as a
      per-job setting. Seen on a Salesforce Developer candidate with 8 of 11 required skills matched who was rejected
      only for two overlapping full-time roles. On
      2026-12-23 the demo database had 21 overlap findings on 7 applications, and all 7 were rejected by screening.
      Change: drop the overlap rule from the factual checks (decide whether it disappears entirely or only appears as
      neutral information on the always-visible Timeline, see the candidate page item above); keep title regressions
      and jumps as they are unless the owner says otherwise; re-score every job (not only the one where this was seen) so the affected
      automatic rejections are withdrawn; update `app/screening/CLAUDE.md`, the screening tests and the screening eval set. Raised by the owner,
      2026-12-23. Behaviour change: goes through build-feature.
- [x] **Overlapping skills in a job's skill list are counted twice.** Done in specs/013 (2026-12-23). Seen on the new Salesforce Developer job (job 8,
      made with Fill the form): the required list has the umbrella skill **salesforce**, whose library components
      already include salesforce flow, apex, lightning web components, soql, administration and access management,
      and also **salesforce apex** and **salesforce flow** as separate required skills. One Apex line in a resume
      therefore earns credit twice (under "salesforce" and under "salesforce apex"), the 50 required-skill points are
      split across overlapping items, and the list looks repetitive to a recruiter. Several other job-made composites
      also repeat "salesforce administration" as a component. Fix at gate 1 (`skill_library.normalize_fields`, and
      the autofill prompt in `app/job_autofill.py`): detect when one listed skill is a component, alias or near-duplicate
      of another listed skill (apex vs salesforce apex), and either merge them or drop the umbrella, telling the
      recruiter under "Skills as matched" what was merged and letting them undo it. Also decide whether a component
      matched for an umbrella skill can count again for a separately listed skill.
      **Owner's rule on what a component is:** components are the smallest units and are not broken down further.
      Salesforce is a composite whose components are skills such as Salesforce Apex, Salesforce Flow and Lightning
      Web Components. Salesforce Apex is itself a component: triggers, classes, batch Apex, SOQL and governor limits
      are concepts inside it, not components of it. Today gate 1 turns every unknown skill into a new composite with
      5-6 made-up "components" (see salesforce apex, salesforce flow, leankor, gantt charting above), so a skill that
      should be a single unit gets decomposed into concepts and can be matched "through components" from them.
      Change the library model and the gate-1 prompt so a skill is either a composite (made of component skills) or an
      atomic component skill, never decomposed into concepts; concepts may still help Claude recognise the skill as
      evidence, but are not scored as components. Revisit the existing job-made composites (`source=job`) on
      `/recruiter/skills` against this rule.
      **No skill-inside-skill chains.** Today a component can itself be a library skill with its own components, so the
      tree can go skill → skill → skill (for example salesforce → salesforce flow → flow design …, and cloud → gcp →
      bigquery). On 2026-12-23 the library had 122 skills and 16 components that are themselves composites. Rule:
      exactly two levels, composite → indivisible component skills (Salesforce administration, Salesforce Flow and
      Salesforce Apex are each one indivisible unit). Gate 1, the library edit and merge screens and the seed build
      (`tools/build_skill_seed.py`) must enforce it, refuse cycles, and the existing nested entries need a one-time
      clean-up the owner reviews. Raised by the owner, 2026-12-23.
      Behaviour change: goes through build-feature.
