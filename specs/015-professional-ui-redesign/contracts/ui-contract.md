# UI Contract

What must still be on each page after the redesign (FR-019, FR-020). Form targets, methods and field names stay exactly as they are.

## Every workspace page

Links to Jobs, Shortlisted, AI interviews, Skill library, Audit log, Quality and Careers site; the signed-in user; Sign out; a "Skip to content" link (new).

## Pages

| Page | Must keep |
|---|---|
| Dashboard `/recruiter` | New job; fetch panel (`job`, `limit`) and its errors; upload panel (job, files, folder, confirmation) and its errors; search and results; applicants, to review, reject queue, shortlisted (and unconfirmed), open roles; Quality link; screening rejections awaiting confirmation; job table with status, counts and scoring type; demo reset with typed RESET; AI key note |
| Job candidates `/recruiter/jobs/{id}` | Upload, Re-score all, Edit job; threshold notice; status tabs with counts; both sorts, score range, skills dropdown, any/all, Apply, Clear filters; "Showing x of y" and hidden count; per row: name, score with thresholds, years, skills matched, picked skills with inferred marked, suggestion, decision; past applicants who fit |
| Job form | Every field and hint; Fill the form with spinner and AI marks; skills as matched |
| Candidate `/recruiter/applications/{id}` | Contact line; close-match and uploaded-by notes; processing strip and Resume processing; automatic shortlist and rejection notices in every state with Confirm, Overturn (status and reason) and Resend notice; all tabs with open counts; decision form (`notes`, `status`); integrity summary; full score breakdown with quotes; AI review; withdraw consent; delete data |
| Timeline, Skill history, checks | Everything specs/014 lists, and "Mark checked" with a note |
| Shortlisted | Source label, job filter and "system, not yet confirmed" filter |
| Screening, runs, skills, clean-up, audit, quality | All current columns, filters, forms and live updates |
| Interview list, new, report | All current actions, grades, evidence, invitation link and retry |
| Careers home, job, apply | Automated-screening text, open roles, form fields, consent, "other roles" choice, success and duplicate messages |
| Interview room | Notice and consent, steps, recording, typing, waiting, retry and finished states |

## Locked wording

The careers automated-screening paragraph, the application consent texts and the interview notice are compared word for word with the version before this feature.

## Hooks used by scripts and tests

Kept as they are: `#pl-strip` and its `data-*`, `.pl-reason`, `.fetch-panel`, `.skill-dd`, `.n` for candidate names, and every `id` or class read by `pipeline.js` or an inline script.

## Sizes

At 375, 768, 1024 and 1440 pixels the page itself never scrolls sideways. At 1440 by 900, the candidate list shows at least 7 candidates, and the candidate page shows the key facts and the full decision panel.
