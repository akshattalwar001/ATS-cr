# ATS (Applicant Tracking System)

A small hiring app built with FastAPI. It has a public careers page where people apply to jobs, and a private recruiter area where you review candidates. Each resume is scored automatically against the job, and an AI writes a short review of every candidate. Recruiters can also set up a written AI interview for a candidate.

## What you need first

1. Python 3.12 installed on your computer. Other versions are refused.
2. A terminal (PowerShell on Windows, or Terminal on Mac and Linux).
3. Optional: an Anthropic (Claude) API key if you want the AI features (AI review, job form autofill, AI notes and AI interviews). You can skip this and rule scoring still works.

## Setup steps

Do these once when you first set up the project.

### 1. Open the project folder

Open your terminal and go into the project folder:

```
cd C:\Code\ATS-cr
```

### 2. Create a virtual environment

This keeps the project's packages separate from the rest of your computer.

```
python -m venv .venv
```

### 3. Turn on the virtual environment

On Windows (PowerShell):

```
.venv\Scripts\Activate.ps1
```

On Mac or Linux:

```
source .venv/bin/activate
```

You will know it worked when you see `(.venv)` at the start of your terminal line.

### 4. Install the packages

```
pip install -r requirements-dev.txt
```

Every package has a fixed version. On the live system use `requirements.txt` instead, which leaves out the test tools.

### 5. Set up your settings file

Copy the example file to make your own settings file:

```
copy .env.example .env
```

On Mac or Linux use `cp .env.example .env` instead.

Now open the new `.env` file in a text editor. Every line is optional. The most useful one is the Anthropic key for the AI features. If you have a key, paste it in like this:

```
ANTHROPIC_API_KEY=your-key-goes-here
```

If you do not have a key, just leave it blank. The app will still run, it just skips the AI review text, autofill and AI notes, and AI interviews cannot be set up.

### 6. Create the database

```
python -m app.db_update
```

Run it once before the first start. See "Updating the database" for later updates.

### 7. Add some demo data (optional but recommended)

This creates 3 example jobs and about 45 fake candidates so you have something to look at right away:

```
python seed.py
```

It deletes any existing jobs and candidates first. Recruiter logins and the audit trail are kept. If there is no login yet, it creates recruiter@example.com with a random password and prints it once, so note it down.

If you would rather start empty and make your own login instead, skip this step and run:

```
python create_recruiter.py you@yourcompany.com
```

It will ask you to type a password (at least 8 characters).

## Running the app

Start the server:

```
uvicorn app.main:app --reload
```

The `--reload` part makes the app restart automatically whenever you change the code, which is handy while developing.

Now open your web browser and go to:

```
http://127.0.0.1:8000
```

- The home page is the public careers page where people apply.
- To get into the recruiter area, go to `http://127.0.0.1:8000/recruiter` and sign in with the login from the setup steps.

To stop the server, press `Ctrl + C` in the terminal.

## How to use it

1. Sign in as a recruiter.
2. Create a job, or open one of the demo jobs.
3. As people apply, their resumes are scored and sorted for you.
4. Click any candidate to see their score, a breakdown of how it was calculated, and the AI review.
5. Decide to shortlist, hold, or reject each person. Your decision is saved and logged.
6. Optionally set up an AI interview for a candidate. See the next section.

## AI interviews

A recruiter can set up a written AI interview, send the candidate a private link, and read a report afterwards.

1. Open a candidate and click **Set up** in the AI interview card, or go to **AI interviews** in the top menu and choose **New interview**.
2. Pick the ATS job (it is filled in for you when you start from a candidate). Every interview needs a job, because the questions come from that job's posting.
3. Choose the company name and number of questions. Difficulty (easy, medium or hard) is set on the job, under **AI interview** in the job form, so every candidate for a role gets the same level. If the candidate has a resume, **Personalise questions from the resume** is ticked by default.
4. Shortlist the candidate, then click **Send invitation** on the interview page. The candidate gets an email with their private link and the notice about how their information is used. You can also copy the link and send it yourself.
5. The candidate opens the link, reads a short notice about how their information is used, ticks the agreement box, and answers one question at a time. They never see scores or feedback.
6. Read the per-question feedback and the overall report on the interview page.

How the questions are made:

- **What is tested** comes from the job posting: its title, description, and required and nice-to-have skills. Each question is assigned one skill from the posting in a fixed order, so every candidate for a job is asked about the same skills.
- **The scenario** comes from the candidate's resume when personalisation is on. The question is framed around a project or decision they describe.
- **No web research.** The interview uses only data from the ATS. Nothing is looked up online.
- **Privacy.** Name, email and phone number are removed first, and sections such as hobbies, volunteering and languages are dropped. At most six short job-relevant lines reach the question-writing AI. Grading never sees the resume. The report shows exactly which lines were used.
- **Agreement.** The interview cannot start until the candidate ticks the agreement box. The notice text and the time they agreed are saved and shown in the report. The notice wording in `app/interview/notice.py` is a draft: have the person responsible for data protection review it before real candidates use it.
- **Scoring.** The AI marks a checklist of points for each answer, and the score and verdict are worked out by the app from that checklist. A person makes every hiring decision.

Voice is optional. To let candidates hear questions and dictate answers, run the speech server in a second terminal (it needs an NVIDIA GPU):

```
python ai_interview/mock_interviewer/model_server.py
```

The voice buttons appear on the interview page only when that server is running.

The AI interview uses `ANTHROPIC_API_KEY` (Claude).

### Invitation emails

**Send invitation** only works for a shortlisted candidate whose interview has not started, and it sends one email to the address on their application. Sending is **off by default**: the email is saved as a text file in the `outbox` folder so you can read exactly what would be sent. The outbox is kept out of version control because it contains candidate email addresses.

To send real email:

1. Ask your IT admin to add the delegated Microsoft Graph permission `Mail.Send` to the app registration.
2. In `.env`, set `GRAPH_AUTH_MODE=delegated` and add `Mail.Send` to `GRAPH_SCOPES`.
3. Sign in once as the account the emails should come from (it will be the sender):

```
python -m app.email_intake login
```

4. Set `INVITE_SEND=1` and `PUBLIC_BASE_URL` (the address candidates use to reach this app) in `.env`.

To check that sending works without involving a candidate, send yourself a test message:

```
python -m app.email_intake send-test you@yourcompany.com
```

## Resume integrity screening

After a resume is scored, the app checks it for problems that can be shown as facts.

**Serious findings:**

- more years of experience with a tool than the tool has existed;
- text hidden in the file (white, tiny or off-page) that a person cannot see;
- wording nearly identical to another person's application;
- one email address used under different names.

**Notes to check**, which never reject anyone: job titles that go backwards or jump far, more total years than the dates cover, and a phone number shared by different people.

Each job has a **Reject automatically** box on the job form. It is off unless you tick it, and then every finding is only shown to you and you decide. When it is on, an application with a serious finding is **rejected automatically**. Nothing is emailed yet. The rejection appears on the dashboard under "automated rejections awaiting confirmation". A recruiter opens the candidate, reads the findings under "Items to verify", and then either **confirms** (the candidate is emailed a notice that says automated screening was used and how to ask for review) or **overturns** it (the application goes back to undecided, on hold or shortlisted, and screening will not reject it again).

An AI plausibility review may add notes about claims worth asking about. These are prompts for a person and never reject anyone. Documents with almost no readable text are never rejected automatically, unless they contain hidden text.

## Automatic shortlisting and the Shortlisted tab

When a resume is scored at or above the job's shortlist threshold, no required knockout is missed, it has enough text, and resume screening found nothing to verify, the system shortlists the candidate for you. Nothing is emailed to the candidate.

- The **Shortlisted** tab (left menu) lists everyone shortlisted across all jobs, marked **System** or **Person**. Filter by job, or show only system shortlists you have not confirmed yet.
- Open an automatic shortlist to **Confirm** it (the system will then never change it) or **Overturn** it (set it to undecided, on hold or rejected; the system will not shortlist that candidate again).
- Turn it off per job with the **Shortlist automatically** box on the job form.
- If a re-score shows a system shortlist no longer qualifies (for example you raised the threshold), it goes back to undecided unless you confirmed it. Candidates scored before this feature are shortlisted when you click **Re-score all** on their job.

## Settings you can change

All of these go in your `.env` file. They are all optional.

- `ANTHROPIC_API_KEY`: turns on every AI feature (Claude): the AI review, job form autofill, AI notes, the optional "Add Claude scoring" toggle on a job, and AI interviews. Without it those are skipped.
- `ATS_CLAUDE_FAST_MODEL` and `ATS_CLAUDE_STRONG_MODEL`: which Claude models to use. Defaults to `claude-haiku-5-5` for quick steps and `claude-sonnet-5-6` for interview questions and grading. `ATS_MODEL_<STEP>` overrides one step (for example `ATS_MODEL_REVIEW`).
- `ATS_RESUME_ON_STARTUP`: set to `0` to stop unfinished application processing from resuming automatically when the app starts. Recruiters can still click "Resume processing" on the candidate page.
- `SECRET_KEY`: a random string used to keep login sessions secure. At least 32 random characters. When `PUBLIC_BASE_URL` is a real address the app will not start without one; on your own computer a random one is made for you in `.session_key`.
- `ATS_DEMO_MODE`: `1` shows a "Reset to demo data" button that deletes all jobs and candidates. Never set it where real candidates are stored.
- `COMPANY_NAME`: the name shown around the site. Defaults to `Cloud Reboot`.
- `DATABASE_URL`: where data is stored. Defaults to a local file called `ats.db`.
- `UPLOAD_DIR`: the folder where uploaded resumes are saved. Defaults to `uploads`.
- `ADMIN_EMAIL` and `ADMIN_PASSWORD`: if you set both, a recruiter login is created automatically when the app starts.
- `MODEL_SERVER_URL`: where the optional speech server runs. Defaults to `http://127.0.0.1:8001`.
- `INVITE_SEND`: set to `1` to really email candidates (interview invitations and rejection notices). Without it they are saved to the `outbox` folder.
- `PUBLIC_BASE_URL`: the address candidates use to reach this app, used in the emailed link.
- `OUTBOX_DIR`: where dry-run invitations are saved. Defaults to `outbox`.
- `GRAPH_AUTH_MODE`, `GRAPH_TENANT_ID`, `GRAPH_CLIENT_ID`, `GRAPH_CLIENT_SECRET`, `INTAKE_MAILBOX`: turn on email intake from a hiring mailbox. See the "Email intake" section below.

## Updating the database

The app never changes its database by itself. After getting new code it may refuse to start and ask you to update.

1. Stop the app.
2. Install the packages again: `pip install -r requirements-dev.txt`.
3. Optional: `python -m app.db_update trial` runs the update on a temporary copy and reports table names and row counts only.
4. Run `python -m app.db_update`. For a SQLite database it first saves a copy beside it, such as
   `ats.backup-20261225-101500.db`, and prints its name.
5. Start the app.

`python -m app.db_update check` only says whether an update is waiting.

On PostgreSQL no copy is made for you: back the database up first (for example with `pg_dump`).

### Undoing an update

There is no reverse step. Undo by restoring the backup:

1. Stop the app.
2. Rename `ats.db` to something else and delete `ats.db-wal` and `ats.db-shm` if they are there.
3. Copy the backup file to `ats.db`.
4. Go back to the earlier version of the code, then start the app.

**Anything added after the backup was made is lost.** Backups hold personal data: keep them out of Git (the
`.db` ending is already ignored) and delete them when you no longer need them.

If a step fails, the command says which one and why, and the database stays as it was after the last good step.

## Changing packages

Edit `requirements.in` (the app) or `requirements-dev.in` (tests), then regenerate both lists with
[uv](https://docs.astral.sh/uv/):

```
uv pip compile requirements.in --universal --python-version 3.12 -o requirements.txt
uv pip compile requirements-dev.in --universal --python-version 3.12 -c requirements.txt -o requirements-dev.txt
```

## Email intake (resumes sent to a mailbox)

The app can automatically pull resumes out of a hiring mailbox (for example
`hiring@cloudrebootinc.com`) and turn each email into a scored application, the
same as a web application. It reads the mailbox through the Microsoft Graph API.

### What you need from your IT admin

Ask your Microsoft 365 admin for an **app registration** in Entra (Azure AD) and:

- The **Tenant ID** and **Client ID** of that app.
- A **client secret value** (the long string, not the Secret ID / GUID).
- The **Mail.Read** permission as an **application** permission, with admin consent granted.
- An **Application Access Policy** that limits the app to only the hiring mailbox.

### Settings to add to `.env`

```
GRAPH_AUTH_MODE=app
GRAPH_TENANT_ID=your-tenant-id
GRAPH_CLIENT_ID=your-client-id
GRAPH_CLIENT_SECRET=your-client-secret-value
INTAKE_MAILBOX=hiring@cloudrebootinc.com
```

### Commands

Pull unread resumes from the mailbox into the ATS:

```
python -m app.email_intake poll
```

Each email prints one result line:

- `ingested` — resume pulled in and scored.
- `no_resume` — the email had no PDF, DOCX or TXT attachment.
- `no_job_match` — the subject did not match any open job title.
- `duplicate` — this person already applied to this job.
- `already_seen` — this exact email was already processed.

If you ever switch to the user sign-in method instead of app-only, set
`GRAPH_AUTH_MODE=delegated` and sign in once before polling:

```
python -m app.email_intake login
```

### If the hiring address is a Microsoft 365 Group, not a mailbox

Graph returns `403 ErrorGroupIsUsedInNonGroupURI` if `INTAKE_MAILBOX` points at a
Microsoft 365 Group instead of a real user/shared mailbox — Groups store mail as
conversations/threads/posts, not as messages in a mailbox. Set:

```
GRAPH_MAILBOX_TYPE=group
GRAPH_SCOPES=Group.Read.All
```

and have your admin add/consent the `Group.Read.All` delegated permission on the
app registration (same place as the Mail permissions). Group posts have no
read/unread flag in Graph, so this mode can't mark things read — repeated polling
instead relies on the existing message-id dedup, so already-ingested posts are
safely skipped every run.

### How email maps to a job

The app matches an email to an **open job** by comparing the email subject to the
job titles. So applicants should put the role in the subject, e.g.
`Application – Backend Engineer`. If nothing matches, the email is left unread
for a person to handle.

## Running the tests

To check that everything still works after a change:

```
pytest
```

The AI interview tests stub out the AI, so they run offline and need no API keys:

```
pytest tests/test_interview.py tests/test_candidate_context.py tests/test_invite.py
```

The email intake tests run fully offline (no mailbox needed):

```
pytest tests/test_email_intake.py
```

### On PostgreSQL

The live system uses PostgreSQL. To run all the tests against it, start Docker Desktop and run:

```
python tools/test_postgres.py
```

It starts a throwaway PostgreSQL with made-up data, runs the tests, restarts and stops the database to check that
the app recovers, and removes it. It takes about ten minutes.

## Where your data lives

- Candidate info, scores, and AI reviews are stored in a file called `ats.db`.
- Uploaded resume files are stored in the `uploads` folder.

Both of these are kept out of version control on purpose because they contain personal information. Do not commit them.

## Good to know

- Opening a candidate's page does not call the AI. The review is saved in the database, so viewing it again is free.
- The AI review only runs when a candidate is scored, which happens when they apply or when you use "Re-score all" on a job.
