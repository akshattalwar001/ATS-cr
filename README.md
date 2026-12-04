cl# ATS (Applicant Tracking System)

A small hiring app built with FastAPI. It has a public careers page where people apply to jobs, and a private recruiter area where you review candidates. Each resume is scored automatically against the job, and an AI writes a short review of every candidate.

## What you need first

1. Python 3.11 or newer installed on your computer.
2. A terminal (PowerShell on Windows, or Terminal on Mac and Linux).
3. Optional: a Groq API key if you want the AI review feature. You can skip this and everything else still works.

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
pip install -r requirements.txt
```

### 5. Set up your settings file

Copy the example file to make your own settings file:

```
copy .env.example .env
```

On Mac or Linux use `cp .env.example .env` instead.

Now open the new `.env` file in a text editor. Every line is optional. The most useful one is the Groq key for AI reviews. If you have a key, paste it in like this:

```
GROQ_API_KEY=your-key-goes-here
```

If you do not have a key, just leave it blank. The app will still run, it just skips the AI review text.

### 6. Add some demo data (optional but recommended)

This creates 3 example jobs and about 45 fake candidates so you have something to look at right away:

```
python seed.py
```

It also creates a recruiter login for you:

- Email: recruiter@example.com
- Password: recruiter123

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

## Settings you can change

All of these go in your `.env` file. They are all optional.

- `GROQ_API_KEY`: turns on the AI review. Without it, reviews are skipped.
- `ATS_GROQ_MODEL`: which Groq model to use. Defaults to `openai/gpt-oss-120b`.
- `ANTHROPIC_API_KEY`: turns on the optional "Add Claude scoring" toggle on a job.
- `SECRET_KEY`: a random string used to keep login sessions secure. Set a real one before going live.
- `COMPANY_NAME`: the name shown around the site. Defaults to `Cloud Reboot`.
- `DATABASE_URL`: where data is stored. Defaults to a local file called `ats.db`.
- `UPLOAD_DIR`: the folder where uploaded resumes are saved. Defaults to `uploads`.
- `ADMIN_EMAIL` and `ADMIN_PASSWORD`: if you set both, a recruiter login is created automatically when the app starts.
- `GRAPH_AUTH_MODE`, `GRAPH_TENANT_ID`, `GRAPH_CLIENT_ID`, `GRAPH_CLIENT_SECRET`, `INTAKE_MAILBOX`: turn on email intake from a hiring mailbox. See the "Email intake" section below.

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

The email intake tests run fully offline (no mailbox needed):

```
pytest tests/test_email_intake.py
```

## Where your data lives

- Candidate info, scores, and AI reviews are stored in a file called `ats.db`.
- Uploaded resume files are stored in the `uploads` folder.

Both of these are kept out of version control on purpose because they contain personal information. Do not commit them.

## Good to know

- Opening a candidate's page does not call the AI. The review is saved in the database, so viewing it again is free.
- The AI review only runs when a candidate is scored, which happens when they apply or when you use "Re-score all" on a job.
