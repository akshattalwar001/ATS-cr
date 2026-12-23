# Contract: Screens and Audit

## Job form
- Field `auto_reject` (checkbox) on `POST /recruiter/jobs/save` and `POST /recruiter/jobs/autofill`; absent means off. Autofill returns it unchanged.
- Text: "**Reject automatically** Resumes with a serious finding (hidden text, a near-copy of another person's application, one email under different names, or more years with a tool than it has existed) are rejected for you. You can confirm or overturn each one. When this is off, you decide."

## Candidate page
- Every code-found finding shows "Serious" or "Note to check". A note says "This never rejects a candidate."
- Undecided application with a serious finding: "**A person needs to decide.**" with links to the checks.
- Rejection banner: links only to checks holding a serious finding.

## Waiting list
- Counts and names serious findings only.

## Audit actions
| Action | Actor | Detail |
|---|---|---|
| `screening_rejected` | screening | serious kinds and their summaries only |
| `screening_rejection_withdrawn` | screening | `no serious findings remain`, `automatic rejection is off for this job` or `rule change: only notes to check` |
| `job_auto_reject_changed` | recruiter | `<title>: on` or `<title>: off` |
| `auto_reject_correction` | system | `<n> rejections withdrawn` (once) |
