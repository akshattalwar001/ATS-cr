## Context

Preparation currently gets a single Tavily `web_search` `@tool` (in
`tools.py`) that the LLM decides when and how to call inside CrewAI's native
tool-calling loop — the same pattern used before this file's Preparation
rewrite in `migrate-groq-crewai`. Two problems observed since that migration:

1. **Style/tone drift.** Nothing constrains question/answer/evaluation
   structure or tone beyond loose prose instructions in each `Task`'s
   `expected_output`, and no `temperature` is set on any `groq_llm(...)` call
   (provider default applies, typically ~0.7 — high variance by design).
2. **Ungrounded research.** A single generic web search doesn't reliably
   surface the actual responsibilities of a role, and provides no path to
   domain-specific technical grounding.

Separately, we confirmed via live web research that LinkedIn, Indeed, and
Glassdoor all explicitly prohibit automated/bot access to job listings in
both `robots.txt` and their Terms of Service — this holds regardless of
whether access happens via direct scraping or a search API, since the
prohibition is on automated collection, not the transport mechanism. The
research step should target sources meant to be publicly found instead: a
company's own official careers page, and GeeksforGeeks for domain grounding
(a content site with no anti-automation stance).

We also already know from `migrate-groq-crewai`'s verification that Groq's
function/tool-calling is not 100% reliable (`tool_use_failed` observed once).
That failure mode is directly relevant here: it's an argument for moving
research *out* of agentic tool-calling and into deterministic Python, not
just a one-off to shrug off.

## Goals / Non-Goals

**Goals:**
- Research step reliably surfaces real job responsibilities (company's own
  careers page preferred) and domain-specific grounding (GeeksforGeeks),
  without touching LinkedIn/Indeed/Glassdoor.
- Question/answer/evaluation outputs follow a fixed, predictable structure
  and a consistent tone across runs and across the three agent teams.
- No change to `preparation.run()`/`followup.run()`/`evaluation.run()`
  signatures or return shapes; `interview.py`/`cli.py`/`app.py` untouched.

**Non-Goals:**
- Not attempting to scrape or access LinkedIn/Indeed/Glassdoor by any means.
- Not pursuing literal determinism (temperature 0 / identical output for
  identical input) — the goal is bounded stylistic consistency, not removing
  all variety between practice sessions.
- Not adding a general-purpose multi-domain research capability beyond the
  two sources named — company careers page and GeeksforGeeks specifically.

## Decisions

**Move Preparation's research out of agentic tool-calling and into
deterministic Python, called before the LLM runs at all.** Concretely,
`tools.py` exposes two plain functions (not CrewAI `@tool`-wrapped, since
nothing needs the LLM to decide whether/when to call them):
`find_job_responsibilities(company, role) -> str` and
`find_domain_reference(query) -> str`. `agents/preparation.py`'s `run()`
calls both directly in Python, then folds their results into the `Task`
description as pre-fetched context — the same pattern `read_notes()` already
uses for Follow-up/Evaluation. Preparation's `Agent` gets no `tools=[...]` at
all anymore.
*Alternative considered*: keep the LLM-driven tool-calling pattern and simply
add a second tool (`find_domain_reference`) alongside the existing
`web_search`, instructing the agent to call both in sequence. Rejected: this
keeps two failure-prone LLM decisions (whether to call each tool, and in what
order) in the critical path, directly working against the consistency goal,
and we already have first-hand evidence (`tool_use_failed` during
`migrate-groq-crewai`'s verification) that Groq's tool-calling isn't fully
reliable. Doing both searches deterministically in Python removes that
variance entirely and guarantees the two-step order the proposal asks for.

**`find_job_responsibilities`: Tavily search excluding LinkedIn/Indeed/
Glassdoor, biased toward the company's own site by query phrasing rather
than a guessed domain.** Query: something like `"{company} {role} official
careers page job description responsibilities"`, with
`exclude_domains=["linkedin.com", "indeed.com", "glassdoor.com"]` on the
Tavily call (confirmed: the installed `tavily-python`'s `TavilyClient.search()`
signature has both `include_domains: Sequence[str]` and `exclude_domains:
Sequence[str]` kwargs, so no query-string exclusion workaround is needed).
No domain-guessing
(e.g. assuming `careers.{company}.com`) — company career-page URL patterns
vary too much (ATS-hosted at `boards.greenhouse.io`, `jobs.lever.co`, a
custom `/careers` path, etc.) for a guess to be reliable; letting Tavily's
own relevance ranking surface the official page for a query phrased to ask
for it is more robust.

**`find_domain_reference`: Tavily search scoped to `site:geeksforgeeks.org`
(or `include_domains=["geeksforgeeks.org"]`), queried with the role plus a
snippet of the responsibilities text found above** — e.g. `f"{role}: {
responsibilities[:200]}"` — rather than extracting keywords via a separate
LLM call or regex. Tavily's search handles natural-language queries directly;
passing a responsibilities-derived snippet keeps the domain search grounded
in what was actually found in step one without adding another LLM
round-trip (which would reintroduce the variance step one removes).

**Graceful degradation, not a hard failure, when either search returns
nothing.** If a company has no well-indexed careers page for the role, or
GeeksforGeeks has nothing relevant, Preparation's prompt explicitly falls
back to "use your own knowledge of typical `{role}` responsibilities" —
matching pre-change behavior in the worst case, rather than raising. Both
gaps are noted in `research_summary` so Follow-up/Evaluation know research
context may be thin.

**Consistency: a shared style-guide prompt fragment plus a fixed
`temperature` on every `groq_llm(...)` call.** Add a `STYLE_GUIDE` constant
in `agents/_shared.py` (tone: professional, concise, encouraging) appended
to every agent's backstory/task description, and add `temperature: float`
to `groq_llm(model, temperature)`, called explicitly at each of the three
call sites (visible and independently tunable, not a hidden global default).
Default `0.3` for all three — low enough to meaningfully cut structural/tonal
variance, not so low it makes repeated practice sessions feel identical.
Evaluation's `expected_output` additionally gets a fixed rubric: always
`Verdict` → `Strengths` → `Gaps` → `Suggestion`, in that order, so feedback
shape stops varying between "one terse sentence" and "a rambling paragraph."

**`parse_structured` coerces list-valued string fields, found during
verification.** Instructing the model to produce "a concise 3-6 bullet point
summary" is a reasonable prompt to read as "return a JSON array of bullet
strings" — which is exactly what happened on the first real run, failing
Pydantic validation on `research_summary`. Rather than relying solely on
tighter prompt wording (which reduces but doesn't guarantee this), added a
generic fix in `parse_structured`: for any field typed `str` on the target
model, a list value is joined with newlines before validation. This protects
every current and future string field across all three teams from the same
ambiguity, not just `research_summary`.

## Risks / Trade-offs

- [Company has no well-indexed official careers page for the specific role,
  or hasn't posted it] → Mitigation: query is phrased to still surface
  *any* relevant description of the role at that company if a dedicated
  listing isn't indexed; explicit LLM-knowledge fallback if the search
  returns nothing at all.
- [GeeksforGeeks lacks content for a niche/uncommon role] → Mitigation: not
  fatal — proceed without domain grounding, noted in `research_summary`.
- [Lower, fixed temperature reduces question variety across repeated
  sessions] → Mitigation: `0.3`, not `0.0` — bounded consistency, not
  determinism; revisit if variety feels insufficient in practice.
- [Excluding only LinkedIn/Indeed/Glassdoor doesn't guarantee every other
  result Tavily returns is ToS-clean] → Mitigation: out of scope for this
  change beyond the three sources confirmed restrictive by research; the
  exclusion list is easy to extend later if another source proves
  problematic.

## Migration Plan

1. `tools.py`: implement `find_job_responsibilities`/`find_domain_reference`
   (plain functions, synchronous `TavilyClient`, matching the existing
   style); remove `web_search` (Preparation was its only consumer).
2. `agents/_shared.py`: add `STYLE_GUIDE` constant; add `temperature` param
   to `groq_llm(model, temperature)`.
3. `agents/preparation.py`: remove `tools=[...]` from the `Agent`; call both
   research functions directly in Python before building the `Task`;
   interpolate both results (plus the graceful-degradation fallback
   instruction) into the description; apply `STYLE_GUIDE`; pass
   `temperature=0.3`.
4. `agents/followup.py`, `agents/evaluation.py`: apply `STYLE_GUIDE`;
   Evaluation's `expected_output` gets the fixed
   Verdict/Strengths/Gaps/Suggestion rubric; pass `temperature=0.3` on both.
5. Manual verification: re-run `smoke_test.py` (unaffected, but confirms
   nothing broke the shared plumbing) and a full `cli.py` interview, checking
   (a) `research_summary` cites a company careers-page-style source and/or
   GeeksforGeeks content, (b) Evaluation feedback follows the fixed rubric
   across at least two separate questions, (c) research-notes file is still
   written and cleaned up correctly (no regression from `migrate-groq-crewai`).

**Rollback**: pure code revert — no data migration, no persisted state
beyond the already-ephemeral, session-scoped research-notes file.

## Open Questions

- Is `temperature=0.3` uniformly right for all three teams, or should
  Preparation run slightly higher to keep generated questions varied across
  sessions? Default to `0.3` everywhere; revisit based on how repetitive
  repeated sessions feel in practice.
