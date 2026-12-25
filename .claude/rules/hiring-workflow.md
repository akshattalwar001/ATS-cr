---
paths:
  - "app/main.py"
  - "app/templates/**"
---

# Hiring workflow

This is how the product is used end to end. Each step names the code that implements it.

1. **Recruiter creates a job** at `/recruiter/jobs/new` (`POST /recruiter/jobs/save`). The job holds everything scoring needs: title, description, required, nice-to-have and knockout skills, minimum years, education level, shortlist and reject thresholds, the `use_llm` toggle, and the AI interview difficulty. Only jobs with `is_open` set receive applications.
   - **Autofill (optional, New job only):** the recruiter pastes a posting or notes and clicks **Fill the form** (`POST /recruiter/jobs/autofill`). Claude fills only the empty fields (title, location, description, skill lists, must-have keywords, minimum years, education). It never sets thresholds, toggles or interview difficulty, never saves, and the pasted text is never stored or traced. See `app/job_autofill.py` below.
   - **Skill normalisation (gate 1, specs/012):** Fill the form, Save and Re-score map the job's skills to the shared skill library (`/recruiter/skills`): composite skills with alternative names and components. The form shows them under "Skills as matched".
2. **Resumes arrive in one of three ways.** All feed the same pipeline (`pipeline.process_application`):
   - **Careers form:** the candidate applies directly to a job (`POST /jobs/{id}/apply`; consent required; deduplicated by candidate and job).
   - **Hiring mailbox:** the recruiter clicks **Fetch email resumes** on the dashboard, which opens a panel (specs/009). In it they pick one open job, or "All open jobs", and how many new applicants to bring in (1–100, default 10), then **Start fetch** (`POST /recruiter/fetch-email`, form `job`, `limit`). The command line `python -m app.email_intake poll` still fetches for all open jobs with no limit. Each email is filed under one of the **open jobs** by `app/job_match.py`, which compares the email **subject** with each job **title**:
     - Generic words are ignored ("job", "role", "application", "resume", "cv", "senior", "junior", "sr", "jr" and similar).
     - **Close matching:** short forms ("ML" = "machine learning", "engg" = "engineer", "dev" = "developer"), joined or split words ("fullstack" = "full stack") and one-letter typos in words of 5+ letters count. Fixed rules, no AI.
     - Jobs are ranked by how many title terms the subject covers (a phrase and its short form are one term), then terms covered exactly, then the oldest job. One term is enough.
     - With nothing in common the email is `no_job_match` and stays unread for a person. The resume text is never used to choose the job.
     - Subjects are matched **before** anything is downloaded. For a one-job fetch, emails for other jobs are `other_job`: not downloaded, not marked read.
     - The fetch reads unread mail newest first, a page at a time, until the count of new applications is met or 500 emails have been read. In-scope emails it read but did not handle are `left_at_limit` and stay unread.
     - The run page lists the emails for the chosen job (close matches marked "close match"), and the summary line names the job, the limit and how many emails were left unread and why.
   - **Recruiter upload (specs/010):** **Upload resumes** on the dashboard (pick an open job) or on an open job's page (job fixed). The recruiter picks a folder (sub-folders included) or files: PDF, DOCX, TXT or JPEG, at most 5 MB each and 200 per upload (hidden/system files skipped), and ticks a confirmation that they may process them (`POST /recruiter/upload-resumes`). JPEG text is read by local OCR. Each file is `new`, `duplicate`, `no_email` (skipped: every resume needs an email), `unsupported`, `too_large` or `error`; the run page lists every file. See `app/bulk_upload.py` below.
3. **Skill matching and scoring** run in the background against that job's settings (skills matched by meaning with verified quotes, relevant experience with recency, outcomes, profile signals) and store a machine suggestion (`auto_status`: shortlist, review or reject). **Integrity screening** runs right after it (see below). A serious finding rejects the application automatically, but only when the job's **Reject automatically** setting is on (off by default, specs/016); every other finding is a note for a person. **Automatic shortlisting** then runs: a clean application at or above the job's shortlist threshold is shortlisted by the system.
4. **Recruiter decides** on the candidate page `/recruiter/applications/{id}` (`POST .../decide`), which sets the human `status`.
5. **AI interview (optional):** on a candidate's page the recruiter clicks **Set up** to create an interview, then **Send invitation** (on the candidate page or the interview report). The candidate gets a private link `/interview/{token}`, agrees to a notice, and answers questions. The recruiter reads the report at `/recruiter/interviews/{id}`.
6. **Audit:** every scoring run, screening run, decision, rejection notice, finding check, resume view, fetch, invitation and deletion is written to `AuditLog`, shown at `/recruiter/audit`.
7. **Quality:** `/recruiter/quality` shows how often recruiters confirm or overturn automatic shortlists and screening rejections, and how often each AI step fails, is rate-limited or is slow (from `AICall`). Counts and rates only.
