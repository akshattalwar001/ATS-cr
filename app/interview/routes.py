"""AI interview routes: the candidate's interview room and the recruiter's interview pages.

Candidates never see scores, reference answers or feedback; those go to the recruiter's report.
"""
import os

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Application, InterviewSession, Job
from .. import textlimits
from ..web import audit, current_user, templates
from . import engine, invite, voice
from .candidate_context import build_context
from .notice import notice_text

router = APIRouter()
MAX_AUDIO_BYTES = 15 * 1024 * 1024


def _by_token(db: Session, token: str) -> InterviewSession:
    if "\x00" in token:          # an altered link must not match, and PostgreSQL would refuse the search
        raise HTTPException(404)
    s = db.scalar(select(InterviewSession).where(InterviewSession.token == token))
    if not s:
        raise HTTPException(404)
    return s


def _room(token: str) -> RedirectResponse:
    return RedirectResponse(f"/interview/{token}", status_code=303)


# ---------- candidate ----------
@router.get("/interview/{token}", response_class=HTMLResponse)
def interview_room(token: str, request: Request, db: Session = Depends(get_db)):
    s = _by_token(db, token)
    turn = s.turns[-1] if s.turns else None
    return templates.TemplateResponse(request, "interview/room.html", {
        "s": s, "turn": turn, "busy": s.status in engine.BUSY,
        "voice": s.status in ("ready", "awaiting_answer") and voice.available(),
        "max_chars": engine.MAX_ANSWER_CHARS,
        "notice": notice_text(s.personalised),
    })


@router.get("/interview/{token}/status")
def interview_status(token: str, db: Session = Depends(get_db)):
    s = _by_token(db, token)
    return {"status": s.status, "turns": len(s.turns)}


@router.post("/interview/{token}/begin")
def interview_begin(token: str, bg: BackgroundTasks, db: Session = Depends(get_db), agree: str = Form(None)):
    s = _by_token(db, token)
    # No question is generated until the candidate has agreed to the notice on the intro page.
    if s.status == "ready" and agree:
        now = engine._now()
        s.consent_notice, s.consented_at = notice_text(s.personalised), now
        s.status, s.started_at = "preparing", now
        audit(db, f"interview:{s.id}", "interview_started", s.application_id, "candidate agreed to notice")
        db.commit()
        bg.add_task(engine.prepare, s.id)
    return _room(token)


@router.post("/interview/{token}/answer")
def interview_answer(token: str, bg: BackgroundTasks, db: Session = Depends(get_db), answer: str = Form("")):
    s = _by_token(db, token)
    answer = answer.strip()[:engine.MAX_ANSWER_CHARS]
    if s.status == "awaiting_answer" and answer:
        s.turns[-1].answer = answer
        s.status = "evaluating"
        db.commit()
        bg.add_task(engine.evaluate, s.id)
    return _room(token)


@router.post("/interview/{token}/finish")
def interview_finish(token: str, bg: BackgroundTasks, db: Session = Depends(get_db)):
    s = _by_token(db, token)
    if s.status == "awaiting_answer":
        s.status = "summarizing"
        db.commit()
        bg.add_task(engine.summarize, s.id)
    return _room(token)


@router.post("/interview/{token}/retry")
def interview_retry(token: str, bg: BackgroundTasks, db: Session = Depends(get_db)):
    s = _by_token(db, token)
    step = engine.STEPS.get(s.error_step)
    if s.status == "error" and step:
        s.status = {"prepare": "preparing", "evaluate": "evaluating", "summarize": "summarizing"}[s.error_step]
        db.commit()
        bg.add_task(step, s.id)
    return _room(token)


@router.get("/interview/{token}/question.wav")
def interview_question_audio(token: str, db: Session = Depends(get_db)):
    s = _by_token(db, token)
    if s.status != "awaiting_answer":
        raise HTTPException(409)
    try:
        audio = voice.synthesize(s.turns[-1].question)
    except Exception:
        raise HTTPException(503, "Spoken questions are unavailable right now.")
    return Response(audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})


@router.post("/interview/{token}/transcribe")
async def interview_transcribe(token: str, db: Session = Depends(get_db), audio: UploadFile = File(...)):
    s = _by_token(db, token)
    if s.status != "awaiting_answer":
        raise HTTPException(409)
    data = await audio.read()
    if not data or len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(400, "Recording is empty or too long.")
    try:
        text = voice.transcribe(data, audio.filename or "answer.webm", audio.content_type or "audio/webm")
    except Exception:
        return JSONResponse({"error": "Transcription is unavailable right now. Please type your answer."}, status_code=503)
    return {"text": text}


# ---------- recruiter ----------
@router.get("/recruiter/interviews", response_class=HTMLResponse)
def interviews_list(request: Request, db: Session = Depends(get_db), user: str = Depends(current_user)):
    rows = db.scalars(select(InterviewSession).order_by(InterviewSession.id.desc())).all()
    return templates.TemplateResponse(request, "interview/list.html", {"rows": rows})


@router.get("/recruiter/interviews/new", response_class=HTMLResponse)
def interview_new(request: Request, application_id: int = 0, db: Session = Depends(get_db),
                  user: str = Depends(current_user)):
    return _new_form(request, db, application_id)


def _new_form(request: Request, db: Session, application_id: int, typed: dict | None = None, errors: dict | None = None):
    a = db.get(Application, application_id) if application_id else None
    jobs = db.scalars(select(Job).order_by(Job.title)).all()
    return templates.TemplateResponse(request, "interview/new.html", {
        "a": a, "jobs": jobs, "default_company": os.getenv("COMPANY_NAME", "Cloud Reboot"),
        "difficulties": engine.DIFFICULTIES, "typed": typed, "errors": errors})


@router.post("/recruiter/interviews")
def interview_create(request: Request, db: Session = Depends(get_db), user: str = Depends(current_user),
                     application_id: int = Form(0), job_id: int = Form(0),
                     company: str = Form(...), role: str = Form(""),
                     max_questions: int = Form(5), personalise: str = Form(None)):
    company, role = textlimits.clean(company).strip(), textlimits.clean(role).strip()
    if not company:
        raise HTTPException(400)
    errors = textlimits.too_long({"company": (company, textlimits.COMPANY), "role": (role, textlimits.ROLE)})
    if errors:
        typed = {"company": company, "role": role, "job_id": job_id, "max_questions": max_questions,
                 "personalise": bool(personalise)}
        response = _new_form(request, db, application_id, typed, errors)
        response.status_code = 400
        return response
    from .. import claude_client
    if not claude_client.available():   # specs/011: fail at set-up, not halfway through an interview
        raise HTTPException(503, "AI interviews need the Anthropic key (ANTHROPIC_API_KEY).")
    a = db.get(Application, application_id) if application_id else None
    if application_id and not a:
        raise HTTPException(404)
    # Questions come only from an ATS job posting. A linked application supplies its job.
    job = a.job if a else (db.get(Job, job_id) if job_id else None)
    if job is None:
        raise HTTPException(400, "Choose the ATS job this interview is for.")
    # Difficulty comes from the job, never the form, so every candidate for a role gets the same bar.
    difficulty = job.interview_difficulty if job.interview_difficulty in engine.DIFFICULTIES else "medium"
    # Built once, here, and stored: the candidate's page and every later step read the same snapshot.
    context = build_context(a) if (a and personalise) else {}
    s = InterviewSession(token=engine.new_token(), application_id=a.id if a else None,
                         job_id=job.id, company=company, role=(role or job.title),
                         difficulty=difficulty,
                         max_questions=max(1, min(max_questions, 15)), created_by=user,
                         candidate_context=context or None, personalised=bool(context))
    db.add(s)
    db.flush()
    audit(db, user, "interview_created", s.application_id,
          f"interview={s.id} role={s.role} difficulty={difficulty} personalised={str(bool(context)).lower()}")
    db.commit()
    return RedirectResponse(f"/recruiter/interviews/{s.id}", status_code=303)


@router.get("/recruiter/interviews/{interview_id}", response_class=HTMLResponse)
def interview_report(interview_id: int, request: Request, db: Session = Depends(get_db),
                     user: str = Depends(current_user)):
    s = db.get(InterviewSession, interview_id)
    if not s:
        raise HTTPException(404)
    link = str(request.url_for("interview_room", token=s.token))
    a = s.application
    return templates.TemplateResponse(request, "interview/report.html", {
        "s": s, "link": link, "busy": s.status in engine.BUSY,
        "invite_msg": request.query_params.get("invite", ""),
        "can_invite": bool(a and a.candidate and a.candidate.email and a.status == "shortlisted"
                           and s.status == "ready"),
        "sending": invite.sending_enabled(),
    })


@router.post("/recruiter/interviews/{interview_id}/invite")
def interview_invite(interview_id: int, request: Request, db: Session = Depends(get_db),
                     user: str = Depends(current_user), next: str = Form("")):
    s = db.get(InterviewSession, interview_id)
    if not s:
        raise HTTPException(404)
    a = s.application
    if not (a and a.candidate and a.candidate.email):
        raise HTTPException(400, "This interview is not linked to a candidate with an email address.")
    if a.status != "shortlisted":
        raise HTTPException(400, "Shortlist the candidate before inviting them.")
    if s.status != "ready":
        raise HTTPException(400, "This interview has already started.")
    link = f"{invite.base_url(str(request.base_url))}/interview/{s.token}"
    subject, body = invite.build_invitation(s, link)
    # Come back to the candidate page when the button was pressed there (own pages only).
    back = (f"/recruiter/applications/{a.id}" if next == "application"
            else f"/recruiter/interviews/{s.id}")
    try:
        mode = invite.deliver(a.candidate.email, subject, body, s.id)
    except Exception:
        audit(db, user, "interview_invite_failed", s.application_id, f"interview={s.id}")
        db.commit()
        return RedirectResponse(f"{back}?invite=failed", status_code=303)
    s.invited_at, s.invited_to, s.invite_mode = engine._now(), a.candidate.email, mode
    audit(db, user, "interview_invited", s.application_id, f"interview={s.id} mode={mode}")
    db.commit()
    return RedirectResponse(f"{back}?invite={mode}", status_code=303)
