"""Resumes a recruiter uploads for one job, from a folder or picked files (specs/010).

No network here: files are sorted and staged in the request, then ``ingest_file`` turns each staged file into a
candidate and application and hands it to ``pipeline.process_application``, the same path as the careers form and
the hiring mailbox. Text is read locally (``parser.extract_text``; JPEG through local OCR) only to find the
candidate's email and name; scoring and AI see masked text inside the pipeline, as for every route.
"""
import uuid
from pathlib import Path, PurePosixPath

from sqlalchemy import select

from . import progress
from .models import Application, AuditLog, Candidate, Job
from .parser import EMAIL_RE, extract_text
from .pipeline import process_application

ALLOWED_EXT = {".pdf", ".docx", ".txt", ".jpg", ".jpeg"}  # uploads only; careers form and mailbox keep theirs
MAX_BYTES = 5 * 1024 * 1024
MAX_FILES = 200
SYSTEM_NAMES = {"thumbs.db", "desktop.ini"}
OCR_REASON = "Could not read text from the image"


def _upload_dir() -> Path:
    from . import email_intake  # one UPLOAD_DIR for every route (tests point it at a temp folder)
    d = email_intake.UPLOAD_DIR
    d.mkdir(parents=True, exist_ok=True)
    return d


def _parts(name: str) -> list[str]:
    return [p for p in PurePosixPath((name or "").replace("\\", "/")).parts if p not in ("", "/")]


def is_hidden(name: str) -> bool:
    """A hidden or system file: any path segment starting with '.', or Thumbs.db / desktop.ini."""
    parts = _parts(name)
    if not parts:
        return True
    return any(p.startswith(".") for p in parts) or parts[-1].lower() in SYSTEM_NAMES


def display_path(name: str) -> str:
    """The file's path inside the picked folder, as shown on the progress page."""
    return "/".join(_parts(name))[-120:]


def sort_files(files: list[tuple[str, bytes]]) -> list[dict]:
    """Drop hidden files and give every other file its first outcome.

    ``waiting`` files will be staged and ingested; ``unsupported``, ``too_large`` and ``error`` (empty) are never
    stored. Each item: ``{"message_id": "f<n>", "subject": <path>, "outcome": ..., "reason": ..., "_bytes"}``.
    """
    items = []
    for name, data in files:
        if is_hidden(name):
            continue
        n = len(items) + 1
        item = {"message_id": f"f{n}", "subject": display_path(name)}
        ext = Path(_parts(name)[-1]).suffix.lower()
        if ext not in ALLOWED_EXT:
            item.update(outcome="unsupported", reason="Only PDF, Word, text and JPEG files are read.")
        elif not data:
            item.update(outcome="error", reason="Empty file")
        elif len(data) > MAX_BYTES:
            item.update(outcome="too_large", reason="Larger than 5 MB.")
        else:
            item.update(outcome="waiting", _bytes=data, _ext=ext)
        items.append(item)
    return items


def stage(items: list[dict]) -> None:
    """Write each waiting file to the upload folder under a random name; the browser upload ends with the request."""
    d = _upload_dir()
    for it in items:
        data = it.pop("_bytes", None)
        ext = it.pop("_ext", "")
        if it.get("outcome") == "waiting" and data is not None:
            path = d / f"{uuid.uuid4().hex}{ext}"
            path.write_bytes(data)
            it["staged"] = str(path)


def _name_from_text(text: str, fallback: str) -> str:
    """First short line with letters and no email, as email intake does; else the file name without extension."""
    for line in (text or "").splitlines():
        line = line.strip()
        if 2 <= len(line) <= 60 and not EMAIL_RE.search(line) and any(c.isalpha() for c in line):
            return line
    return fallback or "Unknown"


def ingest_file(db, job: Job, staged_path: str, display_name: str, user: str, run_id: int | None = None,
                on_created=None) -> dict:
    """Turn one staged file into a candidate and application for ``job`` and score it.

    status: new | duplicate | no_email | error. The staged file is removed unless an application now holds it.
    """
    path = Path(staged_path)
    keep = False
    try:
        try:
            text = extract_text(str(path))
        except Exception as e:
            from .ocr import OcrError
            if isinstance(e, OcrError) or path.suffix.lower() in (".jpg", ".jpeg"):
                return {"status": "error", "error": OCR_REASON}
            return {"status": "error", "error": f"Could not read the file: {str(e)[:100]}"}
        m = EMAIL_RE.search(text or "")
        if not m:
            return {"status": "no_email"}
        email = m.group(0).strip().lower().rstrip(".")

        cand = db.scalar(select(Candidate).where(Candidate.email == email))
        if not cand:
            stem = Path(display_name or path.name).stem
            cand = Candidate(name=_name_from_text(text, stem)[:200], email=email, consent=True,
                             consent_basis="recruiter_upload")
            db.add(cand)
            db.flush()
        dup = db.scalar(select(Application).where(Application.job_id == job.id,
                                                 Application.candidate_id == cand.id))
        if dup:
            db.commit()
            return {"status": "duplicate", "candidate_id": cand.id}

        application = Application(job_id=job.id, candidate_id=cand.id, resume_path=str(path),
                                  processing_run_id=run_id, uploaded_by=user)
        progress.init(application)
        db.add(application)
        db.add(AuditLog(actor=user or "recruiter", action="ingested", detail=f"job={job.id} source=upload"))
        db.commit()
        keep = True
    except Exception as e:
        db.rollback()
        return {"status": "error", "error": str(e)[:120]}
    finally:
        if not keep:
            path.unlink(missing_ok=True)

    if on_created:
        try:
            on_created(application.id)
        except Exception:
            pass
    process_application(application.id)
    return {"status": "new", "candidate_id": cand.id, "application_id": application.id}
