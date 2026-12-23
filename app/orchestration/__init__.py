"""LangGraph orchestration for application processing (specs/011).

`processing.py` holds the graph, `checkpoints.py` the saver. This module only keeps the in-process registry
of active runs, so one application never has two runs at once (FR-020). The app runs as a single worker
process, so an in-process lock is enough. Importing this package does not import LangGraph.
"""
import threading

_lock = threading.Lock()
_active: set[int] = set()


def start(app_id: int) -> bool:
    """Claim the application for a run. False if a run for it is already active."""
    with _lock:
        if app_id in _active:
            return False
        _active.add(app_id)
        return True


def finish(app_id: int) -> None:
    with _lock:
        _active.discard(app_id)


def is_active(app_id: int) -> bool:
    with _lock:
        return app_id in _active
