import hashlib
import hmac
import logging
import os
import threading
from contextlib import asynccontextmanager
import secrets
import uuid
from datetime import datetime, timezone
from pathlib import Path

from types import SimpleNamespace
from urllib.parse import quote

from fastapi import FastAPI, Depends, Request, Form, UploadFile, File, BackgroundTasks, HTTPException
from fastapi.responses import RedirectResponse, HTMLResponse, FileResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

from . import ai_calls, brand, phoenix_ui, tracing
from .db import Base, engine, get_db
from .models import Recruiter, Job, Candidate, Application, AuditLog, ProcessingRun, ScreeningFinding, CompositeSkill
from .session_key import session_key
from .web import BASE, NeedLogin, audit, current_user, templates
from .interview.routes import router as interview_router
from .interview.engine import DIFFICULTIES
from .pipeline import is_unfinished, process_application, resume_application
from .llm import llm_available
from . import bulk_upload, candidate_view, fairness_gate, job_autofill, mailer, progress, runs, shortlisting
from .resume_format import format_resume
from .screening import checks_summary
from .screening.base import CHECK_ORDER, CHECKS, KIND_LABELS, check_for_kind
from .screening.notice import build_rejection_notice

UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "uploads"))
UPLOAD_DIR.mkdir(exist_ok=True)
ALLOWED_EXT = {".pdf", ".docx", ".txt"}
MAX_BYTES = 5 * 1024 * 1024

log = logging.getLogger(__name__)
_REMOVED_SETTINGS = ("GROQ_API_KEY", "ATS_GROQ_MODEL", "INTERVIEW_LLM_PROVIDER")


def _startup_processing() -> None:
    """specs/011: checkpoint tables, a note about removed settings, and resuming unfinished runs.

    Runs from the app's startup hook only (never at import), so tests that import the app start nothing.
    Never raises.
    """
    try:
        from .orchestration import checkpoints
        checkpoints.setup()
        from . import skill_library     # specs/012: the composite-skill library starts from the seed
        from .db import SessionLocal
        with SessionLocal() as db:
            if skill_library.seed_if_empty(db):
                db.commit()
        from .pipeline import correct_unfair_rejections
        correct_unfair_rejections()         # specs/016: once, before any unfinished run resumes
        old = [n for n in _REMOVED_SETTINGS if os.getenv(n)]
        if old:
            log.warning("These settings are no longer used (AI now runs on Claude): %s", ", ".join(old))
        resume = os.getenv("ATS_RESUME_ON_STARTUP", "1") != "0"
        # specs/012 FR-024b: the one-time go-live re-score has its own switch (tests turn it off), so turning off
        # resume-on-startup never skips it.
        rollout = os.getenv("ATS_MATCHING_ROLLOUT", "1") != "0"
        fairness = os.getenv("ATS_FAIRNESS_RESCORE", "1") != "0"     # specs/013: once, every job
        if resume or rollout or fairness:
            from .pipeline import fairness_rescore, resume_unfinished, rollout_rescore

            def _background():
                if resume:
                    resume_unfinished()
                if rollout:
                    rollout_rescore()      # once (resumable), re-score open jobs with skill matching
                if fairness:
                    fairness_rescore()
            threading.Thread(target=_background, name="resume-processing", daemon=True).start()
    except Exception:
        log.exception("startup processing hook failed")


@asynccontextmanager
async def _lifespan(_app):
    _startup_processing()
    yield


app = FastAPI(title="ATS", docs_url=None, redoc_url=None, openapi_url=None, lifespan=_lifespan)
app.add_middleware(SessionMiddleware, secret_key=session_key())
app.mount("/static", StaticFiles(directory=str(BASE / "static")), name="static")
SVG_HEADERS = {"Cache-Control": "public, max-age=3600"}


@app.get("/brand/logo.svg", include_in_schema=False)
def brand_logo():
    return Response(brand.wordmark(), media_type="image/svg+xml", headers=SVG_HEADERS)


@app.get("/brand/mark.svg", include_in_schema=False)
def brand_mark():
    return Response(brand.mark(), media_type="image/svg+xml", headers=SVG_HEADERS)


@app.get("/brand/favicon.svg", include_in_schema=False)
def brand_favicon():
    return Response(brand.favicon(False), media_type="image/svg+xml", headers=SVG_HEADERS)


@app.get("/brand/favicon-recruiter.svg", include_in_schema=False)
def brand_favicon_recruiter():
    return Response(brand.favicon(True), media_type="image/svg+xml", headers=SVG_HEADERS)


Base.metadata.create_all(engine)


def _ensure_schema():
    """Add columns introduced after a DB was first created. No-op on fresh DBs."""
    from sqlalchemy import text
    for ddl in ["ALTER TABLE recruiters ADD COLUMN session_version INTEGER DEFAULT 0",
                "ALTER TABLE jobs ADD COLUMN auto_shortlist BOOLEAN DEFAULT 0",
                "ALTER TABLE jobs ADD COLUMN auto_reject BOOLEAN DEFAULT FALSE",
                "ALTER TABLE jobs ADD COLUMN whole_skills JSON",
                "ALTER TABLE applications ADD COLUMN shortlist_state VARCHAR(12) DEFAULT ''",
                "ALTER TABLE applications ADD COLUMN auto_shortlisted_at TIMESTAMP",
                "ALTER TABLE applications ADD COLUMN shortlist_reviewed_by VARCHAR(255) DEFAULT ''",
                "ALTER TABLE applications ADD COLUMN shortlist_reviewed_at TIMESTAMP",
                "ALTER TABLE applications ADD COLUMN shortlist_locked BOOLEAN DEFAULT 0",
                "ALTER TABLE applications ADD COLUMN ai_review TEXT DEFAULT ''",
                "ALTER TABLE jobs ADD COLUMN interview_difficulty VARCHAR(10) DEFAULT 'medium'",
                "ALTER TABLE applications ADD COLUMN source_message_id VARCHAR(255) DEFAULT ''",
                "ALTER TABLE applications ADD COLUMN job_match VARCHAR(8) DEFAULT ''",
                "ALTER TABLE applications ADD COLUMN match_subject VARCHAR(255) DEFAULT ''",
                "ALTER TABLE interview_sessions ADD COLUMN candidate_context JSON",
                "ALTER TABLE interview_sessions ADD COLUMN personalised BOOLEAN DEFAULT 0",
                "ALTER TABLE interview_turns ADD COLUMN competency VARCHAR(200) DEFAULT ''",
                "ALTER TABLE interview_sessions ADD COLUMN job_id INTEGER REFERENCES jobs(id)",
                "ALTER TABLE interview_sessions ADD COLUMN consent_notice TEXT DEFAULT ''",
                "ALTER TABLE interview_sessions ADD COLUMN consented_at TIMESTAMP",
                "ALTER TABLE interview_sessions ADD COLUMN invited_at TIMESTAMP",
                "ALTER TABLE interview_sessions ADD COLUMN invited_to VARCHAR(255) DEFAULT ''",
                "ALTER TABLE applications ADD COLUMN decision_source VARCHAR(20) DEFAULT ''",
                "ALTER TABLE applications ADD COLUMN rejection_state VARCHAR(30) DEFAULT ''",
                "ALTER TABLE applications ADD COLUMN auto_rejected_at TIMESTAMP",
                "ALTER TABLE applications ADD COLUMN rejection_reviewed_by VARCHAR(255) DEFAULT ''",
                "ALTER TABLE applications ADD COLUMN rejection_reviewed_at TIMESTAMP",
                "ALTER TABLE applications ADD COLUMN screening_locked BOOLEAN DEFAULT 0",
                "ALTER TABLE applications ADD COLUMN notice_sent_at TIMESTAMP",
                "ALTER TABLE applications ADD COLUMN notice_mode VARCHAR(10) DEFAULT ''",
                "ALTER TABLE applications ADD COLUMN screened_at TIMESTAMP",
                "ALTER TABLE applications ADD COLUMN screening_status VARCHAR(20) DEFAULT ''",
                "ALTER TABLE applications ADD COLUMN doc_meta JSON",
                "ALTER TABLE applications ADD COLUMN shingles JSON",
                "ALTER TABLE applications ADD COLUMN person_key VARCHAR(255) DEFAULT ''",
                "ALTER TABLE interview_sessions ADD COLUMN invite_mode VARCHAR(10) DEFAULT ''",
                "ALTER TABLE applications ADD COLUMN screening_checks JSON",
                "ALTER TABLE applications ADD COLUMN pipeline JSON",
                "ALTER TABLE applications ADD COLUMN processing_run_id INTEGER",
                "ALTER TABLE jobs ADD COLUMN proctoring_level VARCHAR(10) DEFAULT 'standard'",
                "ALTER TABLE jobs ADD COLUMN verification_questions INTEGER DEFAULT 2",
                "ALTER TABLE interview_sessions ADD COLUMN proctoring_level VARCHAR(10) DEFAULT ''",
                "ALTER TABLE interview_sessions ADD COLUMN verification_planned INTEGER DEFAULT 0",
                "ALTER TABLE interview_sessions ADD COLUMN verification_note VARCHAR(200) DEFAULT ''",
                "ALTER TABLE interview_sessions ADD COLUMN proctoring_consent_text TEXT DEFAULT ''",
                "ALTER TABLE interview_sessions ADD COLUMN proctoring_consented_at TIMESTAMP",
                "ALTER TABLE interview_sessions ADD COLUMN proctoring_waived_by VARCHAR(255) DEFAULT ''",
                "ALTER TABLE interview_sessions ADD COLUMN proctoring_waiver_reason VARCHAR(300) DEFAULT ''",
                "ALTER TABLE interview_sessions ADD COLUMN integrity_rating VARCHAR(20) DEFAULT ''",
                "ALTER TABLE interview_sessions ADD COLUMN integrity_score INTEGER DEFAULT 0",
                "ALTER TABLE interview_turns ADD COLUMN kind VARCHAR(15) DEFAULT 'skill'",
                "ALTER TABLE interview_turns ADD COLUMN claim TEXT DEFAULT ''",
                "ALTER TABLE interview_turns ADD COLUMN verification JSON",
                "ALTER TABLE applications ADD COLUMN trace_id VARCHAR(32) DEFAULT ''",
                "ALTER TABLE applications ADD COLUMN trace_span_id VARCHAR(16) DEFAULT ''",
                "ALTER TABLE applications ADD COLUMN uploaded_by VARCHAR(255) DEFAULT ''",
                "ALTER TABLE applications ADD COLUMN processing_state VARCHAR(16) DEFAULT ''",
                "ALTER TABLE applications ADD COLUMN match_data JSON",
                "ALTER TABLE candidates ADD COLUMN consider_other_roles BOOLEAN DEFAULT 0",
                "ALTER TABLE candidates ADD COLUMN consider_other_roles_at TIMESTAMP",
                "ALTER TABLE jobs ADD COLUMN threshold_review_due BOOLEAN DEFAULT 0",
                "ALTER TABLE candidates ADD COLUMN consent_basis VARCHAR(20) DEFAULT ''"]:
        try:
            with engine.begin() as conn:
                conn.execute(text(ddl))
        except Exception:
            pass  # column already exists


_ensure_schema()
ai_calls.prune(180)  # telemetry for /recruiter/quality; never raises
tracing.setup()  # OpenTelemetry traces when ATS_TRACING_ENDPOINT is set (specs/006); never raises


def _bootstrap_recruiter():
    email, pw = os.getenv("ADMIN_EMAIL", "").strip().lower(), os.getenv("ADMIN_PASSWORD", "")
    if not email or len(pw) < 8:
        return
    from .db import SessionLocal
    with SessionLocal() as db:
        if not db.scalar(select(Recruiter).where(Recruiter.email == email)):
            db.add(Recruiter(email=email, password_hash=hash_pw(pw)))
            db.commit()


def hash_pw(pw: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 200_000)
    return salt.hex() + "$" + h.hex()


def check_pw(pw: str, stored: str) -> bool:
    salt_hex, h = stored.split("$")
    return hmac.compare_digest(hash_pw(pw, bytes.fromhex(salt_hex)).split("$")[1], h)


_bootstrap_recruiter()


@app.exception_handler(NeedLogin)
def _need_login(request, exc):
    return RedirectResponse("/recruiter/login", status_code=303)


app.include_router(interview_router)


def csv_list(s: str) -> list[str]:
    return [x.strip() for x in s.split(",") if x.strip()]


# ---------- public careers site ----------
@app.get("/", response_class=HTMLResponse)
def careers(request: Request, db: Session = Depends(get_db)):
    jobs = db.scalars(select(Job).where(Job.is_open == True).order_by(Job.id)).all()  # noqa: E712
    return templates.TemplateResponse(request, "careers.html", {"jobs": jobs})


@app.get("/jobs/{job_id}", response_class=HTMLResponse)
def job_page(job_id: int, request: Request, db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if not job or not job.is_open:
        raise HTTPException(404)
    return templates.TemplateResponse(request, "job.html", {"job": job, "done": request.query_params.get("done")})


def _record_other_roles_choice(db, cand: Candidate, ticked: bool, created: bool) -> None:
    """specs/012 FR-024a: the careers form's optional "consider me for other roles" choice; the latest decides.

    The time of every change is stored (a withdrawal too) and each change is audited (actor "candidate", no
    email). The form is unauthenticated, so it may withdraw consent on an existing candidate but may grant it only
    on a candidate this request created or one who came in through the careers form; a candidate who arrived by
    email or recruiter upload is never opted in by someone else typing their address (privacy-1).
    """
    before = bool(cand.consider_other_roles)
    if ticked and not before and not created and (cand.consent_basis or "") != "careers_form":
        return
    if ticked == before and not created:
        return
    cand.consider_other_roles = ticked
    cand.consider_other_roles_at = datetime.now(timezone.utc)
    if ticked != before:
        audit(db, "candidate", "other_roles_consent_given" if ticked else "other_roles_consent_withdrawn",
              detail=f"candidate={cand.id} via=careers_form")


@app.post("/jobs/{job_id}/apply")
async def apply(job_id: int, bg: BackgroundTasks, db: Session = Depends(get_db),
                name: str = Form(...), email: str = Form(...), phone: str = Form(""),
                consent: str = Form(None), consider_other_roles: str = Form(None),
                resume: UploadFile = File(...)):
    job = db.get(Job, job_id)
    if not job or not job.is_open:
        raise HTTPException(404)
    if not consent:
        raise HTTPException(400, "Consent is required to apply.")
    ext = Path(resume.filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, "Resume must be PDF, DOCX or TXT.")
    data = await resume.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(400, "Resume too large (max 5 MB).")
    path = UPLOAD_DIR / f"{uuid.uuid4().hex}{ext}"
    path.write_bytes(data)

    cand = db.scalar(select(Candidate).where(Candidate.email == email))
    created = cand is None
    if created:
        cand = Candidate(name=name, email=email, phone=phone, consent=True, consent_basis="careers_form")
        db.add(cand)
        db.flush()
    _record_other_roles_choice(db, cand, bool(consider_other_roles), created)
    dup = db.scalar(select(Application).where(Application.job_id == job.id,
                                              Application.candidate_id == cand.id))
    if dup:
        path.unlink(missing_ok=True)
        db.commit()            # FR-024a: a withdrawal on a repeat application to the same job still counts
        return RedirectResponse(f"/jobs/{job.id}?done=dup", status_code=303)
    application = Application(job_id=job.id, candidate_id=cand.id, resume_path=str(path))
    progress.init(application)
    db.add(application)
    db.commit()
    bg.add_task(process_application, application.id)
    return RedirectResponse(f"/jobs/{job.id}?done=1", status_code=303)


# ---------- recruiter auth ----------
@app.get("/recruiter/login", response_class=HTMLResponse)
def login_form(request: Request):
    return templates.TemplateResponse(request, "login.html", {"error": None})


@app.post("/recruiter/login")
def login(request: Request, db: Session = Depends(get_db), email: str = Form(...), password: str = Form(...)):
    r = db.scalar(select(Recruiter).where(Recruiter.email == email))
    if not r or not check_pw(password, r.password_hash):
        return templates.TemplateResponse(request, "login.html", {"error": "Invalid credentials"}, status_code=401)
    request.session["user"] = r.email
    request.session["v"] = r.session_version or 0
    return RedirectResponse("/recruiter", status_code=303)


@app.get("/recruiter/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/", status_code=303)


# ---------- recruiter tool ----------
FETCH_DEFAULT_LIMIT, FETCH_MAX_LIMIT = 10, 100
FETCH_ERRORS = {  # specs/009 FR-012: shown in the fetch panel, never audited (nothing was fetched)
    "no_open_jobs": "There are no open jobs to fetch applicants for.",
    "job_closed": "That job is no longer open. Pick another job.",
    "bad_limit": "Enter a whole number of applicants from 1 to 100.",
}


@app.post("/recruiter/fetch-email")
def fetch_email(bg: BackgroundTasks, db: Session = Depends(get_db), user: str = Depends(current_user),
                job: str = Form("all"), limit: str = Form(str(FETCH_DEFAULT_LIMIT))):
    """Start pulling new resumes from the hiring mailbox for one open job (or all), up to `limit` new applicants.

    Checked before the mailbox is touched (specs/009). The work runs in the background as a tracked run; the
    recruiter lands on a page that shows each stage.
    """
    def refuse(code):
        return RedirectResponse(f"/recruiter?fetch_error={code}", status_code=303)

    open_jobs = db.scalars(select(Job).where(Job.is_open == True).order_by(Job.id)).all()  # noqa: E712
    if not open_jobs:
        return refuse("no_open_jobs")
    job_id, job_title = None, "All open jobs"
    if (job or "all").strip() != "all":
        try:
            chosen = db.get(Job, int(job))
        except (TypeError, ValueError):
            chosen = None
        if chosen is None or not chosen.is_open:
            return refuse("job_closed")
        job_id, job_title = chosen.id, chosen.title
    try:
        n = int((limit or "").strip())
    except ValueError:
        return refuse("bad_limit")
    if not 1 <= n <= FETCH_MAX_LIMIT:
        return refuse("bad_limit")
    run, created = runs.start(db, user, job_id=job_id, job_title=job_title, limit=n)
    if created:
        bg.add_task(runs.run_mailbox, run.id)
    return RedirectResponse(f"/recruiter/runs/{run.id}", status_code=303)


UPLOAD_ERRORS = {  # specs/010 FR-017: shown in the upload panel, never audited (nothing was stored)
    "no_open_jobs": "There are no open jobs to upload resumes for.",
    "job_closed": "That job is no longer open. Pick another job.",
    "no_files": "Pick a resume file or a folder of resumes.",
    "too_many": "Upload at most 200 files at a time.",
    "no_confirm": "Confirm you have the right to process these resumes.",
}


@app.post("/recruiter/upload-resumes")
async def upload_resumes(request: Request, bg: BackgroundTasks, db: Session = Depends(get_db),
                         user: str = Depends(current_user)):
    """Run a folder or files of resumes through the pipeline for one open job (specs/010).

    Everything is checked before anything is stored. Accepted files are staged in the request (the browser upload
    ends with it); the background run ingests and scores them and the recruiter lands on its progress page.
    """
    form = await request.form(max_files=1000)
    job_raw, back = (form.get("job") or "").strip(), (form.get("back") or "").strip()

    def refuse(code):
        if back == "job" and job_raw.isdigit():
            return RedirectResponse(f"/recruiter/jobs/{int(job_raw)}?upload_error={code}", status_code=303)
        return RedirectResponse(f"/recruiter?upload_error={code}", status_code=303)

    if not db.scalar(select(func.count()).select_from(Job).where(Job.is_open == True)):  # noqa: E712
        return refuse("no_open_jobs")
    chosen = db.get(Job, int(job_raw)) if job_raw.isdigit() else None
    if chosen is None or not chosen.is_open:
        return refuse("job_closed")
    files = [f for f in form.getlist("files") if hasattr(f, "read") and (f.filename or "")]
    named = [f for f in files if not bulk_upload.is_hidden(f.filename)]
    if not named:
        return refuse("no_files")
    if len(named) > bulk_upload.MAX_FILES:
        return refuse("too_many")
    if not form.get("confirm"):
        return refuse("no_confirm")
    items = bulk_upload.sort_files([(f.filename, await f.read()) for f in named])
    bulk_upload.stage(items)
    run = runs.start_upload(db, user, chosen, items)
    bg.add_task(runs.run_upload, run.id)
    return RedirectResponse(f"/recruiter/runs/{run.id}", status_code=303)


@app.get("/recruiter/runs/{run_id}", response_class=HTMLResponse)
def run_page(run_id: int, request: Request, partial: int = 0, db: Session = Depends(get_db),
             user: str = Depends(current_user)):
    run = db.get(ProcessingRun, run_id)
    if not run:
        raise HTTPException(404)
    ctx = {"run": runs.view(db, run), "summary": runs.summary_line(run), "stage_labels": progress.STAGE_LABELS,
           "stages": progress.STAGES}
    name = "run_body.html" if partial else "run.html"
    return templates.TemplateResponse(request, name, ctx)


@app.get("/recruiter/runs/{run_id}/status")
def run_status(run_id: int, db: Session = Depends(get_db), user: str = Depends(current_user)):
    run = db.get(ProcessingRun, run_id)
    if not run:
        raise HTTPException(404)
    v = runs.view(db, run)
    for it in v["items"]:
        it.pop("stage_list", None)
    return v


@app.get("/recruiter/applications/{app_id}/pipeline")
def application_pipeline(app_id: int, db: Session = Depends(get_db), user: str = Depends(current_user)):
    a = db.get(Application, app_id)
    if not a:
        raise HTTPException(404)
    return {"stages": {s["key"]: {k: v for k, v in s.items() if k != "key" and v not in (None, "")}
                       for s in progress.stages_view(a)},
            "finished": progress.finished(a)}


@app.get("/recruiter", response_class=HTMLResponse)
def dashboard(request: Request, q: str = "", fetched: str = "", fetch_error: str = "", upload_error: str = "",
              db: Session = Depends(get_db),
              user: str = Depends(current_user)):
    jobs = db.scalars(select(Job).order_by(Job.id)).all()
    stats = {}
    for j in jobs:
        apps = j.applications
        stats[j.id] = {
            "total": len(apps),
            "to_review": sum(1 for a in apps if a.auto_status == "review" and not a.decided_by_human),
            "reject_queue": sum(1 for a in apps if a.auto_status == "reject" and not a.decided_by_human),
        }
    # Application search across all jobs: candidate name/email, role title, parsed skills.
    query = q.strip()
    results = None
    if query:
        ql = query.lower()

        def matches(a):
            hay = [a.candidate.name, a.candidate.email, a.job.title]
            hay += (a.parsed or {}).get("skills") or []
            return any(ql in (h or "").lower() for h in hay)

        results = sorted((a for a in db.scalars(select(Application)).all() if matches(a)),
                         key=lambda a: (a.score is None, -(a.score or 0)))
    return templates.TemplateResponse(request, "dashboard.html",
                                      {"jobs": jobs, "stats": stats, "user": user,
                                       "llm_ok": llm_available(), "demo_mode": demo_mode(), "q": query, "results": results,
                                       "fetched": fetched,
                                       "open_jobs": [j for j in jobs if j.is_open],
                                       "fetch_error": FETCH_ERRORS.get(fetch_error, ""),
                                       "upload_error": UPLOAD_ERRORS.get(upload_error, ""),
                                       "fetch_limit": FETCH_DEFAULT_LIMIT, "fetch_max": FETCH_MAX_LIMIT,
                                       "awaiting": db.scalar(select(func.count()).select_from(Application).where(
                                           Application.rejection_state == "awaiting_confirmation")),
                                       "shortlisted_total": db.scalar(select(func.count()).select_from(Application).where(
                                           Application.status == "shortlisted")),
                                       "shortlisted_unconfirmed": db.scalar(select(func.count()).select_from(Application).where(
                                           Application.shortlist_state == "auto", Application.status == "shortlisted"))})


def demo_mode() -> bool:
    """ATS_DEMO_MODE=1 turns on "Reset to demo data". Never set it where real candidates are stored."""
    return os.getenv("ATS_DEMO_MODE", "0") == "1"


def _run_seed():
    # Imported lazily: seed.py imports this module, so a top-level import would be circular.
    import seed
    seed.main()


@app.post("/recruiter/seed-demo")
def seed_demo(bg: BackgroundTasks, db: Session = Depends(get_db), user: str = Depends(current_user),
              confirm: str = Form("")):
    """Load the demo data from seed.py, replacing all jobs and candidates. Exists only with ATS_DEMO_MODE=1 and needs
    explicit confirmation. Recruiter logins and the audit trail are kept."""
    if not demo_mode():
        raise HTTPException(404)
    if confirm != "RESET":
        raise HTTPException(400, "Type RESET to confirm")
    audit(db, user, "demo_reset")
    db.commit()
    bg.add_task(_run_seed)
    return RedirectResponse("/recruiter?seeding=1", status_code=303)


def _job_form_values(job: Job | None = None) -> dict:
    """Display values for job_form.html: from a saved job (Edit) or the defaults (New)."""
    if job:
        return {"title": job.title or "", "location": job.location or "", "description": job.description or "",
                "is_open": bool(job.is_open), "required_skills": ", ".join(job.required_skills or []),
                "nice_skills": ", ".join(job.nice_skills or []), "knockouts": ", ".join(job.knockouts or []),
                "min_years": f"{job.min_years or 0:g}", "education_level": job.education_level or "",
                "shortlist_threshold": f"{job.shortlist_threshold:g}", "reject_threshold": f"{job.reject_threshold:g}",
                "auto_shortlist": bool(job.auto_shortlist), "use_llm": bool(job.use_llm),
                "auto_reject": bool(job.auto_reject),
                "interview_difficulty": job.interview_difficulty or "medium",
                "whole_skills": list(job.whole_skills or [])}
    return {"whole_skills": [], "title": "", "location": "", "description": "", "is_open": True, "required_skills": "",
            "nice_skills": "", "knockouts": "", "min_years": "0", "education_level": "",
            "shortlist_threshold": "70", "reject_threshold": "35", "auto_shortlist": False, "auto_reject": False,
            "use_llm": False,
            "interview_difficulty": "medium"}


SKILL_FIELDS = (("required_skills", "Required"), ("nice_skills", "Nice-to-have"), ("knockouts", "Must-have"))


def _panel_posted(sk_key, sk_name, sk_components, sk_orig_name, sk_orig_components, sk_proposed, sk_alts) -> dict:
    """The "Skills as matched" panel as posted by the job form (specs/012 FR-004): folded key -> row."""
    from . import skill_library
    out = {}
    for row in zip(sk_key, sk_name, sk_components, sk_orig_name, sk_orig_components, sk_proposed, sk_alts):
        key = skill_library.fold(row[0])
        if key:
            out[key] = {"key": key, "name": row[1].strip(), "components": csv_list(row[2]),
                        "orig_name": row[3].strip(), "orig_components": csv_list(row[4]),
                        "proposed": row[5] == "1", "alt_names": csv_list(row[6])}
    return out


def _skill_panel(db, v: dict, posted: dict | None = None) -> list[dict]:
    """specs/012 FR-004: the job's skills as library composites for the "Skills as matched" panel, editable before
    the job is saved. Names resolve through the library's alternative names. `posted` carries the recruiter's
    unsaved edits and composites proposed by Fill the form, which are added to the library only on Save job."""
    from . import skill_library
    posted = posted or {}
    out, seen = [], set()
    for field, label in SKILL_FIELDS:
        for raw in csv_list(v.get(field, "")):
            row = skill_library.lookup(db, raw)
            key = row.key if row else skill_library.fold(raw)
            if not key or key in seen:
                continue
            seen.add(key)
            p = posted.get(key)
            if row is not None:
                e = {"key": key, "name": row.name, "components": list(row.components or []),
                     "alt_names": list(row.alt_names or []), "in_library": True, "new": not row.reviewed,
                     "proposed": False}
                e["orig_name"], e["orig_components"] = e["name"], e["components"]
                if p and not p["proposed"]:
                    e.update(name=p["name"] or e["name"], components=p["components"],
                             orig_name=p["orig_name"], orig_components=p["orig_components"])
            elif p and p["proposed"]:
                e = {**p, "in_library": False, "new": True}
            else:
                e = {"key": key, "name": raw, "components": [], "alt_names": [], "in_library": False, "new": False,
                     "proposed": False, "orig_name": raw, "orig_components": []}
            e["kind"] = label
            out.append(e)
    _mark_narrowed(db, out, v)
    return out


def _mark_narrowed(db, panel: list[dict], v: dict) -> None:
    """specs/013 FR-011: what each family counts without, ignoring the recruiter's undo (which is the checkbox)."""
    from . import skill_library

    def keys(label):
        return [e["key"] for e in panel if e["kind"] == label]

    preview = SimpleNamespace(required_skills=keys("Required"), nice_skills=keys("Nice-to-have"),
                              knockouts=keys("Must-have"), whole_skills=[])
    composites = skill_library.job_composites(db, preview)
    names = {e["key"]: e["name"] for e in panel}
    for e in panel:
        c = composites.get(e["key"]) or {}
        listed = c.get("listed_parts") if e["kind"] != "Must-have" else []
        e["counted_without"] = [names.get(k, k) for k in listed or []]
        e["dropped"] = bool(listed) and bool(c.get("dropped"))
        e["whole"] = e["key"] in (v.get("whole_skills") or [])


def _preview_skill_keys(db, v: dict, fields: list[str], user: str) -> dict:
    """Gate 1 for Fill the form (specs/012), as a preview only: the skill names become library keys and any new
    composite the AI proposes is returned (key -> definition) for the panel, but nothing is kept in the shared
    library until Save job (privacy-6). One AI call for all fields; the library is only read while it runs."""
    from . import skill_library
    proposed = {}
    fields = [f for f in fields if v.get(f)]
    if not fields:
        return proposed
    if skill_library.seed_if_empty(db):
        db.commit()                     # the starting library is kept; only this preview's additions are not
    db.rollback()
    before = {c.key: (list(c.alt_names or []), list(c.components or []), c.reviewed, c.name)
              for c in db.query(CompositeSkill).all()}
    touched: set = set()
    try:
        keys = skill_library.normalize_fields(db, {f: csv_list(v[f]) for f in fields}, actor=user)
        touched = {k for f in fields for k in keys[f]}
        for c in skill_library.composites_for(db, [k for f in fields for k in keys[f]]):
            if c["key"] not in before and db.query(CompositeSkill.id).filter_by(key=c["key"]).first():
                proposed[c["key"]] = {"key": c["key"], "name": c["name"], "components": c["components"],
                                      "alt_names": c["alt_names"], "orig_name": c["name"],
                                      "orig_components": c["components"], "proposed": True}
        for f in fields:
            v[f] = ", ".join(keys[f])
    finally:
        db.rollback()
        # normalize() may have committed its library writes on its own (a released SQLite savepoint): undo them,
        # only for this preview's skills, so a colleague's save meanwhile is never touched.
        changed = False
        for c in (db.query(CompositeSkill).filter(CompositeSkill.key.in_(list(touched))).all() if touched else []):
            old = before.get(c.key)
            if old is None:
                db.delete(c)
                changed = True
            elif (list(c.alt_names or []), list(c.components or []), c.reviewed, c.name) != old:
                c.alt_names, c.components, c.reviewed, c.name = old
                changed = True
        if changed:
            db.commit()
    return proposed


def _apply_panel_edits(db, user: str, typed_keys: set, posted: dict) -> None:
    """On Save job: add the composites Fill the form proposed and apply the recruiter's edits to the library.
    Only skills still in the job's fields count. Audited (skill_library_added, skill_library_edited)."""
    from . import skill_library
    before = skill_library.entries(db)
    for key, p in posted.items():
        if key not in typed_keys:
            continue
        row = db.query(CompositeSkill).filter_by(key=key).first()
        comps = [skill_library.fold(c) for c in p["components"] if skill_library.fold(c)]
        edited = (p["name"] != p["orig_name"]
                  or comps != [skill_library.fold(c) for c in p["orig_components"] if skill_library.fold(c)])
        if p["proposed"]:
            if row is None:
                after = {**before, key: {"name": p["name"] or key, "alt_names": list(p["alt_names"]),
                                         "components": comps}}
                problems = skill_library.new_problems(before, after, key)
                if problems:
                    raise ValueError(problems[0])
                db.add(CompositeSkill(key=key, name=p["name"] or key,
                                      alt_names=sorted({skill_library.fold(a) for a in p["alt_names"]} - {key, ""}),
                                      components=list(dict.fromkeys(comps))[:skill_library.MAX_COMPONENTS],
                                      source="job", reviewed=edited))
                audit(db, user, "skill_library_added", detail=key)
            continue
        if row is not None and edited:
            skill_library.update(db, key, p["name"], list(row.alt_names or []), comps, actor=user)


def _job_form(request: Request, job: Job | None, v: dict, db=None, posted: dict | None = None, **extra):
    return templates.TemplateResponse(request, "job_form.html", {
        "job": job, "v": v, "lock": fairness_gate.check(), "llm_ok": llm_available(), "difficulties": DIFFICULTIES,
        "autofill_ok": job_autofill.available(), "source_text": "", "autofill": None,
        "skill_panel": _skill_panel(db, v, posted) if db is not None else [], **extra})


@app.get("/recruiter/jobs/new", response_class=HTMLResponse)
def job_new(request: Request, db: Session = Depends(get_db), user: str = Depends(current_user)):
    return _job_form(request, None, _job_form_values(), db=db)


@app.get("/recruiter/jobs/{job_id}/edit", response_class=HTMLResponse)
def job_edit(job_id: int, request: Request, db: Session = Depends(get_db), user: str = Depends(current_user)):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(404)
    return _job_form(request, job, _job_form_values(job), db=db)


AUTOFILL_FAIL = {"failed", "rate_limited", "unreadable"}


@app.post("/recruiter/jobs/autofill", response_class=HTMLResponse)
def job_autofill_route(request: Request, db: Session = Depends(get_db), user: str = Depends(current_user),
                       source_text: str = Form(""), job_id: int = Form(0), title: str = Form(""),
                       location: str = Form(""), description: str = Form(""), required_skills: str = Form(""),
                       nice_skills: str = Form(""), knockouts: str = Form(""), min_years: str = Form("0"),
                       education_level: str = Form(""), shortlist_threshold: str = Form("70"),
                       reject_threshold: str = Form("35"), use_llm: str = Form(None), is_open: str = Form(None),
                       interview_difficulty: str = Form("medium"), auto_shortlist: str = Form(None),
                       auto_reject: str = Form(None),
                       sk_key: list[str] = Form([]), sk_name: list[str] = Form([]),
                       sk_components: list[str] = Form([]), sk_orig_name: list[str] = Form([]),
                       sk_orig_components: list[str] = Form([]), sk_proposed: list[str] = Form([]),
                       sk_alts: list[str] = Form([])):
    """Fill the empty New job fields from pasted text (specs/008). Never creates or changes a job, and never adds
    to the shared skill library (specs/012): composites it proposes are shown and added only on Save job."""
    posted = _panel_posted(sk_key, sk_name, sk_components, sk_orig_name, sk_orig_components, sk_proposed, sk_alts)
    if job_id:
        raise HTTPException(400, "Autofill is only available for a new job.")
    v = {"title": title, "location": location, "description": description, "is_open": bool(is_open),
         "required_skills": required_skills, "nice_skills": nice_skills, "knockouts": knockouts,
         "min_years": min_years, "education_level": education_level,
         "shortlist_threshold": shortlist_threshold, "reject_threshold": reject_threshold,
         "auto_shortlist": bool(auto_shortlist), "auto_reject": bool(auto_reject), "use_llm": bool(use_llm),
         "interview_difficulty": interview_difficulty if interview_difficulty in DIFFICULTIES else "medium"}
    filled, truncated = [], False
    if not job_autofill.available():
        state = "unavailable"
    elif job_autofill.word_count(source_text) < job_autofill.MIN_WORDS:
        state = "too_short"
    else:
        result = job_autofill.extract_job_fields(source_text)
        truncated = result.truncated
        if result.outcome == "ok":
            v, filled = job_autofill.merge(v, result.fields)
            state = "filled" if filled else "nothing_found"
            # Gate 1 (specs/012): the AI-filled skills as shared-library composites, as a preview (FR-004).
            posted.update(_preview_skill_keys(db, v, [f for f, _ in SKILL_FIELDS if f in filled], user))
        else:
            state = "failed"
    audit(db, user, "job_autofill", detail=f"{state}; filled: {', '.join(filled) or 'none'}")
    db.commit()
    return _job_form(request, None, v, db=db, posted=posted, source_text=source_text,
                     autofill={"state": state, "filled": filled, "truncated": truncated,
                               "labels": [job_autofill.LABELS[f] for f in filled]})


@app.post("/recruiter/jobs/save")
def job_save(request: Request, db: Session = Depends(get_db), user: str = Depends(current_user),
             job_id: int = Form(0), title: str = Form(...), description: str = Form(""),
             location: str = Form(""), required_skills: str = Form(""), nice_skills: str = Form(""),
             min_years: float = Form(0), education_level: str = Form(""), knockouts: str = Form(""),
             shortlist_threshold: float = Form(70), reject_threshold: float = Form(35),
             use_llm: str = Form(None), is_open: str = Form(None),
             interview_difficulty: str = Form("medium"), auto_shortlist: str = Form(None),
             auto_reject: str = Form(None),
             sk_key: list[str] = Form([]), sk_name: list[str] = Form([]),
             sk_components: list[str] = Form([]), sk_orig_name: list[str] = Form([]),
             sk_orig_components: list[str] = Form([]), sk_proposed: list[str] = Form([]),
             sk_alts: list[str] = Form([]), whole_skills: list[str] = Form([])):
    if interview_difficulty not in DIFFICULTIES:
        raise HTTPException(400, "Choose easy, medium or hard.")
    job = db.get(Job, job_id) if job_id else Job()
    if job is None:
        raise HTTPException(404)

    def form_again(status: int, **extra):
        """The form with what was typed, when nothing is saved."""
        v = {"title": title, "location": location, "description": description, "is_open": bool(is_open),
             "required_skills": required_skills, "nice_skills": nice_skills, "knockouts": knockouts,
             "min_years": f"{min_years:g}", "education_level": education_level,
             "shortlist_threshold": f"{shortlist_threshold:g}", "reject_threshold": f"{reject_threshold:g}",
             "auto_shortlist": bool(auto_shortlist), "auto_reject": bool(auto_reject), "use_llm": bool(use_llm),
             "interview_difficulty": interview_difficulty, "whole_skills": whole_skills}
        posted = _panel_posted(sk_key, sk_name, sk_components, sk_orig_name, sk_orig_components, sk_proposed, sk_alts)
        response = _job_form(request, db.get(Job, job_id) if job_id else None, v, db=db, posted=posted, **extra)
        response.status_code = status
        return response

    # Refused before anything is written or any AI call is made.
    lock = fairness_gate.check()
    if auto_shortlist and lock.locked:
        audit(db, user, "job_auto_shortlist_refused", detail=f"{title}: {lock.state}"[:300])
        db.commit()
        return form_again(409, lock_refused=True)
    from . import skill_library
    # FR-004: first the recruiter's panel edits and the composites Fill the form proposed go into the library
    # (audited), only for skills still in the form.
    raw = {"required_skills": csv_list(required_skills), "nice_skills": csv_list(nice_skills),
           "knockouts": csv_list(knockouts)}
    typed_keys = set()
    for name in [x for names in raw.values() for x in names]:
        row = skill_library.lookup(db, name)
        typed_keys.add(row.key if row else skill_library.fold(name))
    posted = _panel_posted(sk_key, sk_name, sk_components, sk_orig_name, sk_orig_components, sk_proposed, sk_alts)
    try:
        _apply_panel_edits(db, user, typed_keys, posted)
    except ValueError as e:                       # specs/013 FR-007: a change that would nest skills saves nothing
        db.rollback()
        audit(db, user, "skill_change_refused", detail=f"job form: {e}"[:300])
        db.commit()
        return form_again(200, skill_error=str(e))
    db.commit()
    # Gate 1 (specs/012): store library keys; unknown names get a composite (AI) or stay as typed. Committed before
    # the job is changed, so the write lock is never held across a Claude call (library-07).
    keys = skill_library.normalize_fields(db, raw, actor=user)     # one AI call; library writes after it
    db.commit()
    job.title, job.description, job.location = title, description, location
    job.required_skills, job.nice_skills, job.knockouts = (keys["required_skills"], keys["nice_skills"],
                                                           keys["knockouts"])
    job.min_years, job.education_level = min_years, education_level
    scored = keys["required_skills"] + keys["nice_skills"]
    kept = [k for k in dict.fromkeys(skill_library.fold(w) for w in whole_skills) if k in scored]
    was = list(job.whole_skills or [])
    if kept != was:                               # specs/013 FR-011: the recruiter's undo of a narrowing
        audit(db, user, "job_whole_skill_kept", detail=f"{title}: on={kept} off={[k for k in was if k not in kept]}"[:300])
    job.whole_skills = kept
    job.threshold_review_due = False   # FR-021a: saving the job is the threshold review
    job.shortlist_threshold, job.reject_threshold = shortlist_threshold, reject_threshold
    job.use_llm, job.is_open = bool(use_llm), bool(is_open)
    if bool(auto_shortlist) != bool(job.auto_shortlist):
        audit(db, user, "job_auto_shortlist_changed", detail=f"{title}: {'on' if auto_shortlist else 'off'}")
    job.auto_shortlist = bool(auto_shortlist)
    if bool(auto_reject) != bool(job.auto_reject):       # specs/016 FR-008
        audit(db, user, "job_auto_reject_changed", detail=f"{title}: {'on' if auto_reject else 'off'}")
    job.auto_reject = bool(auto_reject)
    job.interview_difficulty = interview_difficulty
    db.add(job)
    audit(db, user, "job_saved", detail=title)
    db.commit()
    return RedirectResponse(f"/recruiter/jobs/{job.id}", status_code=303)


@app.get("/recruiter/jobs/{job_id}", response_class=HTMLResponse)
def job_candidates(job_id: int, request: Request, view: str = "all", upload_error: str = "",
                   db: Session = Depends(get_db), user: str = Depends(current_user)):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(404)
    filters = candidate_view.parse_filters(request.query_params, job)
    facts = {a.id: candidate_view.facts(a) for a in job.applications}
    apps, _ = candidate_view.apply_filters(job.applications, filters, facts)
    human = lambda a: not a.decided_by_human  # noqa: E731
    in_view = {
        "all": lambda a: True,
        "review": lambda a: a.auto_status == "review" and human(a),
        "reject_queue": lambda a: a.auto_status == "reject" and human(a),
        "shortlisted": lambda a: a.status == "shortlisted",
        "hold": lambda a: a.status == "hold",
        "rejected": lambda a: a.status == "rejected",
    }
    view = view if view in in_view else "all"
    counts = {k: sum(1 for a in apps if keep(a)) for k, keep in in_view.items()}     # follow the filters
    pool = [a for a in job.applications if in_view[view](a)]
    hidden = candidate_view.apply_filters(pool, filters, facts)[1]
    apps = [a for a in apps if in_view[view](a)]
    return templates.TemplateResponse(request, "candidates.html", {"job": job, "apps": apps, "view": view, "counts": counts,
                                                                   "facts": facts, "filters": filters,
                                                                   "skill_keys": candidate_view.job_skill_keys(job),
                                                                   "total": len(pool), "hidden": hidden,
                                                                   "upload_error": UPLOAD_ERRORS.get(upload_error, ""),
                                                                   "past_fit": past_applicants_who_fit(db, job)})


def past_applicants_who_fit(db, job, limit: int = 20) -> list[dict]:
    """specs/012 FR-024: applicants to other jobs who agreed to be considered for other roles and whose stored,
    AI-made matches cover this job's skills. No AI call. Best first: required skills matched, then nice-to-have."""
    req, nice = set(job.required_skills or []), set(job.nice_skills or [])
    if not req and not nice:
        return []
    applied_here = select(Application.candidate_id).where(Application.job_id == job.id)
    rows = db.scalars(select(Application).join(Candidate).where(
        Application.job_id != job.id, Candidate.consider_other_roles.is_(True),
        Application.candidate_id.not_in(applied_here),          # people who applied to this job are not "past"
        Application.match_data.is_not(None))).all()
    best: dict[int, dict] = {}
    for a in rows:
        md = a.match_data or {}
        if md.get("method") != "ai":
            continue
        # Only AI-made, verified matches: a skill filled in by keywords (FR-012a) is not enough evidence here.
        have = {m["skill"] for m in md.get("skills") or []
                if m.get("verified") and m.get("type") in ("direct", "components") and m.get("via") != "keyword"}
        r, n = req & have, nice & have
        if not r and not n:
            continue
        row = {"a": a, "required": sorted(r), "nice": sorted(n), "rank": (len(r), len(n))}
        cur = best.get(a.candidate_id)
        if cur is None or row["rank"] > cur["rank"]:
            best[a.candidate_id] = row          # one row per candidate: their best-fitting application
    return sorted(best.values(), key=lambda x: x["rank"], reverse=True)[:limit]


@app.post("/recruiter/candidates/{cand_id}/withdraw-other-roles")
def withdraw_other_roles(cand_id: int, back: int = Form(0), db: Session = Depends(get_db),
                         user: str = Depends(current_user)):
    """specs/012 FR-024a: a recruiter withdraws the candidate's consent to be considered for other roles."""
    c = db.get(Candidate, cand_id)
    if not c:
        raise HTTPException(404)
    c.consider_other_roles, c.consider_other_roles_at = False, datetime.now(timezone.utc)   # FR-024a: keep the time
    audit(db, user, "other_roles_consent_withdrawn", detail=f"candidate={cand_id}")
    db.commit()
    return RedirectResponse(f"/recruiter/applications/{back}" if back else "/recruiter", status_code=303)


@app.post("/recruiter/jobs/{job_id}/rescore")
def rescore(job_id: int, bg: BackgroundTasks, db: Session = Depends(get_db), user: str = Depends(current_user)):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(404)
    from .pipeline import normalize_job_skills   # specs/012 FR-006: a re-score also normalises the job's skills
    normalize_job_skills(db, job, actor=user)
    if any(a.match_data is None for a in job.applications):
        # FR-021a: first re-score under the new weights (e.g. a job closed at go-live): its thresholds need a look.
        job.threshold_review_due = True
    for a in job.applications:
        bg.add_task(process_application, a.id)
    audit(db, user, "rescore_job", detail=job.title)
    db.commit()
    return RedirectResponse(f"/recruiter/jobs/{job_id}", status_code=303)


APP_TABS = ((("overview", "Overview"), ("resume", "Resume"))
            + tuple((k, CHECKS[k]["label"]) for k in CHECK_ORDER) + (("interview", "Interview"),))
_TAB_KEYS = {k for k, _ in APP_TABS}


def _tab(value: str) -> str:
    """A tab name from the URL or a form, falling back to Overview for anything unknown."""
    return value if value in _TAB_KEYS else "overview"


def _app_url(app_id: int, tab: str = "", **query) -> str:
    """The candidate page, on a given tab, with optional query values (such as notice=sent)."""
    from urllib.parse import urlencode
    q = {}
    if _tab(tab) != "overview":
        q["tab"] = tab
    q.update({k: v for k, v in query.items() if v})
    return f"/recruiter/applications/{app_id}" + (("?" + urlencode(q)) if q else "")


@app.get("/recruiter/applications/{app_id}", response_class=HTMLResponse)
def application_detail(app_id: int, request: Request, db: Session = Depends(get_db), user: str = Depends(current_user)):
    a = db.get(Application, app_id)
    if not a:
        raise HTTPException(404)
    tab = _tab(request.query_params.get("tab", ""))
    if a.findings or a.decision_source == "screening":
        audit(db, user, "findings_viewed", a.id, f"count={len(a.findings)}")
        db.commit()
    summary = checks_summary(a)
    rows = {r["key"]: r for r in summary["rows"]}
    tabs = [{"key": k, "label": label,
             "count": rows[k]["open"] if k in rows else (len(a.interviews) if k == "interview" else 0),
             "on": k == tab} for k, label in APP_TABS]
    findings = sorted((f for f in a.findings if check_for_kind(f.kind) == tab), key=lambda f: f.id) if tab in rows else []
    view, formatted = "", None
    if tab == "resume":
        view = "original" if request.query_params.get("view") == "original" else "formatted"
        if view == "formatted":
            try:
                formatted = format_resume(a.resume_text)
            except Exception:  # the formatter is a convenience: fall back to the plain text, never an error page
                view, formatted = "original", None
        audit(db, user, "resume_viewed", a.id, f"tab={view}")
        db.commit()
    facts = candidate_view.facts(a) if tab == "overview" else None
    timeline = candidate_view.timeline(a, findings) if tab == "timeline" else None
    skills = candidate_view.skill_history(a, findings) if tab == "skill_history" else None
    return templates.TemplateResponse(request, "application.html", {
        "facts": facts, "timeline": timeline, "skills": skills,
        "a": a, "kind_labels": KIND_LABELS, "tab": tab, "tabs": tabs, "summary": summary,
        "view": view, "formatted": formatted,
        "pipeline_finished": progress.finished(a), "stage_list": progress.stages_view(a),
        "check": rows.get(tab), "findings": findings,
        "is_text": a.resume_path.lower().endswith((".txt", ".md")),
        "notice": request.query_params.get("notice", ""),
        "processing_unfinished": is_unfinished(a), "resume": request.query_params.get("resume", "")})


@app.post("/recruiter/applications/{app_id}/resume-processing")
def resume_processing(app_id: int, bg: BackgroundTasks, db: Session = Depends(get_db),
                      user: str = Depends(current_user)):
    """Continue an application whose processing stopped partway (specs/011, contracts/routes.md)."""
    from . import orchestration
    a = db.get(Application, app_id)
    if not a:
        raise HTTPException(404)
    if a.processing_state != "running":
        return RedirectResponse(_app_url(app_id, resume="not_needed"), status_code=303)
    if orchestration.is_active(app_id):
        return RedirectResponse(_app_url(app_id, resume="already_running"), status_code=303)
    bg.add_task(resume_application, app_id, user)   # audits processing_resumed itself
    return RedirectResponse(_app_url(app_id, resume="started"), status_code=303)


def _source_label(a: Application) -> str:
    if a.shortlist_state == "auto":
        return "System, not confirmed"
    if a.shortlist_state == "confirmed":
        return "Person, confirmed"
    return "Person"


@app.get("/recruiter/shortlisted", response_class=HTMLResponse)
def shortlisted_tab(request: Request, job: int = 0, source: str = "", db: Session = Depends(get_db),
                    user: str = Depends(current_user)):
    q = select(Application).where(Application.status == "shortlisted")
    if job:
        q = q.where(Application.job_id == job)
    if source == "system":
        q = q.where(Application.shortlist_state == "auto")
    rows = []
    for a in db.scalars(q).all():
        when = a.auto_shortlisted_at if a.shortlist_state == "auto" else (a.shortlist_reviewed_at or a.created_at)
        rows.append({"a": a, "source": _source_label(a), "when": when or a.created_at})
    rows.sort(key=lambda r: r["when"].replace(tzinfo=None) if r["when"] else datetime.min, reverse=True)
    audit(db, user, "shortlisted_viewed", detail=f"count={len(rows)}")
    db.commit()
    return templates.TemplateResponse(request, "shortlisted.html", {
        "rows": rows, "jobs": db.scalars(select(Job).order_by(Job.title)).all(), "job_id": job, "source": source})


@app.get("/recruiter/quality", response_class=HTMLResponse)
def quality_view(request: Request, days: str = "30", db: Session = Depends(get_db), user: str = Depends(current_user)):
    """Overturn rates of automated decisions and AI step health (specs/005 US7). Counts and rates only."""
    from . import quality
    d = quality.period(days)
    q = quality.summary(db, d)
    audit(db, user, "quality_viewed", detail=f"days={d}")
    db.commit()
    return templates.TemplateResponse(request, "quality.html", {"q": q})


@app.post("/recruiter/applications/{app_id}/shortlist/confirm")
def shortlist_confirm(app_id: int, db: Session = Depends(get_db), user: str = Depends(current_user), tab: str = Form("")):
    a = db.get(Application, app_id)
    if not a:
        raise HTTPException(404)
    if a.shortlist_state != "auto":
        raise HTTPException(409, "This application has no automatic shortlist to confirm.")
    shortlisting.confirm(db, a, user)
    db.commit()
    phoenix_ui.annotate_decision(a, "shortlist", "confirmed", a.status)   # specs/007; background, never raises
    return RedirectResponse(_app_url(a.id, tab), status_code=303)


@app.post("/recruiter/applications/{app_id}/shortlist/overturn")
def shortlist_overturn(app_id: int, db: Session = Depends(get_db), user: str = Depends(current_user),
                       status: str = Form("new"), note: str = Form(""), tab: str = Form("")):
    if status not in shortlisting.OVERTURN_STATUSES:
        raise HTTPException(400, "Choose undecided, on hold or rejected.")
    a = db.get(Application, app_id)
    if not a:
        raise HTTPException(404)
    if a.shortlist_state != "auto":
        raise HTTPException(409, "This application has no automatic shortlist to overturn.")
    shortlisting.overturn(db, a, user, status)
    if note.strip():
        a.notes = note.strip()
    db.commit()
    phoenix_ui.annotate_decision(a, "shortlist", "overturned", status)
    return RedirectResponse(_app_url(a.id, tab), status_code=303)


@app.get("/recruiter/applications/{app_id}/resume")
def resume_file(app_id: int, download: int = 0, db: Session = Depends(get_db), user: str = Depends(current_user)):
    a = db.get(Application, app_id)
    if not a or not Path(a.resume_path).is_file():
        raise HTTPException(404, "Resume file not found")
    p = Path(a.resume_path)
    types = {".pdf": "application/pdf", ".txt": "text/plain; charset=utf-8", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
             ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
    safe = "".join(c for c in a.candidate.name if c.isalnum() or c in " -_").strip() or "resume"
    disp = "attachment" if download or p.suffix.lower() == ".docx" else "inline"
    audit(db, user, "resume_viewed", a.id)
    db.commit()
    return FileResponse(p, media_type=types.get(p.suffix.lower(), "application/octet-stream"),
                        filename=f"{safe} resume{p.suffix.lower()}", content_disposition_type=disp)


@app.post("/recruiter/applications/{app_id}/decide")
def decide_application(app_id: int, db: Session = Depends(get_db), user: str = Depends(current_user),
                       status: str = Form(...), notes: str = Form("")):
    if status not in ("shortlisted", "hold", "rejected", "new"):
        raise HTTPException(400)
    a = db.get(Application, app_id)
    if not a:
        raise HTTPException(404)
    if a.rejection_state == "awaiting_confirmation" and status == "rejected":
        # Already rejected by screening: keep it awaiting confirmation (Confirm sends the notice).
        if notes:
            a.notes = notes
        db.commit()
        return RedirectResponse(f"/recruiter/jobs/{a.job_id}", status_code=303)
    feedback = []   # (kind, label) for Phoenix recruiter-decision annotations (specs/007)
    if a.shortlist_state == "auto":
        feedback.append(("shortlist", "confirmed" if status == "shortlisted" else "overturned"))
    if a.rejection_state == "awaiting_confirmation" and status != "rejected":
        feedback.append(("rejection", "overturned"))
    if a.shortlist_state == "auto":
        # The main decision form also answers an automatic shortlist: shortlisting confirms it, anything else overturns it.
        if status == "shortlisted":
            shortlisting.confirm(db, a, user)
        else:
            shortlisting.overturn(db, a, user, status)
    a.status, a.decided_by_human = status, True
    a.decision_source = "recruiter"
    if a.rejection_state == "awaiting_confirmation" and status != "rejected":
        # A recruiter picking anything but "rejected" overturns the automated rejection.
        a.rejection_state, a.screening_locked = "overturned", True
        a.rejection_reviewed_by, a.rejection_reviewed_at = user, datetime.now(timezone.utc)
        audit(db, user, "screening_overturned", a.id, f"new_status={status}")
    if notes:
        a.notes = notes
    audit(db, user, f"decision:{status}", a.id, f"auto={a.auto_status} score={a.score}")
    db.commit()
    for kind, label in feedback:
        phoenix_ui.annotate_decision(a, kind, label, status)
    return RedirectResponse(f"/recruiter/jobs/{a.job_id}", status_code=303)


# ---------- resume integrity screening: review of findings and automated rejections ----------
def _deliver_rejection_notice(db, a: Application, user: str) -> str:
    """Email the candidate (or write the dry-run file) and record the outcome."""
    mode = "failed"
    if a.candidate.email:
        try:
            subject, body = build_rejection_notice(a)
            mode = mailer.deliver(a.candidate.email, subject, body, f"notice{a.id}")
        except Exception:
            mode = "failed"
    a.notice_mode = mode
    if mode != "failed":
        a.notice_sent_at = datetime.now(timezone.utc)
    audit(db, user, "rejection_notice", a.id, f"mode={mode}")
    return mode


@app.post("/recruiter/findings/{finding_id}/check")
def finding_check(finding_id: int, db: Session = Depends(get_db), user: str = Depends(current_user),
                  note: str = Form(""), tab: str = Form("")):
    f = db.get(ScreeningFinding, finding_id)
    if not f:
        raise HTTPException(404)
    f.state, f.note, f.checked_by, f.checked_at = "checked", note.strip(), user, datetime.now(timezone.utc)
    audit(db, user, "finding_checked", f.application_id, f"kind={f.kind}")
    db.commit()
    return RedirectResponse(_app_url(f.application_id, tab), status_code=303)


@app.post("/recruiter/applications/{app_id}/screening/confirm")
def screening_confirm(app_id: int, db: Session = Depends(get_db), user: str = Depends(current_user), tab: str = Form("")):
    a = db.get(Application, app_id)
    if not a:
        raise HTTPException(404)
    if a.rejection_state != "awaiting_confirmation":
        raise HTTPException(409, "This application has no automated rejection awaiting confirmation.")
    a.rejection_state = "confirmed"
    a.rejection_reviewed_by, a.rejection_reviewed_at = user, datetime.now(timezone.utc)
    audit(db, user, "screening_confirmed", a.id)
    mode = _deliver_rejection_notice(db, a, user)
    db.commit()
    phoenix_ui.annotate_decision(a, "rejection", "confirmed", a.status)
    return RedirectResponse(_app_url(a.id, tab, notice=mode), status_code=303)


@app.post("/recruiter/applications/{app_id}/screening/resend-notice")
def screening_resend_notice(app_id: int, db: Session = Depends(get_db), user: str = Depends(current_user), tab: str = Form("")):
    a = db.get(Application, app_id)
    if not a:
        raise HTTPException(404)
    if a.rejection_state != "confirmed" or a.notice_mode != "failed":
        raise HTTPException(409, "There is no failed notice to resend.")
    mode = _deliver_rejection_notice(db, a, user)
    db.commit()
    return RedirectResponse(_app_url(a.id, tab, notice=mode), status_code=303)


@app.post("/recruiter/applications/{app_id}/screening/overturn")
def screening_overturn(app_id: int, db: Session = Depends(get_db), user: str = Depends(current_user),
                       status: str = Form("new"), note: str = Form(""), tab: str = Form("")):
    if status not in ("new", "hold", "shortlisted"):
        raise HTTPException(400, "Choose undecided, on hold or shortlisted.")
    a = db.get(Application, app_id)
    if not a:
        raise HTTPException(404)
    if a.rejection_state not in ("awaiting_confirmation", "confirmed"):
        raise HTTPException(409, "This application has no automated rejection to overturn.")
    a.rejection_state, a.screening_locked = "overturned", True
    a.rejection_reviewed_by, a.rejection_reviewed_at = user, datetime.now(timezone.utc)
    a.status, a.decision_source, a.decided_by_human = status, "recruiter", True
    if note.strip():
        a.notes = note.strip()
    audit(db, user, "screening_overturned", a.id, f"new_status={status}")
    db.commit()
    phoenix_ui.annotate_decision(a, "rejection", "overturned", status)
    return RedirectResponse(_app_url(a.id, tab), status_code=303)


@app.get("/recruiter/screening", response_class=HTMLResponse)
def screening_queue(request: Request, db: Session = Depends(get_db), user: str = Depends(current_user)):
    rows = db.scalars(select(Application).where(Application.rejection_state == "awaiting_confirmation")
                      .order_by(Application.auto_rejected_at.desc())).all()
    audit(db, user, "screening_queue_viewed", detail=f"count={len(rows)}")
    db.commit()
    return templates.TemplateResponse(request, "screening_queue.html", {"rows": rows, "kind_labels": KIND_LABELS})


@app.post("/recruiter/candidates/{cand_id}/delete")
def delete_candidate(cand_id: int, db: Session = Depends(get_db), user: str = Depends(current_user)):
    c = db.get(Candidate, cand_id)
    if not c:
        raise HTTPException(404)
    from .orchestration import checkpoints
    for a in c.applications:
        Path(a.resume_path).unlink(missing_ok=True)
        checkpoints.delete(a.id)          # specs/011 FR-021: a checkpoint never outlives its application
    audit(db, user, "candidate_deleted", detail=f"id={cand_id}")
    db.delete(c)
    db.commit()
    return RedirectResponse("/recruiter", status_code=303)


@app.get("/recruiter/skills", response_class=HTMLResponse)
def skills_page(request: Request, q: str = "", new: str = "", notice: str = "", why: str = "", db: Session = Depends(get_db),
                user: str = Depends(current_user)):
    """The shared composite-skill library (specs/012 FR-005)."""
    from . import skill_library
    skill_library.seed_if_empty(db)
    db.commit()
    rows = db.query(CompositeSkill).order_by(CompositeSkill.reviewed, CompositeSkill.key).all()
    f = skill_library.fold(q)
    if f:
        rows = [c for c in rows if f in c.key or any(f in a for a in c.alt_names or [])
                or any(f in x for x in c.components or [])]
    if new:
        rows = [c for c in rows if not c.reviewed]
    msg = {"saved": "Skill saved.", "merged": "Skills merged.", "removed": "Skill removed from the library.",
           "unknown": "No such skill.", "refused": why[:300]}.get(notice, "")
    return templates.TemplateResponse(request, "skills.html", {"skills": rows[:300], "q": q, "only_new": bool(new),
                                                               "cleanup_count": len(skill_library.cleanup_proposals(db)),
                                                               "notice": msg})


@app.post("/recruiter/skills/merge")
def skills_merge(keep: str = Form(...), remove: str = Form(...), db: Session = Depends(get_db),
                 user: str = Depends(current_user)):
    from . import skill_library
    try:
        skill_library.merge(db, keep, remove, actor=user)
    except ValueError as e:
        return _skill_refused(db, e)
    except Exception:
        db.rollback()
        return RedirectResponse("/recruiter/skills?notice=unknown", status_code=303)
    db.commit()
    return RedirectResponse("/recruiter/skills?notice=merged", status_code=303)


def _skill_refused(db, e: ValueError):
    """Keep the `skill_change_refused` audit row and show why; the change itself was never made."""
    db.commit()
    return RedirectResponse(f"/recruiter/skills?notice=refused&why={quote(str(e))}", status_code=303)


@app.get("/recruiter/skills/cleanup", response_class=HTMLResponse)
def skills_cleanup_page(request: Request, notice: str = "", db: Session = Depends(get_db),
                        user: str = Depends(current_user)):
    from . import skill_library
    msg = {"approved": "Change applied. Open jobs using the skill are being re-scored.",
           "rejected": "Noted. Nothing was changed; fix it by hand in the skill library.",
           "stale": "That proposal no longer applies, so nothing was changed."}.get(notice, "")
    return templates.TemplateResponse(request, "skills_cleanup.html",
                                      {"proposals": skill_library.cleanup_proposals(db), "notice": msg})


@app.post("/recruiter/skills/cleanup/approve")
def skills_cleanup_approve(bg: BackgroundTasks, key: str = Form(...), problem: str = Form(...),
                           db: Session = Depends(get_db), user: str = Depends(current_user)):
    from . import skill_library
    job_ids = skill_library.apply_cleanup(db, key, problem, user)
    if job_ids is None:
        return RedirectResponse("/recruiter/skills/cleanup?notice=stale", status_code=303)
    for job in db.query(Job).filter(Job.id.in_(job_ids)).all() if job_ids else []:
        for a in job.applications:
            bg.add_task(process_application, a.id)
        audit(db, user, "rescore_job", detail=job.title)
    db.commit()
    return RedirectResponse("/recruiter/skills/cleanup?notice=approved", status_code=303)


@app.post("/recruiter/skills/cleanup/reject")
def skills_cleanup_reject(key: str = Form(...), problem: str = Form(...), db: Session = Depends(get_db),
                          user: str = Depends(current_user)):
    from . import skill_library
    ok = skill_library.reject_cleanup(db, key, problem, user)
    db.commit()
    return RedirectResponse(f"/recruiter/skills/cleanup?notice={'rejected' if ok else 'stale'}", status_code=303)


def _skill_remove(db, key: str, user: str):
    from . import skill_library
    try:
        skill_library.remove(db, key, actor=user)
    except Exception:
        db.rollback()
        return RedirectResponse("/recruiter/skills?notice=unknown", status_code=303)
    db.commit()
    return RedirectResponse("/recruiter/skills?notice=removed", status_code=303)


def _skill_save(db, key: str, name: str, alt_names: str, components: str, user: str):
    from . import skill_library
    try:
        skill_library.update(db, key, name, csv_list(alt_names), csv_list(components), actor=user)
    except ValueError as e:
        return _skill_refused(db, e)
    except Exception:
        db.rollback()
        return RedirectResponse("/recruiter/skills?notice=unknown", status_code=303)
    db.commit()
    return RedirectResponse("/recruiter/skills?notice=saved", status_code=303)


# The key travels in a form field: library keys may contain "/" (e.g. "ci/cd"), which a path segment cannot hold.
@app.post("/recruiter/skills/save")
def skills_save_form(key: str = Form(...), name: str = Form(""), alt_names: str = Form(""),
                     components: str = Form(""), db: Session = Depends(get_db), user: str = Depends(current_user)):
    return _skill_save(db, key, name, alt_names, components, user)


@app.post("/recruiter/skills/remove")
def skills_remove_form(key: str = Form(...), db: Session = Depends(get_db), user: str = Depends(current_user)):
    return _skill_remove(db, key, user)


@app.post("/recruiter/skills/{key:path}")
def skills_by_path(key: str, name: str = Form(""), alt_names: str = Form(""), components: str = Form(""),
                   db: Session = Depends(get_db), user: str = Depends(current_user)):
    """Older URL form, kept working for keys with "/": /recruiter/skills/<key> saves, <key>/remove removes."""
    if key.endswith("/remove"):
        return _skill_remove(db, key[: -len("/remove")], user)
    return _skill_save(db, key, name, alt_names, components, user)


@app.get("/recruiter/audit", response_class=HTMLResponse)
def audit_view(request: Request, db: Session = Depends(get_db), user: str = Depends(current_user)):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(300)).all()
    return templates.TemplateResponse(request, "audit.html", {"rows": rows})
