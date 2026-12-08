## 1. Research tools (`tools.py`)

- [x] 1.1 Remove `web_search` (the CrewAI `@tool`-decorated Tavily wrapper) -- Preparation was its only consumer and it's being replaced.
- [x] 1.2 Add `find_job_responsibilities(company: str, role: str) -> str`: plain function (not `@tool`-wrapped), synchronous `TavilyClient.search()` with a query phrased to bias toward the company's own official careers page (e.g. `f"{company} {role} official careers page job description responsibilities"`), `exclude_domains=["linkedin.com", "indeed.com", "glassdoor.com"]`, `max_results=5`. Return the same title/snippet/URL summary format used previously, or `""` if no results.
- [x] 1.3 Add `find_domain_reference(query: str) -> str`: plain function, synchronous `TavilyClient.search()` with `include_domains=["geeksforgeeks.org"]`, `max_results=5`. Return the same summary format, or `""` if no results.

## 2. Shared plumbing (`agents/_shared.py`)

- [x] 2.1 Add a `STYLE_GUIDE` constant: a short paragraph fixing tone (professional, concise, encouraging) to append to every agent's backstory/task description.
- [x] 2.2 Add a `temperature: float` parameter to `groq_llm(model, temperature)`, passed through to `crewai.LLM(...)`.

## 3. Preparation team (`agents/preparation.py`)

- [x] 3.1 Remove `tools=[web_search]` from the `Agent` entirely -- Preparation no longer does any LLM-driven tool-calling.
- [x] 3.2 In `run()`, before building the `Agent`/`Task`, call `find_job_responsibilities(company, role)` directly; call `find_domain_reference(f"{role}: {responsibilities[:200]}")` (or empty/skip if the first call returned nothing) directly. Both are plain Python calls, not LLM tool calls.
- [x] 3.3 Interpolate both results into the `Task` description as pre-fetched research context (same pattern as `read_notes()` in Follow-up/Evaluation), with an explicit fallback instruction: if either came back empty, use general knowledge of typical `{role}` responsibilities and note the gap in `research_summary`.
- [x] 3.4 Apply `STYLE_GUIDE` to the agent's backstory or task description.
- [x] 3.5 Pass `temperature=0.3` to `groq_llm(model_for("preparation"), temperature=0.3)`.

## 4. Follow-up and Evaluation teams

- [x] 4.1 `agents/followup.py`: apply `STYLE_GUIDE`; pass `temperature=0.3` to `groq_llm(...)`.
- [x] 4.2 `agents/evaluation.py`: apply `STYLE_GUIDE`; update `expected_output` to require the fixed rubric, in order: Verdict, Strengths, Gaps, Suggestion; pass `temperature=0.3` to `groq_llm(...)`.

## 5. Verification

- [x] 5.1 Run `python cli.py` through a full interview (e.g. a real company + role) and confirm `research_summary` (visible via `.research_notes/research_notes.md` during the run, or by inspecting Evaluation's referenced context) cites either a company careers-page-style source or GeeksforGeeks content -- not just generic search results. Confirmed with Stripe / Backend Engineer: `find_job_responsibilities` surfaced `stripe.com/careers/listing/...` as the top result, and its exact phrasing ("billions of money movement requests", "debug and solve critical production issues") appeared verbatim in the generated Question 1. `find_domain_reference` returned relevant GeeksforGeeks backend-development content. One bug found and fixed along the way: the model returned `research_summary` as a JSON array of bullet strings (a reasonable reading of "3-6 bullet point summary") rather than a single string, failing Pydantic validation -- fixed with a generic list-to-newline-joined-string coercion in `parse_structured` plus clearer prompt wording.
- [x] 5.2 Confirm Evaluation feedback follows the fixed Verdict/Strengths/Gaps/Suggestion structure across at least two separate questions in the same run. Confirmed across both Q1 and Q2 feedback in the same run -- both followed "Partially correct / Strengths: ... / Gaps: ... / Suggestion: ..." consistently.
- [x] 5.3 Confirm the research-notes file is still written and cleaned up correctly (no regression from `migrate-groq-crewai`). Confirmed -- `.research_notes/research_notes.md` was gone after the interview ended.
- [x] 5.4 Confirm no `tool_use_failed` errors occur for Preparation (there should be no tool-calling at all anymore for it to fail on). Confirmed -- no tool-calling errors of any kind across the verification run; Preparation no longer has any `tools=[...]`.
