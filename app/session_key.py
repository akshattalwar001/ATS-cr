"""The key that signs login sessions.

A known or guessable key lets anyone forge a recruiter's session, so there is no built-in default:
  * a strong SECRET_KEY is always used;
  * on a deployed app (PUBLIC_BASE_URL is not a local address) a missing or weak key stops the start;
  * on a developer's machine a random key is created once and kept in `.session_key` (git-ignored).
"""
import logging
import os
import secrets
from pathlib import Path
from urllib.parse import urlsplit

log = logging.getLogger(__name__)
KEY_FILE = Path(__file__).resolve().parent.parent / ".session_key"
MIN_LENGTH = 32
_PLACEHOLDERS = ("change-me", "changeme", "dev-only")


def is_strong(key: str) -> bool:
    return len(key) >= MIN_LENGTH and len(set(key)) >= 10 and not any(p in key.lower() for p in _PLACEHOLDERS)


def is_deployed() -> bool:
    url = os.getenv("PUBLIC_BASE_URL", "").strip()
    if not url:
        return False
    host = urlsplit(url if "://" in url else f"http://{url}").hostname or ""
    return host not in ("localhost", "127.0.0.1", "::1") and not host.endswith((".localhost", ".test"))


def session_key() -> str:
    key = os.getenv("SECRET_KEY", "").strip()
    if is_strong(key):
        return key
    if is_deployed():
        raise RuntimeError(
            f"SECRET_KEY is {'too weak' if key else 'not set'}. Set a random value of at least {MIN_LENGTH} characters, "
            'for example from: python -c "import secrets; print(secrets.token_urlsafe(48))"')
    if key:
        log.warning("SECRET_KEY is too weak and is ignored; using the generated key in %s", KEY_FILE.name)
    try:
        saved = KEY_FILE.read_text(encoding="ascii").strip()
        if is_strong(saved):
            return saved
    except (OSError, UnicodeDecodeError):
        pass
    new = secrets.token_urlsafe(48)
    try:
        KEY_FILE.write_text(new, encoding="ascii")
    except OSError:
        log.warning("Could not save %s; everyone is signed out at each restart", KEY_FILE.name)
    return new
