"""Where processing checkpoints live (specs/011, research R4, data-model.md "Processing checkpoint").

LangGraph's own savers, on the app's own database: SqliteSaver (its own connection to the same file, 30 s
busy timeout) or PostgresSaver, chosen by DATABASE_URL. Tests call `use_memory()` for an InMemorySaver.
A checkpoint holds masked text and step results only, and is deleted when its run finishes. Thread id is
`application-<id>`. Nothing here raises to the pipeline except `saver()` itself.
"""
import logging
import threading

log = logging.getLogger(__name__)
_lock = threading.Lock()
_saver = None


def thread_id(app_id: int) -> str:
    return f"application-{app_id}"


def config(app_id: int) -> dict:
    return {"configurable": {"thread_id": thread_id(app_id)}}


def use_memory():
    """Swap in an in-memory saver (tests). Returns it."""
    global _saver
    from langgraph.checkpoint.memory import InMemorySaver
    with _lock:
        _saver = InMemorySaver()
        return _saver


def _make():
    from ..db import DATABASE_URL
    if DATABASE_URL.startswith("sqlite"):
        import sqlite3
        from langgraph.checkpoint.sqlite import SqliteSaver
        path = DATABASE_URL.split("sqlite:///", 1)[1] if "sqlite:///" in DATABASE_URL else ":memory:"
        conn = sqlite3.connect(path, check_same_thread=False, timeout=30)
        return SqliteSaver(conn)
    from langgraph.checkpoint.postgres import PostgresSaver
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool
    url = DATABASE_URL.replace("postgresql+psycopg://", "postgresql://", 1)
    # A pool that checks each connection: a single one would stay dead after a database restart.
    pool = ConnectionPool(url, min_size=1, max_size=5, timeout=10, check=ConnectionPool.check_connection, open=True,
                          kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row})
    return PostgresSaver(pool)


def saver():
    """The process-wide saver. Its tables are created the first time it is built, in every process (the web
    app, `python -m app.email_intake poll`, seed.py, evals), because PostgresSaver never creates them itself."""
    global _saver
    with _lock:
        if _saver is None:
            made = _make()
            try:
                made.setup()
            except Exception:
                log.exception("could not create the processing checkpoint tables")
            _saver = made
        return _saver


def setup() -> None:
    """Build the saver (and so its tables) at startup. Never raises."""
    try:
        saver()
    except Exception:
        log.exception("could not set up processing checkpoints")


def exists(app_id: int) -> bool:
    try:
        return saver().get_tuple(config(app_id)) is not None
    except Exception:
        return False


def delete(app_id: int) -> None:
    """Delete an application's checkpoint, if any. Never raises."""
    try:
        saver().delete_thread(thread_id(app_id))
    except Exception:
        log.exception("could not delete checkpoint for application %s", app_id)


def application_ids() -> set[int]:
    """Application ids that have a checkpoint (for the startup orphan sweep). Never raises."""
    ids = set()
    try:
        for t in saver().list(None):
            tid = str(t.config.get("configurable", {}).get("thread_id", ""))
            if tid.startswith("application-") and tid[12:].isdigit():
                ids.add(int(tid[12:]))
    except Exception:
        log.exception("could not list processing checkpoints")
    return ids
