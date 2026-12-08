"""Thin HTTP clients for the self-hosted speech server (ai_interview/mock_interviewer/model_server.py).

Voice is optional: when the server isn't running, interviews stay text-only and
these helpers report "unavailable" instead of raising into a page render.
"""
import os
import time

import httpx

# The ATS itself defaults to port 8000, so the speech server lives on 8001.
_DEFAULT_URL = "http://127.0.0.1:8001"
_HEALTH_TTL = 30.0
_health_cache: tuple[float, bool] = (0.0, False)


def _base_url() -> str:
    return os.getenv("MODEL_SERVER_URL", _DEFAULT_URL).rstrip("/")


def available() -> bool:
    global _health_cache
    checked_at, ok = _health_cache
    if time.monotonic() - checked_at < _HEALTH_TTL:
        return ok
    try:
        ok = httpx.get(f"{_base_url()}/health", timeout=1.0).status_code == 200
    except httpx.HTTPError:
        ok = False
    _health_cache = (time.monotonic(), ok)
    return ok


def transcribe(audio: bytes, filename: str, content_type: str) -> str:
    response = httpx.post(f"{_base_url()}/stt", files={"audio": (filename, audio, content_type)}, timeout=60.0)
    response.raise_for_status()
    return response.json()["text"].strip()


def synthesize(text: str) -> bytes:
    response = httpx.post(f"{_base_url()}/tts", json={"text": text}, timeout=60.0)
    response.raise_for_status()
    return response.content
