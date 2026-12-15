# Contract: Recruiter Routes and Pages

All routes need a recruiter login (`current_user`). Each action writes an `audit()` entry and
redirects with HTTP 303.

## New routes

| Method and path | Form fields | Effect | Audit action | Errors |
|---|---|---|---|---|
| `POST /recruiter/findings/{finding_id}/check` | `note` (optional) | sets `state="checked"`, `note`, `checked_by`, `checked_at`; redirects to the candidate page | `finding_checked` (detail: kind) | 404 if no such finding |
| `POST /recruiter/applications/{app_id}/screening/confirm` | none | requires `rejection_state="awaiting_confirmation"`. Sets `confirmed` and the reviewer fields, then delivers the notice and stores `notice_sent_at` and `notice_mode`. Redirects with `?notice=sent\|dry_run\|failed`. | `screening_confirmed`, then `rejection_notice` (detail: mode) | 404; 409 if not awaiting confirmation |
| `POST /recruiter/applications/{app_id}/screening/overturn` | `status` (one of `new`, `hold`, `shortlisted`; default `new`), `note` (optional) | requires `awaiting_confirmation` or `confirmed`. Sets `overturned`, the reviewer fields, `screening_locked=true`, `status`, `decision_source="recruiter"`, `decided_by_human=true`. | `screening_overturned` (detail: new status) | 404; 409 if not an automated rejection; 400 for a bad status |
| `POST /recruiter/applications/{app_id}/screening/resend-notice` | none | only when `rejection_state="confirmed"` and `notice_mode="failed"`; delivers the notice again | `rejection_notice` | 404; 409 otherwise |
| `GET /recruiter/screening` | none | page listing applications with `rejection_state="awaiting_confirmation"`, newest first, with job, candidate, finding count and kinds | `screening_queue_viewed` | none |

## Changed routes

- **`POST /recruiter/applications/{app_id}/decide`:** also sets `decision_source="recruiter"`. If
  the application is `awaiting_confirmation` and the chosen status is not `rejected`, it behaves as
  an overturn (sets `screening_locked` and `rejection_state="overturned"`).
- **`GET /recruiter/applications/{app_id}`:**
  - Shows an **"Items to verify"** panel listing every finding: kind label, summary, evidence and
    state, a "Mark checked" form with a note field, and a link to the related application when
    there is one.
  - Shows "Nothing needs verifying" when there are no findings.
  - Shows "Plausibility review unavailable" when `screening_status="partial"`.
  - Shows document details (`doc_meta`) as plain information.
  - When `decision_source="screening"`, a banner says the candidate was rejected automatically by
    screening, gives the rejection state, and offers Confirm and Overturn forms while awaiting
    confirmation.
  - Viewing writes the audit entry `findings_viewed` (FR-013).
- **`GET /recruiter`** (dashboard): shows "N automated rejections awaiting confirmation" linking to
  `/recruiter/screening`, only when N > 0.
- **`GET /`** (careers) and the apply form: the wording change from research R10.

## Candidate-facing guarantees

No candidate route shows findings, screening state or `doc_meta` (FR-015). The careers form,
job pages and interview pages are unchanged apart from the R10 wording.

## Rejection notice email

| Field | Value |
|---|---|
| To | `candidate.email` (no notice if empty: `notice_mode="failed"`, detail "no email address") |
| Subject | `Your application for {job.title}` |
| Body | the decision; that it was made with automated screening and reviewed by a person; how to ask for a further review (reply to this email); no findings, scores or resume text |
| Delivery | `app/mailer.deliver()`: Graph `send_mail` when `INVITE_SEND=1`, otherwise a file in `outbox/` |
