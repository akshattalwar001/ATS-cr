"""Prompt and judge fingerprints (research R8): a short hash that changes whenever the wording changes."""
from __future__ import annotations

import hashlib
import inspect
from pathlib import Path


def _short(data: str) -> str:
    return hashlib.sha256(data.encode("utf-8")).hexdigest()[:12]


def fingerprint(func, model: str = "", temperature: float | None = None) -> str:
    """Hash of the source of the function that builds a prompt, plus model and temperature."""
    try:
        src = inspect.getsource(func)
    except (OSError, TypeError):
        src = repr(func)
    return _short(f"{src}\n{model}\n{temperature}")


def file_fingerprint(path: Path | str, model: str = "") -> str:
    return _short(f"{Path(path).read_text(encoding='utf-8')}\n{model}")
