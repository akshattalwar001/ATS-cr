# Contract: pages and routes

## Careers form `/jobs/{id}` and `POST /jobs/{id}/apply` (changed)

- New optional, unticked checkbox `consider_other_roles` ("Also consider me for other roles at {company}"),
  separate from the required consent. Stored on the candidate with the time; a later application updates it.

## Job form (changed)

- After Fill the form and on Edit: a "Skills as matched" panel lists each required, nice-to-have and must-have
  skill as its composite with its components; new (unreviewed) composites are marked "new"; a link edits them in
  the library. Fill the form runs gate 1 after extraction. `POST /recruiter/jobs/save` runs gate 1 before storing.

## `GET /recruiter/skills` (new), `POST /recruiter/skills/{key}`, `POST /recruiter/skills/merge`,
## `POST /recruiter/skills/{key}/remove` (new)

- Login required. Search and "new, not reviewed" filter. Edit display name, alternative names, components;
  saving marks it reviewed. Merge and remove as in data-model.md. All audited.

## Job page `/recruiter/jobs/{id}` (changed)

- "Past applicants who fit": up to 20 applications to other jobs, candidates with `consider_other_roles`, ranked
  by matched required composites, each with the matched skills and a link to their application.

## Candidate overview (changed `application/_overview.html`)

- Score parts with maxima 50/10/20/10/10 and the deduction, adding up to the score.
- "Skills": each job skill with its match type (Direct, Through components: <component>, Inferred, Not found),
  quotes, inferred-from lines, half credit marked for inferred.
- "Relevant experience": per required skill the years, last used, recency weight; the roles counted and not
  counted, each with its reason quote.
- "Outcomes credited" and "Profile signals" with quotes, reasons and points.
- A note when keyword matching was used (fallback or scored before this feature).
