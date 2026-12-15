# Research: Resume Integrity Screening

Every item below resolves an open point from the spec or the plan's Technical Context.

Because one factual finding rejects a candidate automatically (Clarification Q2), each check is
tuned to keep false positives low (SC-008: at most 2% of genuine resumes rejected). Where a signal
is ambiguous, the check does not raise a finding.

## R1. Hidden-text detection in PDF and DOCX

- **Decision:**
  - **PDF:** inspect characters with pdfplumber. A character is hidden if any of these hold:
    - its fill colour is near white: grey ≥ 0.95, RGB all ≥ 0.95, or CMYK all ≤ 0.05;
    - its font size is under 2 pt;
    - it lies outside the page box.
  - **DOCX:** a run is hidden if any of these hold:
    - `font.hidden` is set;
    - its colour is `FFFFFF` (or every channel ≥ F2);
    - its size is under 2 pt.
  - A finding is raised only when the hidden text forms **at least 3 words**.
  - Visible text is extracted from only the non-hidden characters or runs and replaces today's
    extraction, so hidden keywords never reach `rule_score` (FR-005).
- **Rationale:**
  - The brief names white-on-white text and sub-2pt keyword dumps as the main manipulations.
  - pdfplumber already exposes `non_stroking_color`, `size` and the character box, so no new
    dependency (PyMuPDF or Tika) is needed.
  - The 3-word floor avoids flagging stray white bullets, spacers and template artefacts.
- **Alternatives considered:**
  - PyMuPDF: richer, but a new AGPL dependency.
  - Apache Tika: needs Java.
  - Flagging any hidden glyph: too many false positives from templates.
- **Limit:** text drawn over a same-coloured non-white background is not detected. That is
  accepted for v1.

## R2. File metadata

- **Decision:**
  - Record the authoring tool and creation date: PDF `Producer`/`Creator`/`CreationDate`, DOCX
    `core_properties.author`/`created`.
  - Store them as `Application.doc_meta`.
  - Show them as information only, never as a finding (FR-006).
- **Rationale:** the brief lists metadata as a signal, but common tools (Word, Canva, Google Docs)
  make it a poor basis for automatic rejection.
- **Alternatives considered:** flagging batches with an identical producer. Rejected: most
  resumes share a few producers.

## R3. Near-duplicate work history across applicants

- **Decision:**
  - Compare the **masked** resume text, using these steps:
    1. lower-case it and remove punctuation and redaction markers;
    2. build 5-word shingles;
    3. compute the Jaccard similarity with each stored application of a *different person*
       (see R6).
  - Flag when the similarity is **≥ 0.50** and the shared shingles number at least 40.
  - Store shingle hashes on the application (`shingles` JSON, capped at 2,000 hashes), so the
    scan does not re-read every file.
- **Rationale:**
  - Paraphrased "resume farm" copies keep long runs of identical wording.
  - Template-based resumes for the same role share short phrases but rarely 40-plus five-word
    runs.
  - The approach is deterministic, offline and stdlib-only.
  - A linear scan of 5,000 hash sets is well under a second.
- **Alternatives considered:**
  - Sentence-Transformers + FAISS (the brief's suggestion): adds torch, model downloads and
    non-deterministic thresholds.
  - TF-IDF cosine: needs a fitted vocabulary and reacts more to shared skill lists.
- **Calibration:** SC-002 (≥ 90% of paraphrased pairs found, ≤ 5% of unrelated pairs flagged)
  will be tested on seeded data. The threshold is a single constant.

## R4. Tool release years

- **Decision:**
  - A curated `TOOL_RELEASE_YEAR` table in `app/screening/tool_years.py`, keyed by the canonical
    names in `parser.SKILL_ALIASES` (for example `kubernetes: 2014`, `react: 2013`,
    `docker: 2013`, `terraform: 2014`, `fastapi: 2018`, `langchain: 2022`).
  - Only tools in the table are checked.
  - Broad skills (`python`, `sql`, `communication`) and umbrella terms (`llm`, `cloud`) are
    excluded.
- **Rationale:** no outside lookup is allowed (FR-016), and a reviewed table keeps the check
  factual and testable.
- **Rule:**
  - Flag "N years of X" when **N > (current year − release year) + 1**.
  - The +1 allows for early preview access.
  - Flag against role span only when N exceeds the merged span of dated roles by more than 2 years
    (spec scenario 1.3).

## R5. Timeline parsing, overlaps, title changes

- **Decision:**
  - **Role parsing:** a role is a line containing a date range. Month and year are supported
    ("Jan 2020 – Mar 2022", "01/2020 - 03/2022", "2020 – Present"). The title is taken from the
    same line or the line above.
  - **Overlap:** flag two roles only when all of these hold:
    - both have month-level dates;
    - they overlap by **more than 1 month**;
    - neither line or title contains a part-time marker: `part-time`, `contract`, `freelance`,
      `consultant`, `intern`, `volunteer`, `teaching assistant`, `adjunct` or `self-employed`.
  - **Year-only ranges:** never counted as overlaps. A shared year is ambiguous.
  - **Title rank:** intern 0, junior/associate 1, no qualifier 2, senior 3, lead/staff 4,
    principal/manager 5, head/director 6, VP/CXO 7.
    - A **regression** is a drop of 2 or more ranks.
    - A **jump** is a rise of 3 or more ranks between consecutive roles less than 12 months apart.
- **Rationale:**
  - The rules are conservative, because one finding rejects.
  - Month-level overlaps of full-time roles are the brief's core "overlapping full-time roles"
    signal.
  - Single-rank moves are common and honest.
- **Alternatives considered:**
  - LLM date reasoning: not deterministic, and the constitution prefers fixed calculations for
    factual checks.
  - Flagging gaps: the spec does not ask for it, and career breaks are common.

## R6. Who counts as "a different person"

- **Decision:**
  - The careers form and email intake create a new `Candidate` row per application.
  - A **person key** is the normalised email (lower-cased, with any `+tag` removed).
  - Duplicate and shared-contact checks compare only applications with a different person key.
  - **Shared contact:**
    - the same normalised phone number (digits only, last 10 digits) under different person keys;
    - or the same email under clearly different names, where the normalised name token sets do
      not overlap.
- **Rationale:** without this rule, one person applying to two jobs would match themselves and
  be auto-rejected, which the spec forbids (scenario 3.3).

## R7. AI plausibility note

- **Decision:**
  - `screening/plausibility.py` calls Groq the same way `review.py` does: same model setting, a
    20-second timeout, retries on 429/5xx.
  - It sends the masked text and the job title.
  - It asks for JSON listing up to 3 out-of-scale claims, each with a quote and a reason.
  - It returns `[]` on any failure, or when `GROQ_API_KEY` is unset.
  - Its notes are stored as findings of kind `plausibility`, which the rejection rule ignores.
- **Rationale:** reusing the existing provider and pattern adds no dependency and follows
  Principles I and IV.

## R8. Rejection rule, precedence and rescoring

- **Decision:** after the checks run, the screening step applies these rules in order:
  1. If `decided_by_human` is true, record findings only. A recruiter decision always wins.
  2. If `screening_locked` is true (a recruiter overturned a past rejection), record findings
     only.
  3. If extracted word count < `MIN_WORDS`, record findings only. Principle III keeps near-empty
     resumes out of rejection.
  4. If any factual finding exists, set:
     - `status="rejected"`
     - `decision_source="screening"`
     - `auto_status="reject"`
     - `auto_rejected_at`
     - `rejection_state="awaiting_confirmation"`

     Audit `screening_rejected`.
- **Rescoring:**
  - Delete open automated findings and re-run.
  - Keep `checked` findings that are found again, matched by kind and evidence fingerprint, along
    with their recruiter notes.
- **Mirror findings:** the rejection rule also runs on the other application in a duplicate or
  shared-contact pair.
- **Rationale:** these rules implement the clarified spec and every edge case in it.

## R9. Candidate notice delivery

- **Decision:**
  - Move `deliver()` and the outbox logic from `interview/invite.py` to `app/mailer.py`. Both
    invitations and notices use it.
  - The existing `INVITE_SEND` switch covers both kinds of email. `.env.example` and CLAUDE.md
    describe it as "send candidate emails".
  - The notice is sent only by the confirm action.
  - The notice text is in `screening/notice.py`. It states that the decision was made with
    automated screening and reviewed by a person, and explains how to request a further review by
    replying to the email. It contains no findings, scores or resume text.
- **Rationale:** one delivery path, with a dry-run default that never emails by accident.
- **Alternatives considered:** a separate `NOTICE_SEND` flag. Rejected as an extra switch to keep
  in step.

## R10. Candidate-facing wording

- **Decision:**
  - Replace the careers page line "People read every one and make every decision." with wording
    that says software screens applications, some rejections are automated, and a person reviews
    them and can be asked to review again.
  - Add the same sentence to the apply-form consent text.
- **Rationale:** the spec's Assumptions require it, and it supports candidate notice.
- **Flag:** the final wording needs legal review, as the spec says.
