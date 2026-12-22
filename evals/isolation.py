"""Keep evaluation runs away from the product database and uploads (research R4).

`isolate()` must run before anything imports `app`: `app/db.py` reads DATABASE_URL at import time and
real environment variables win over `.env`, so pointing it at a temporary SQLite file here guarantees
the developer's `ats.db` is never opened.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

_STATE: dict = {}


class IsolationError(RuntimeError):
    pass


def isolate() -> Path:
    """Point the app at a throwaway database and upload folder. Returns the temporary directory."""
    if _STATE.get("dir"):
        return _STATE["dir"]
    already = [m for m in sys.modules if m == "app" or m.startswith("app.")]
    if already:
        raise IsolationError("app was imported before isolation; refusing to risk the real database")
    tmp = Path(tempfile.mkdtemp(prefix="ats-eval-"))
    (tmp / "uploads").mkdir()
    os.environ["DATABASE_URL"] = f"sqlite:///{(tmp / 'eval.db').as_posix()}"
    os.environ["UPLOAD_DIR"] = str(tmp / "uploads")
    _STATE["dir"] = tmp
    return tmp


def workdir() -> Path:
    if not _STATE.get("dir"):
        raise IsolationError("isolate() has not run")
    return _STATE["dir"]


def init_db() -> None:
    """Create the product tables in the temporary database."""
    workdir()
    from app.db import Base, engine
    import app.models  # noqa: F401  (registers the tables)
    Base.metadata.create_all(engine)
