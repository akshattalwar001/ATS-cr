"""OpenTelemetry tracing for the ATS (specs/006-opentelemetry-tracing).

The ONLY module that imports OpenTelemetry. Pipeline, screening, interview, AI and evaluation code call the small API
below; every span name and attribute name lives here, so a workflow change or a rename in the conventions is a
one-file edit.

Rules this module keeps:
- Off unless ATS_TRACING_ENDPOINT is set. Every function is a no-op when off.
- Never raises into callers and never blocks: spans go to a background batch processor with a bounded queue, so a
  down viewer costs dropped spans, not time (constitution Principle IV).
- A private TracerProvider: no library's spans mix in, and global OTEL_* settings cannot turn ATS tracing on.
- No candidate names, contact details, resume text, prompts or responses by default. With ATS_TRACING_CONTENT=1, AI
  spans also record the exact identity-masked text the AI received and returned (constitution Principle I).
"""
from __future__ import annotations

import atexit
import json
import logging
import os
from contextlib import contextmanager
from urllib.parse import urlparse

GENAI_CONVENTIONS = "OpenTelemetry semantic conventions for GenAI (Development status), as of v1.41, 2026-12"

# ---------------------------------------------------------------- names (change them here only)
ROOT_APPLICATION = "ats.process_application"
STAGE = "ats.stage.{}"
CHECK = "ats.check.{}"
INTERVIEW_STEP = "ats.interview.{}"
EVAL_CASE = "ats.eval.case"

A_APPLICATION_ID = "ats.application.id"
A_SESSION_ID = "session.id"   # neutral attribute; Phoenix groups traces into Sessions by it (specs/007)
A_INTERVIEW_ID = "ats.interview.id"
A_CHECK_FLAGGED = "ats.check.flagged"
A_AI_STEP = "ats.ai.step"
A_AI_OUTCOME = "ats.ai.outcome"
A_EVAL = {"set": "ats.eval.set", "case_id": "ats.eval.case_id", "run_id": "ats.eval.run_id",
          "expected": "ats.eval.expected", "result": "ats.eval.result"}

GEN_AI_OPERATION = "gen_ai.operation.name"
GEN_AI_PROVIDER = "gen_ai.provider.name"
GEN_AI_REQUEST_MODEL = "gen_ai.request.model"
GEN_AI_RESPONSE_MODEL = "gen_ai.response.model"
GEN_AI_INPUT_TOKENS = "gen_ai.usage.input_tokens"
GEN_AI_OUTPUT_TOKENS = "gen_ai.usage.output_tokens"
GEN_AI_AGENT_NAME = "gen_ai.agent.name"
GEN_AI_INPUT_MESSAGES = "gen_ai.input.messages"
GEN_AI_OUTPUT_MESSAGES = "gen_ai.output.messages"
ERROR_TYPE = "error.type"

ERROR_OUTCOMES = ("failed", "unreadable", "rate_limited")
MAX_ERROR = 200
MAX_CONTENT = 8000
QUEUE_SIZE = 2048

log = logging.getLogger("ats.tracing")
_S: dict = {"provider": None, "tracer": None, "content": False, "warned": set(), "atexit": False}


def _warn_once(key: str, msg: str) -> None:
    if key not in _S["warned"]:
        _S["warned"].add(key)
        log.warning(msg)


# ---------------------------------------------------------------- setup

def setup(exporter=None, processor: str = "batch") -> bool:
    """Configure tracing from the environment (or a test exporter). Returns True when tracing is on."""
    try:
        if _S["provider"] is not None:
            return True
        endpoint = os.getenv("ATS_TRACING_ENDPOINT", "").strip()
        if exporter is None and not endpoint:
            return False
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor
        if exporter is None:
            parsed = urlparse(endpoint)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                _warn_once("bad-endpoint", f"ATS_TRACING_ENDPOINT {endpoint!r} is not an http(s) URL; tracing is off")
                return False
            if parsed.hostname not in ("localhost", "127.0.0.1", "::1"):
                _warn_once("remote", f"Tracing sends traces to {parsed.hostname}, which is not this machine")
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
            exporter = OTLPSpanExporter(endpoint=endpoint, timeout=3)
        service = os.getenv("ATS_TRACING_SERVICE", "ats")
        # openinference.project.name only picks the Phoenix project; other viewers ignore it.
        provider = TracerProvider(resource=Resource.create({"service.name": service,
                                                            "openinference.project.name": service}))
        if processor == "simple":
            provider.add_span_processor(SimpleSpanProcessor(exporter))
        else:
            provider.add_span_processor(BatchSpanProcessor(exporter, max_queue_size=QUEUE_SIZE,
                                                           max_export_batch_size=256, export_timeout_millis=3000))
        _S["provider"] = provider
        _S["tracer"] = provider.get_tracer("ats", schema_url=None)
        _S["content"] = os.getenv("ATS_TRACING_CONTENT", "") == "1"
        if not _S["atexit"]:
            atexit.register(_shutdown)
            _S["atexit"] = True
        return True
    except Exception as e:  # tracing must never stop the app
        _warn_once("setup", f"Tracing setup failed ({type(e).__name__}: {e}); tracing is off")
        _S["provider"] = _S["tracer"] = None
        return False


def _shutdown() -> None:
    p = _S["provider"]
    if p is None:
        return
    try:
        p.force_flush(1000)
        p.shutdown()
    except Exception:
        pass


def flush(timeout_ms: int = 2000) -> None:
    try:
        if _S["provider"] is not None:
            _S["provider"].force_flush(timeout_ms)
    except Exception:
        pass


def reset() -> None:
    """Shut down and return to the off state (tests)."""
    _shutdown()
    _S.update(provider=None, tracer=None, content=False)


def enabled() -> bool:
    return _S["tracer"] is not None


def content_enabled() -> bool:
    return enabled() and _S["content"]


# ---------------------------------------------------------------- spans

def _error(sp, exc_type: str, message: str = "") -> None:
    try:
        from opentelemetry.trace import Status, StatusCode
        sp.set_attribute(ERROR_TYPE, exc_type)
        sp.set_status(Status(StatusCode.ERROR, (message or exc_type)[:MAX_ERROR]))
    except Exception:
        pass


def _attrs(sp, attributes: dict) -> None:
    for k, v in attributes.items():
        if v is None:
            continue
        try:
            sp.set_attribute(k, v if isinstance(v, (str, bool, int, float)) else str(v))
        except Exception:
            pass


@contextmanager
def span(name: str, **attributes):
    """A child span. Exceptions inside mark it ERROR and re-raise unchanged. Yields the span or None when off."""
    tracer = _S["tracer"]
    if tracer is None:
        yield None
        return
    try:
        cm = tracer.start_as_current_span(name, record_exception=False, set_status_on_exception=False)
        sp = cm.__enter__()
    except Exception:
        yield None
        return
    try:
        _attrs(sp, attributes)
        yield sp
    except BaseException as e:
        _error(sp, type(e).__name__, str(e))
        try:
            cm.__exit__(type(e), e, e.__traceback__)
        except Exception:
            pass
        raise
    else:
        try:
            cm.__exit__(None, None, None)
        except Exception:
            pass


def set_attributes(**attributes) -> None:
    """Set attributes on the current span (no-op when off)."""
    if _S["tracer"] is None:
        return
    try:
        from opentelemetry import trace
        _attrs(trace.get_current_span(), attributes)
    except Exception:
        pass


class AISpan:
    """Handle yielded by ai_span(); every method is safe when tracing is off."""

    def __init__(self, sp):
        self._sp = sp

    def usage(self, input_tokens=None, output_tokens=None, response_model=None) -> None:
        if self._sp is None:
            return
        _attrs(self._sp, {GEN_AI_INPUT_TOKENS: _int(input_tokens), GEN_AI_OUTPUT_TOKENS: _int(output_tokens),
                          GEN_AI_RESPONSE_MODEL: response_model or None})

    def content(self, prompt=None, response=None) -> None:
        """Record masked input/output text, only when ATS_TRACING_CONTENT=1."""
        if self._sp is None or not content_enabled():
            return
        if prompt is not None:
            _attrs(self._sp, {GEN_AI_INPUT_MESSAGES: _messages("user", prompt)})
        if response is not None:
            _attrs(self._sp, {GEN_AI_OUTPUT_MESSAGES: _messages("assistant", response)})


def _int(v):
    try:
        return int(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _messages(role: str, content) -> str:
    text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False, default=str)
    return json.dumps([{"role": role, "parts": [{"type": "text", "content": text[:MAX_CONTENT]}]}], ensure_ascii=False)


@contextmanager
def ai_span(step: str, provider: str, model: str, operation: str = "chat", agent: str | None = None):
    """One AI call, named and attributed by the GenAI conventions. Yields an AISpan handle."""
    with span(f"{operation} {model}", **{GEN_AI_OPERATION: operation, GEN_AI_PROVIDER: provider,
                                         GEN_AI_REQUEST_MODEL: model, GEN_AI_AGENT_NAME: agent,
                                         A_AI_STEP: step}) as sp:
        yield AISpan(sp)


def set_outcome(outcome: str) -> None:
    """Called by ai_calls.record(): the same outcome feeds the Quality page row and the current AI span."""
    if _S["tracer"] is None:
        return
    try:
        from opentelemetry import trace
        sp = trace.get_current_span()
        if not sp.is_recording():
            return
        sp.set_attribute(A_AI_OUTCOME, outcome)
        if outcome in ERROR_OUTCOMES:
            _error(sp, outcome)
    except Exception:
        pass


# ---------------------------------------------------------------- evaluation cases (spec 005 bench)

class EvalCase:
    """One evaluation case as its own trace; activate() while its work runs, end(result) after scoring."""

    def __init__(self, set_name, case_id, run_id, expected):
        from datetime import datetime, timezone
        self._sp = None
        self.trace_id = self.span_id = ""
        self.start = datetime.now(timezone.utc)
        self.end_time = None
        tracer = _S["tracer"]
        if tracer is None:
            return
        try:
            from opentelemetry import context as otel_context
            self._sp = tracer.start_span(EVAL_CASE, context=otel_context.Context())   # always a new trace
            _attrs(self._sp, {A_EVAL["set"]: set_name, A_EVAL["case_id"]: case_id, A_EVAL["run_id"]: run_id,
                              A_EVAL["expected"]: expected if isinstance(expected, str)
                              else json.dumps(expected, default=str)})
            ctx = self._sp.get_span_context()
            self.trace_id, self.span_id = format(ctx.trace_id, "032x"), format(ctx.span_id, "016x")
        except Exception:
            self._sp = None

    @contextmanager
    def activate(self):
        if self._sp is None:
            yield
            return
        from opentelemetry import trace
        with trace.use_span(self._sp, end_on_exit=False):
            yield

    def end(self, result: str) -> None:
        from datetime import datetime, timezone
        self.end_time = datetime.now(timezone.utc)
        if self._sp is None:
            return
        try:
            self._sp.set_attribute(A_EVAL["result"], result)
            if result != "passed":
                _error(self._sp, result)
            self._sp.end()
        except Exception:
            pass
        self._sp = None


def eval_case(set_name: str, case_id: str, run_id: str, expected) -> EvalCase:
    return EvalCase(set_name, case_id, run_id, expected)


# ---------------------------------------------------------------- sequential stages

class Stages:
    """Consecutive stage spans that need no re-indenting of the caller: enter() ends the previous stage and makes
    the new one current, so AI calls made during a stage nest under it. close() ends the open stage."""

    def __init__(self, name_format: str = STAGE):
        self._fmt = name_format
        self._sp = None
        self._token = None

    def enter(self, key: str) -> None:
        self.close()
        tracer = _S["tracer"]
        if tracer is None:
            return
        try:
            from opentelemetry import context as otel_context, trace
            self._sp = tracer.start_span(self._fmt.format(key))
            self._token = otel_context.attach(trace.set_span_in_context(self._sp))
        except Exception:
            self._sp = self._token = None

    def close(self, error: BaseException | None = None) -> None:
        if self._sp is None:
            return
        try:
            from opentelemetry import context as otel_context
            if error is not None:
                _error(self._sp, type(error).__name__, str(error))
            if self._token is not None:
                otel_context.detach(self._token)
            self._sp.end()
        except Exception:
            pass
        self._sp = self._token = None


def stages() -> Stages:
    return Stages()


def application_span(app_id: int):
    return span(ROOT_APPLICATION, **{A_APPLICATION_ID: app_id, A_SESSION_ID: f"application-{app_id}"})


def current_ids() -> tuple[str, str]:
    """(trace id, span id) of the current span as hex, or ("", "") when off or none."""
    if _S["tracer"] is None:
        return "", ""
    try:
        from opentelemetry import trace
        ctx = trace.get_current_span().get_span_context()
        if not ctx.is_valid:
            return "", ""
        return format(ctx.trace_id, "032x"), format(ctx.span_id, "016x")
    except Exception:
        return "", ""


def check_spans() -> Stages:
    """Consecutive screening-check spans (ats.check.<key>)."""
    return Stages(CHECK)


def mark_error(exc: BaseException) -> None:
    """Mark the current span as failed without raising (used where the caller handles the exception)."""
    if _S["tracer"] is None:
        return
    try:
        from opentelemetry import trace
        _error(trace.get_current_span(), type(exc).__name__, str(exc))
    except Exception:
        pass


def interview_span(step: str, interview_id: int, application_id: int | None = None):
    return span(INTERVIEW_STEP.format(step), **{A_INTERVIEW_ID: interview_id, A_APPLICATION_ID: application_id,
                                                 A_SESSION_ID: f"interview-{interview_id}"})


def set_check_flagged(count: int) -> None:
    set_attributes(**{A_CHECK_FLAGGED: count})
