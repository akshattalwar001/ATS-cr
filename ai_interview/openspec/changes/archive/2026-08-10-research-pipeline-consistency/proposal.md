## Why

Two problems surfaced after the Groq/CrewAI migration: (1) question/answer/
evaluation outputs drift in tone and structure across runs — sometimes terse,
sometimes rambling, no fixed rubric — and (2) Preparation's research step
relies on a single generic web search, which produces company research that's
inconsistently grounded in the actual job's responsibilities and doesn't
reliably reach correct domain/technical depth. Fixing both now, together,
because both live in the same Preparation → Follow-up → Evaluation prompt
chain and a shared style-guide plus a more structured research step address
each other's failure modes (better-grounded research also means more
consistently-scoped questions).

Research confirmed LinkedIn, Indeed, and Glassdoor all explicitly prohibit
automated/bot access to job listings in both `robots.txt` and their Terms of
Service — true regardless of whether access goes through direct scraping or
a search API. The research step should instead target sources that are
actually meant to be publicly found: a company's own official careers page
(no third-party ToS conflict, highest precision for an exact company+role
match), with GeeksforGeeks — a content site with no anti-automation stance —
for domain-specific technical grounding, matching the two-step workflow
requested (job site → responsibilities → GeeksforGeeks → domain specifics).

## What Changes

- Preparation's single generic Tavily `web_search` tool is replaced by two
  purpose-built research tools used in sequence:
  - `find_job_responsibilities(company, role)` — searches scoped first to
    the company's own official careers/jobs page; falls back to an unscoped
    search for "{role} responsibilities at {company}" if no official listing
    surfaces. Never scoped to LinkedIn/Indeed/Glassdoor — all three
    explicitly prohibit automated access.
  - `find_domain_reference(responsibilities)` — searches scoped to
    `site:geeksforgeeks.org` to ground the responsibilities found above in
    correct domain/technical specifics.
- Preparation's task instructions require both tools be used in sequence
  (responsibilities first, then domain grounding) and both results folded
  into `research_summary`.
- All three agent teams get an explicit output-format contract: a fixed
  section structure per output type (e.g. Evaluation always emits, in order,
  a verdict, strengths, gaps, and a concrete suggestion) baked into their
  task instructions, plus a shared style-guide prompt fragment (tone:
  professional, concise, encouraging) so voice doesn't drift between agents
  or between runs.
- Each agent's `groq_llm(...)` call gets an explicit, low, fixed
  `temperature` (previously unset — provider default) to reduce run-to-run
  variance in structure and tone.
- **BREAKING**: none — no change to `preparation.run()`/`followup.run()`/
  `evaluation.run()` signatures or return shapes.

## Capabilities

### New Capabilities

- `job-research-pipeline`: the two-stage research process (company careers
  page → job responsibilities, GeeksforGeeks → domain-specific grounding)
  that Preparation's research step must follow, replacing ad hoc generic web
  search.

### Modified Capabilities

- `interview-agent-backend`: adds a "Consistent Output Style" requirement —
  Preparation/Follow-up/Evaluation outputs must follow a fixed structural
  format per output type and a shared tone, with bounded LLM sampling
  temperature, so results don't drift in style across runs. The existing
  Preparation/Follow-up/Evaluation input/output contracts and the
  seven-step state machine are otherwise unaffected.

## Impact

- **Code**: `tools.py` (new `find_job_responsibilities`/
  `find_domain_reference` tools, replacing `web_search`), `agents/preparation.py`
  (task instructions, tool wiring), `agents/followup.py`, `agents/evaluation.py`
  (style-guide fragment + temperature), `agents/_shared.py` (shared style
  constant, `groq_llm(model, temperature=...)`).
- **Dependencies**: none new — still Tavily via the existing `tavily-python`.
- **Out of scope**: `interview.py`, `cli.py`, `app.py` — unaffected, same
  calling contract.
