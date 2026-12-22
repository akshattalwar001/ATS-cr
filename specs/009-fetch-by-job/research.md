# Research: Fetch Email Resumes by Job (spec 009)

## R1. Where close matching lives

- **Decision**: A new pure module `app/job_match.py` with `match(subject, jobs) -> MatchResult | None` (job, kind `exact`/`close`, exact and close word counts). `email_intake.match_job()` becomes a thin wrapper that loads open jobs and calls it.
- **Rationale**: Pure functions are easy to test offline and give the same answer every time (FR-004c). The short-form list lives in one place (spec Assumptions).
- **Alternatives**:
  - *Keep it inside `email_intake.py`*: rejected because that file already mixes Graph orchestration and ingest.
  - *AI fallback (Groq)*: rejected in the spec, because the subject may contain the applicant's name and must not go to a third party.
  - *A fuzzy-matching library (rapidfuzz)*: rejected because it adds a dependency for about 20 lines of edit-distance code.

## R2. Close-matching rules

Both the subject and the job title go through the same normalisation:

1. Lowercase, split on `[a-z0-9#+]+` (today's regex).
2. Fold two-word phrases into one word: `machine learning→ml`, `artificial intelligence→ai`, `full stack→fullstack`, `front end→frontend`, `back end→backend`, `data science→datascience`. This handles both "words joined or split".
3. Map single short forms to one canonical word: `dev/devs/developers→developer`, `engg/eng/engr/engineers→engineer`, `mgr/mngr→manager`, `intern/internship(s)/interns→intern` (existing), `swe→software engineer`, `qa→quality assurance` etc. Kept in a dict `SHORT_FORMS`.
4. Drop stopwords: today's list plus `sr`, `jr`, `snr`, `jnr`.

Each word is counted as follows:
- **Exact word**: the raw word appears in the title's raw words. This is the same check as today, before folding.
- **Close word**: not exact, but its canonical form equals a title word's canonical form, or the Damerau-Levenshtein distance is 1 and both words have 5 or more letters.

**Ranking**: each job title becomes a list of terms, with phrases folded and short forms expanded. A title term is *covered* when a subject term equals it, or when it is a one-edit typo of it and both are 5 or more letters. It is covered *exactly* when one of its raw title words is also a raw subject word.

Jobs are sorted by terms covered, then exactly covered terms (both descending), then job id. A job needs at least 1 term covered.

**Kind**: `exact` when every covered term of the winner was covered exactly. Otherwise `close`.

**Why terms and not raw exact words first** (decided during implementation): ranking by raw exact words first sent "ML Engg" to "AI/ML Intern" (the exact word "ml") instead of "Machine Learning Engineer". It also sent "Machine learning intern" to the Engineer job, because "machine" and "learning" counted as two words. Counting terms fixes both.

The cost is that a few subjects matched exactly today move to a job that covers more of their terms. The user accepted this, and FR-004d was relaxed.

## R3. Reading deeper without downloading everything

- **Decision**:
  - Add `graph_client.iter_unread(max_items)`, a generator that yields normalised messages newest first, page by page (`$top=50`), stopping at `max_items`. `list_unread()` stays as is, for the CLI and existing callers.
  - `poll_mailbox` gets `job_id=None, limit=None, scan=None`. The web fetch passes `scan=500`. The CLI with no options passes nothing, which means today's `fetch_limit()` and no limit (FR-013).
- **Order inside poll for each message**:
  1. Already seen in the database: count it, skip it, and don't download.
  2. Match the subject.
  3. No match: `no_job_match`, left unread.
  4. Matched to another job (filtered fetch): count as `other_job`, left unread, no download (FR-006).
  5. In scope: download the attachments and ingest.
  6. Stop when `ingested == limit` (FR-008) or the generator is exhausted. If the 500 ceiling was reached and there may be more mail, set `ceiling_hit`.
- **Rationale**: Matching on subject before downloading avoids storing resumes for other jobs and saves Graph calls. Reading pages lazily means a fetch for 10 applicants usually reads one or two pages, not ten.
- **Group mode**: posts are read with `_list_group_posts(top)` and yielded from the sorted list. `scan` caps the threads read. The already-seen check above keeps repeat reads cheap.
- **Note on order**: today `no_resume` is checked before the job match, so an email with no attachment and an unmatched subject was marked read as `no_resume`. Now subject matching comes first, so that email is `no_job_match` and stays unread for a person. This agrees with the existing reason text, and the test suite pins it.

## R4. Progress page with a 500-email scan

- **Decision**: rows are added as in-scope messages are handled, not listed up front. Other-job emails, no-match emails and already-seen emails are counts on the run (`tally`), not rows.
  - The tally gains `other_job` and `left_at_limit`.
  - The run's `retrieve` gains `scanned` and `ceiling_hit`.
  - The progress total is `min(limit, in-scope found so far)` with the row count as a floor.
- **Rationale**: listing 500 "waiting" rows would bury the few that matter. The summary line covers the rest (FR-010).
- **Alternative**: list everything as today. Rejected because of noise at 500.

Today `no_job_match` emails are listed as rows. They are now counted in the summary instead. This applies to "All open jobs" too, for consistency.

## R5. The panel without a client framework

- **Decision**: a `<details class="fetch-panel">` whose `<summary>` looks like today's button, holding a small form:
  - a `<select name="job">` with "All open jobs" and the open jobs, defaulting to the first open job
  - an `<input type="number" name="limit" min=1 max=100 value=10>`
  - a **Start fetch** button

  It posts to the existing `POST /recruiter/fetch-email`. There is no JavaScript.
- **Validation**: the server checks the form (FR-012). On a bad request it redirects to `/recruiter?fetch_error=<reason>`, and the dashboard shows the reason in the panel, opened.
- **Alternative**: an HTML `<dialog>` with JS. Rejected because `<details>` needs no script and fits the server-rendered rule.

## R6. Recording the match on the application

- **Decision**: two new `Application` columns, `job_match` (`''`, `exact` or `close`) and `match_subject` (String 255). Both are set by email intake only, and each gets an `_ensure_schema` line.
  - The candidate page shows "Matched by close subject: <subject>" when `job_match == "close"`.
  - The `ingested` audit detail gains `match=exact|close`.
- **Privacy**: the subject is already stored in the `ingested` audit entry and is shown only to logged-in recruiters. It is never sent to any AI (Principle I is unaffected).

## R7. Audit

- `run_started` detail becomes `mailbox job=<id|all> limit=<n>` (FR-011).
- `email_fetched` detail gains `other_job`, `left_at_limit`, `scanned` and `ceiling_hit`.
