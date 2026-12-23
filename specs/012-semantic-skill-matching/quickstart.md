# Quickstart: validating semantic composite-skill matching

1. **Offline tests**: `pytest`. New tests cover quote verification, scoring from stored matches (weights, half
   credit, recency, outcomes, deduction, fallback rescaling), gate 1 normalisation (library hit, new composite, AI
   failure), the matching node in the processing graph and resume after it, the consent checkbox, past applicants,
   the library page, and the overview rendering.
2. **Seed**: `python tools/build_skill_seed.py` (network, ESCO API) regenerates `app/data/skill_seed.json`; the
   committed file is used otherwise. Start the app on an empty database: the library holds the seed.
3. **Owner's example**: job requiring Salesforce; resume with only Salesforce Flow and Salesforce Access project
   lines. Overview shows Salesforce "Through components" with both quotes; required points include it.
4. **Relevant experience**: resume with 6 years support and 2 recent years data engineering, job needing 3 years
   of data skills: relevant experience about 2 years, roles counted and not counted shown.
5. **Fallback**: unset the key, process a resume: score present, "keyword matching" note shown.
6. **Past applicants**: two earlier applicants, one with the consent box ticked: only that one appears on a new
   matching job's page.
7. **Evals** (paid): `python -m evals run skill_matching --estimate-only`, then the run; compare recall with keyword
   matching, check invented matches 0, stability ≥ 95%, fairness ≥ 95% within 2 points.
8. **Go-live**: start the app once with `ATS_RESUME_ON_STARTUP=1` on a database with open jobs: one
   `matching_rollout_rescore` audit row, open jobs re-scored, a second start does nothing.
