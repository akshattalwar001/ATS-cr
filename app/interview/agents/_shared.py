"""Shared plumbing for the four agent teams (Preparation, Follow-up, Evaluation,
Overall Evaluation).

All four run as CrewAI single-agent crews, against Groq's API by default or
Anthropic's Claude if INTERVIEW_LLM_PROVIDER=claude is set. There is no filesystem/tool
harness to configure a subprocess `cwd` for, and no SDK-specific result object
to unwrap -- CrewAI raises plain Python exceptions on failure, which each
team's `run()` wraps directly.
"""

import asyncio
import os
import re

# Candidate answers must not leave for CrewAI's cloud. These must be set before
# crewai is imported; setdefault lets an operator opt back in explicitly.
os.environ.setdefault("CREWAI_TRACING_ENABLED", "false")
os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")

import crewai.llms.cache as _crewai_cache  # noqa: E402
from crewai import LLM  # noqa: E402


def _decline_first_run_trace_prompt() -> None:
    # On its first run per machine, CrewAI asks on stdin whether to upload a trace
    # and waits 20s for an answer -- in a web server that stalls the interview.
    # Recording "no" is exactly what answering the prompt would store.
    try:
        from crewai.events.listeners.tracing.utils import is_first_execution, mark_first_execution_done
        if is_first_execution():
            mark_first_execution_done(user_consented=False)
    except Exception:
        pass


_decline_first_run_trace_prompt()

# Upstream bug workaround: CrewAI 1.15.x unconditionally tags every message with a
# `cache_breakpoint` marker meant to be stripped by provider adapters that don't
# support it, but crewai.llms.cache.strip_cache_breakpoint is defined and never
# called anywhere in this version -- the raw key reaches the provider verbatim.
# Groq (reached only via CrewAI's LiteLLM fallback, since it isn't in CrewAI's
# native-provider list) rejects unknown message properties outright and every
# call fails with "property 'cache_breakpoint' is unsupported". No-op the marker
# until upstream wires up the strip step. Safe to remove once a fixed CrewAI
# release lands.
_crewai_cache.mark_cache_breakpoint = lambda message: message

# Provider model catalogs change over time -- these are provisional defaults.
# Check https://console.groq.com/docs/models (Groq) for what's current, and
# override per team with LLM_MODEL_PREPARATION/_FOLLOWUP/_EVALUATION if a
# default here has been retired.
_DEFAULT_MODELS = {
    # The Llama 3.x models previously used here were retired by Groq. gpt-oss-120b
    # was the only current Groq model that produced valid structured output on
    # every Evaluation trial; gpt-oss-20b intermittently skipped the required
    # output tool call there, but was reliable for Follow-up. Follow-up stays on
    # a different model because Groq's free-tier tokens-per-minute limit is per
    # model, and one interview's three teams sharing it can exhaust it.
    "groq": {
        "preparation": "groq/openai/gpt-oss-120b",
        "followup": "groq/openai/gpt-oss-20b",
        "evaluation": "groq/openai/gpt-oss-120b",
    },
    "claude": {
        "preparation": "claude-sonnet-5",
        "followup": "claude-haiku-4-5",
        "evaluation": "claude-haiku-4-5",
    },
}
_API_KEY_ENV = {"groq": "GROQ_API_KEY", "claude": "ANTHROPIC_API_KEY"}

# Shared tone contract for every agent's backstory/task description, so voice
# doesn't drift between teams or between runs -- paired with a low, fixed
# `temperature` on every build_llm(...) call for the same reason.
STYLE_GUIDE = (
    "Style: professional, concise, and encouraging. No filler, no excessive "
    "hedging, no rambling -- get to the point in as few words as the content "
    "allows while staying constructive."
)

# Single source of truth for what each difficulty tier means, so Preparation,
# Follow-up, and Evaluation can't drift from each other on what "medium"
# actually implies. Worded as calibration guidance, not rigid pass/fail
# criteria -- overly literal rules (e.g. "must include an edge case") make the
# LLM force artificial edge cases into every question at that tier.
DIFFICULTY_RUBRIC = {
    "easy": (
        "Easy: tests one well-known, self-contained concept. Expect a single "
        "clearly correct approach; a textbook-level answer should generally "
        "count as a full pass. No tradeoff discussion or edge-case handling "
        "should be required to pass, though a candidate may offer it."
    ),
    "medium": (
        "Medium: combines two or three concepts, or applies a familiar "
        "concept to a realistic production scenario with some ambiguity to "
        "resolve. Expect the candidate to make a reasonable assumption where "
        "the problem is underspecified, and to generally mention at least "
        "one tradeoff or edge case relevant to the scenario."
    ),
    "hard": (
        "Hard: open-ended and system-scale, with multiple valid approaches "
        "and real tradeoffs (performance, cost, reliability, ambiguous "
        "requirements). Expect the candidate to reason about tradeoffs and "
        "surface relevant edge cases largely unprompted, and to justify "
        "design choices rather than just state a working approach."
    ),
}


def provider() -> str:
    p = (os.environ.get("INTERVIEW_LLM_PROVIDER") or os.environ.get("LLM_PROVIDER") or "groq").lower()
    if p not in _DEFAULT_MODELS:
        raise RuntimeError(f"Unknown INTERVIEW_LLM_PROVIDER '{p}' -- expected 'groq' or 'claude'")
    return p


def model_for(agent: str) -> str:
    return os.environ.get(f"LLM_MODEL_{agent.upper()}") or _DEFAULT_MODELS[provider()][agent]


def build_llm(model: str, temperature: float) -> LLM:
    # Claude models route through CrewAI's native Anthropic provider, which
    # requires the separate `anthropic` package (>=0.40, for `transform_schema`)
    # -- listed in requirements.txt. Groq has no such native provider and
    # routes through CrewAI's LiteLLM fallback instead; both are transparent
    # to callers here.
    #
    # provider="anthropic" is passed explicitly for Claude rather than left to
    # CrewAI's own inference: that inference is a hardcoded exact-match model
    # whitelist (not real pattern matching, despite its docstring), and
    # "claude-sonnet-5" isn't on it -- an unlisted model silently defaults to
    # "openai" and tries our Anthropic key against OpenAI's API instead,
    # failing with a confusing OpenAI-branded 401. Forcing the provider
    # sidesteps that whitelist entirely, so it can't go stale as new Claude
    # models ship.
    p = provider()
    key_env = _API_KEY_ENV[p]
    api_key = os.environ.get(key_env)
    if not api_key:
        raise RuntimeError(f"{key_env} is not set (INTERVIEW_LLM_PROVIDER={p})")
    kwargs = {"model": model, "api_key": api_key}
    if p == "claude":
        # claude-sonnet-5 rejects `temperature` outright ("deprecated for this
        # model") -- skip it uniformly for Claude rather than special-case by
        # model name, which would just break again on the next model. Style
        # consistency still comes from STYLE_GUIDE and the fixed rubric.
        kwargs["provider"] = "anthropic"
    else:
        kwargs["temperature"] = temperature
    return LLM(**kwargs)


def job_posting_block(job: dict) -> str:
    """The ATS job posting, as the only source of role requirements for question writing.

    Built from the Job record by engine.job_posting(). Written by the recruiter in the ATS.
    """
    def items(values):
        return "".join(f"<item>{v}</item>" for v in values) or "<item>(none listed)</item>"

    return (
        "<job_posting>\n"
        f"<title>{job['title']}</title>\n"
        f"<location>{job.get('location') or '(not stated)'}</location>\n"
        f"<description>{job.get('description') or '(no description)'}</description>\n"
        f"<required_skills>{items(job.get('required_skills') or [])}</required_skills>\n"
        f"<nice_to_have_skills>{items(job.get('nice_skills') or [])}</nice_to_have_skills>\n"
        f"<minimum_years>{job.get('min_years') or 0:g}</minimum_years>\n"
        f"<education>{job.get('education_level') or 'not required'}</education>\n"
        "</job_posting>\n"
        "Only the <job_posting> defines what the role requires. Do not add requirements, "
        "technologies or responsibilities it does not mention.\n\n"
    )


def personalisation_block(candidate_context: dict | None, competency: str) -> str:
    """Prompt fragment for question-writing agents (Preparation, Follow-up) only.

    Evaluation and Overall Evaluation never call this, so grading never sees resume
    evidence. Returns "" for non-personalised interviews, leaving prompts unchanged.
    The evidence has already been identity-masked by candidate_context.build_context().
    """
    if not competency and not candidate_context:
        return ""
    parts = []
    if competency:
        parts.append(
            f"<target_competency>{competency}</target_competency>\n"
            "The question must test this competency."
        )
    evidence = (candidate_context or {}).get("evidence") or []
    if evidence:
        items = "".join(f"<item>{e}</item>" for e in evidence)
        parts.append(
            f"<candidate_background>{items}</candidate_background>\n"
            "Use the background only to make the question concrete (for example, a system the "
            "candidate says they built). Never mention, quote or infer the candidate's name, "
            "identity, age, gender, ethnicity, family, location or any other personal attribute."
        )
    return "\n".join(parts) + "\n\n"


# Groq rejects the whole request when the model fumbles the structured-output
# tool call (calls an undeclared tool, or none at all). It's a per-sample glitch,
# not a bad prompt: the identical request usually succeeds on a second try.
_TRANSIENT_TOOL_ERRORS = ("tool call validation failed", "did not call a tool")
# Groq's rate-limit errors say how long to wait ("Please try again in 1.95s").
_RETRY_AFTER = re.compile(r"try again in (?:(\d+)m)?([\d.]+)s")
_MAX_RATE_LIMIT_WAIT = 30.0


async def kickoff(crew, team: str, attempts: int = 3):
    """Run a crew, retrying Groq's transient tool-call rejections and short rate limits."""
    for attempt in range(1, attempts + 1):
        try:
            return await crew.kickoff_async()
        except Exception as exc:
            msg = str(exc)
            if attempt < attempts:
                if any(s in msg for s in _TRANSIENT_TOOL_ERRORS):
                    continue
                if "rate limit" in msg.lower():
                    m = _RETRY_AFTER.search(msg)
                    wait = int(m.group(1) or 0) * 60 + float(m.group(2)) if m else 5.0
                    # Waits beyond this are daily-quota limits; retrying won't help.
                    if wait <= _MAX_RATE_LIMIT_WAIT:
                        await asyncio.sleep(wait + 0.5)
                        continue
            raise RuntimeError(f"{team} agent failed: {exc}") from exc


def unwrap(result, team: str) -> dict:
    """Extract a Task's `output_pydantic`-validated result as a dict, or raise clearly.

    output_pydantic is CrewAI's own structured-output mechanism (schema
    validation via Pydantic, with automatic retry-and-repair if the model's
    first attempt fails validation) -- the CrewAI-native equivalent of forcing
    a schema via tool use. An earlier CrewAI 1.15.x version had a real bug
    here (the `instructor` library misidentified any provider reached only via
    the LiteLLM fallback as generic "openai" on tool-less tasks, crashing every
    call) -- confirmed fixed as of the anthropic/litellm versions this project
    now pins, verified with repeated live calls against both Groq and Claude
    before switching back to this path from the hand-rolled JSON-parsing
    workaround that previously stood in for it.
    """
    if result.pydantic is None:
        raise RuntimeError(f"{team} agent produced invalid output: {result.raw[:200]!r}")
    return result.pydantic.model_dump()
