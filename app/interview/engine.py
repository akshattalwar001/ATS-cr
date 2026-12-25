"""AI interview flow, one step per HTTP request: prepare -> (answer -> evaluate)* -> summarize.

The original Streamlit app held one long-running coroutine per interview and fed it
answers through queues. Over HTTP each step is instead a background job that reads
and writes the interview's state in the database, so a session survives server
restarts and many candidates can interview at once.

The agents run as nodes of one LangGraph graph on Claude (app/interview/graph.py,
specs/011), imported only when a step actually runs; tests replace the four `_run_*`
functions below.
"""
import asyncio
import secrets
from collections import Counter
from datetime import datetime, timezone

from .. import ai_calls, tracing
from ..db import SessionLocal
from ..models import AuditLog, InterviewSession, InterviewTurn
from .candidate_context import plan_competencies

DIFFICULTIES = ("easy", "medium", "hard")
BUSY = ("preparing", "evaluating", "summarizing")
MAX_ANSWER_CHARS = 8000

OVERALL_UNAVAILABLE = {
    "headline": "Summary unavailable",
    "overall_verdict": "The overall summary could not be generated for this interview.",
    "key_strengths": [],
    "key_areas_to_improve": [],
    "recommendation": "Use the per-question feedback below.",
    "average_score": None,
    "readiness": None,
}


def _agent_span(step: str, agent: str):
    """GenAI invoke_agent span for one interview agent call (specs/006); provider is always Anthropic."""
    from .. import claude_client
    return tracing.ai_span(step, "anthropic", claude_client.model_for(step), operation="invoke_agent", agent=agent)


def _traced_step(step: str):
    """Wrap an engine step so its agent calls form one trace labelled with the interview id (specs/006)."""
    import functools

    def deco(fn):
        @functools.wraps(fn)
        async def wrapper(session_id: int, *args, **kwargs):
            with tracing.interview_span(step, session_id):
                return await fn(session_id, *args, **kwargs)
        return wrapper
    return deco


def new_token() -> str:
    return secrets.token_urlsafe(24)


async def _run_preparation(company, role, difficulty, posting, context=None, competency="") -> dict:
    from . import graph
    with _agent_span("interview_preparation", "preparation") as sp, ai_calls.timed("interview_preparation"):
        out = await graph.run("preparation", span=sp, company=company, role=role, difficulty=difficulty,
                              job_posting=posting, candidate_context=context, competency=competency)
        sp.content({"role": role, "difficulty": difficulty, "competency": competency, "context": context}, out)
        return out


async def _run_followup(question, company, role, difficulty, notes, posting, context=None, competency="") -> dict:
    from . import graph
    with _agent_span("interview_followup", "followup") as sp, ai_calls.timed("interview_followup"):
        out = await graph.run("followup", span=sp, previous_question=question, company=company, role=role,
                              difficulty=difficulty, research_notes=notes, job_posting=posting,
                              candidate_context=context, competency=competency)
        sp.content({"previous_question": question, "difficulty": difficulty, "competency": competency}, out)
        return out


async def _run_evaluation(question, answer, reference, difficulty, notes) -> dict:
    from . import graph
    with _agent_span("interview_evaluation", "evaluation") as sp, ai_calls.timed("interview_evaluation"):
        out = await graph.run("evaluation", span=sp, question=question, answer=answer, correct_answer=reference,
                              difficulty=difficulty, research_notes=notes)
        sp.content({"question": question, "answer": answer, "reference": reference, "difficulty": difficulty}, out)
        return out


async def _run_overall(company, role, difficulty, transcript) -> dict:
    from . import graph
    with _agent_span("interview_overall", "overall") as sp, ai_calls.timed("interview_overall"):
        out = await graph.run("overall", span=sp, company=company, role=role, difficulty=difficulty,
                              transcript=transcript)
        sp.content({"transcript": transcript}, out)
        return out


def _now():
    return datetime.now(timezone.utc)


def _fail(db, s: InterviewSession, step: str, exc: Exception) -> None:
    s.status, s.error_step, s.error_message = "error", step, str(exc)[:2000]
    db.add(AuditLog(actor=f"interview:{s.id}", action=f"interview_error:{step}",
                    application_id=s.application_id, detail=str(exc)[:500]))
    db.commit()


def _current_turn(s: InterviewSession) -> InterviewTurn | None:
    return s.turns[-1] if s.turns else None


def job_posting(s: InterviewSession) -> dict:
    """The ATS job record, as the only source of role requirements for question writing."""
    j = s.job
    if j is None:
        raise RuntimeError("Interview has no ATS job; create it from a job posting.")
    return {
        "title": j.title, "location": j.location, "description": j.description,
        "required_skills": list(j.required_skills or []), "nice_skills": list(j.nice_skills or []),
        "min_years": j.min_years, "education_level": j.education_level,
    }


def _competency_for(s: InterviewSession, number: int) -> str:
    """Code, not the model, decides what question `number` tests (see plan_competencies)."""
    plan = plan_competencies(s.job, s.max_questions)
    return plan[(number - 1) % len(plan)] if plan else ""


def _question_args(s: InterviewSession, number: int) -> dict:
    """Extra inputs for the question-writing agents only. Grading never receives these."""
    return {"context": s.candidate_context or None, "competency": _competency_for(s, number)}


def answered(s: InterviewSession) -> list[InterviewTurn]:
    return [t for t in s.turns if t.answer is not None]


@_traced_step("prepare")
async def prepare(session_id: int) -> None:
    with SessionLocal() as db:
        s = db.get(InterviewSession, session_id)
        posting, args = job_posting(s), _question_args(s, 1)
        db.commit()        # hold no connection while waiting: a database restart must not strand the interview
        try:
            prep = await _run_preparation(s.company, s.role, s.difficulty, posting, **args)
        except Exception as exc:
            _fail(db, s, "prepare", exc)
            return
        s.research_notes = prep.get("research_notes", "")
        turn = InterviewTurn(number=1, competency=_competency_for(s, 1),
                             question=prep["question"], reference_answer=prep["correct_answer"])
        s.turns.append(turn)
        s.status, s.error_step, s.error_message = "awaiting_answer", "", ""
        db.commit()
        turn_id = turn.id
    await prefetch_next(session_id, turn_id)


async def prefetch_next(session_id: int, turn_id: int) -> None:
    """Write the follow-up question while the candidate is still answering.

    Best effort: if it fails or isn't done in time, evaluate() generates it itself.
    """
    with SessionLocal() as db:
        s, turn = db.get(InterviewSession, session_id), db.get(InterviewTurn, turn_id)
        if turn.number >= s.max_questions or turn.next_question:
            return
        args = (turn.question, s.company, s.role, s.difficulty, s.research_notes, job_posting(s))
        kwargs = _question_args(s, turn.number + 1)
    try:
        nxt = await _run_followup(*args, **kwargs)
    except Exception:
        return
    with SessionLocal() as db:
        turn = db.get(InterviewTurn, turn_id)
        if turn and not turn.next_question:
            turn.next_question = nxt
            db.commit()


@_traced_step("evaluate")
async def evaluate(session_id: int) -> None:
    with SessionLocal() as db:
        s = db.get(InterviewSession, session_id)
        turn = _current_turn(s)
        more = turn.number < s.max_questions
        evaluation = _run_evaluation(turn.question, turn.answer, turn.reference_answer, s.difficulty, s.research_notes)
        followup = (_run_followup(turn.question, s.company, s.role, s.difficulty, s.research_notes, job_posting(s),
                                  **_question_args(s, turn.number + 1)) if more and not turn.next_question else None)
        db.commit()        # as in prepare: no connection held during the AI calls
        try:
            if followup:
                feedback, nxt = await asyncio.gather(evaluation, followup)
            else:
                feedback, nxt = await evaluation, turn.next_question
        except Exception as exc:
            _fail(db, s, "evaluate", exc)
            return
        db.refresh(turn)  # prefetch_next may have written next_question meanwhile
        turn.feedback = feedback
        if not more:
            s.status = "summarizing"
            db.commit()
        else:
            nxt = turn.next_question or nxt
            new = InterviewTurn(number=turn.number + 1, competency=_competency_for(s, turn.number + 1),
                                question=nxt["question"], reference_answer=nxt["correct_answer"])
            s.turns.append(new)
            s.status, s.error_step, s.error_message = "awaiting_answer", "", ""
            db.commit()
            new_id = new.id
    if more:
        await prefetch_next(session_id, new_id)
    else:
        await summarize(session_id)


@_traced_step("summarize")
async def summarize(session_id: int) -> None:
    with SessionLocal() as db:
        s = db.get(InterviewSession, session_id)
        done = [t for t in answered(s) if t.feedback]
        overall = None
        if done:
            transcript = [{"question": t.question, "answer": t.answer, **{k: t.feedback[k] for k in
                           ("verdict", "score", "strengths", "gaps", "suggestion")}} for t in done]
            db.commit()    # as in prepare
            try:
                overall = await _run_overall(s.company, s.role, s.difficulty, transcript)
            except Exception:
                # The per-question feedback still stands; don't turn a finished interview into an error.
                overall = dict(OVERALL_UNAVAILABLE)
            overall.setdefault("question_count", len(done))
            overall.setdefault("verdict_counts", dict(Counter(t.feedback["verdict"] for t in done)))
            if overall.get("average_score") is None:
                overall["average_score"] = round(sum(t.feedback["score"] for t in done) / len(done))
        s.overall = overall
        s.status, s.error_step, s.error_message = "completed", "", ""
        s.completed_at = _now()
        db.add(AuditLog(actor=f"interview:{s.id}", action="interview_completed",
                        application_id=s.application_id, detail=f"{len(done)} answered"))
        db.commit()


STEPS = {"prepare": prepare, "evaluate": evaluate, "summarize": summarize}
