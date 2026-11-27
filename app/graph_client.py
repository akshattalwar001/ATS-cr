"""Microsoft Graph client for reading the hiring mailbox (delegated auth).

Auth model: delegated permissions (Mail.Read). A user who has access to the
hiring mailbox signs in once via the device-code flow; the resulting token
(incl. a refresh token) is cached to disk and silently refreshed on every poll,
so the poller runs unattended until the refresh token is revoked/expires.

All the live Graph calls live here. The ingest logic in ``email_intake`` only
ever sees plain dicts (see ``normalize_message`` / ``download_attachments``),
so it can be unit-tested without touching the network.
"""
import base64
import os

import httpx

GRAPH = "https://graph.microsoft.com/v1.0"
# Mail.Read is enough to read; add Mail.ReadWrite later if you want mark-as-read.
SCOPES = [s.strip() for s in os.getenv("GRAPH_SCOPES", "Mail.Read").split(",") if s.strip()]


def _cfg(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def mailbox() -> str:
    return _cfg("INTAKE_MAILBOX", "hiring@cloudrebootinc.com")


def graph_configured() -> bool:
    """True when the minimum settings to attempt a sign-in are present."""
    return bool(_cfg("GRAPH_TENANT_ID") and _cfg("GRAPH_CLIENT_ID"))


def _cache_path() -> str:
    return _cfg("GRAPH_TOKEN_CACHE", ".graph_token_cache.json")


def _load_cache():
    import msal
    cache = msal.SerializableTokenCache()
    path = _cache_path()
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            cache.deserialize(f.read())
    return cache


def _save_cache(cache) -> None:
    if cache.has_state_changed:
        with open(_cache_path(), "w", encoding="utf-8") as f:
            f.write(cache.serialize())


def _build_app(cache):
    import msal
    authority = f"https://login.microsoftonline.com/{_cfg('GRAPH_TENANT_ID')}"
    return msal.PublicClientApplication(_cfg("GRAPH_CLIENT_ID"), authority=authority, token_cache=cache)


def bootstrap_login() -> None:
    """One-time interactive sign-in via device code. Run from a terminal.

    Prints a URL and code; sign in with an account that has access to the
    hiring mailbox and approve the Mail.Read consent. Token is cached to disk.
    """
    if not graph_configured():
        raise RuntimeError("Set GRAPH_TENANT_ID and GRAPH_CLIENT_ID (in .env) before signing in.")
    cache = _load_cache()
    app = _build_app(cache)
    flow = app.initiate_device_flow(scopes=SCOPES)
    if "user_code" not in flow:
        raise RuntimeError(f"Could not start device flow: {flow.get('error_description', flow)}")
    print(flow["message"])  # e.g. "To sign in, visit https://microsoft.com/devicelogin and enter CODE"
    result = app.acquire_token_by_device_flow(flow)
    _save_cache(cache)
    if "access_token" not in result:
        raise RuntimeError(f"Sign-in failed: {result.get('error_description', result)}")
    print("Signed in. Token cached to", _cache_path())


def get_token() -> str:
    """Return a valid access token from the cache, refreshing silently.

    Raises if no account is cached yet (run ``bootstrap_login`` first).
    """
    if not graph_configured():
        raise RuntimeError("Graph is not configured (GRAPH_TENANT_ID / GRAPH_CLIENT_ID missing).")
    cache = _load_cache()
    app = _build_app(cache)
    accounts = app.get_accounts()
    if not accounts:
        raise RuntimeError("No cached sign-in. Run: python -m app.email_intake login")
    result = app.acquire_token_silent(SCOPES, account=accounts[0])
    _save_cache(cache)
    if not result or "access_token" not in result:
        raise RuntimeError("Silent token refresh failed; sign in again: python -m app.email_intake login")
    return result["access_token"]


def _headers() -> dict:
    return {"Authorization": f"Bearer {get_token()}"}


def normalize_message(raw: dict) -> dict:
    """Reduce a Graph message resource to the plain shape email_intake expects."""
    sender = (raw.get("from") or {}).get("emailAddress") or {}
    return {
        "id": raw.get("id", ""),
        "subject": raw.get("subject") or "",
        "from_email": (sender.get("address") or "").strip(),
        "from_name": (sender.get("name") or "").strip(),
        "received": raw.get("receivedDateTime") or "",
        "has_attachments": bool(raw.get("hasAttachments")),
    }


def list_unread(top: int = 25) -> list[dict]:
    """Unread messages in the hiring mailbox inbox, newest first (normalized)."""
    url = f"{GRAPH}/users/{mailbox()}/mailFolders/inbox/messages"
    params = {
        "$filter": "isRead eq false",
        "$top": str(top),
        "$orderby": "receivedDateTime desc",
        "$select": "id,subject,from,receivedDateTime,hasAttachments",
    }
    with httpx.Client(timeout=30) as c:
        r = c.get(url, headers=_headers(), params=params)
        r.raise_for_status()
        return [normalize_message(m) for m in r.json().get("value", [])]


def download_attachments(message_id: str) -> list[dict]:
    """Return file attachments as ``[{"name": str, "bytes": bytes}]``."""
    url = f"{GRAPH}/users/{mailbox()}/messages/{message_id}/attachments"
    out = []
    with httpx.Client(timeout=60) as c:
        r = c.get(url, headers=_headers())
        r.raise_for_status()
        for a in r.json().get("value", []):
            if a.get("@odata.type", "").endswith("fileAttachment") and a.get("contentBytes"):
                out.append({"name": a.get("name", ""), "bytes": base64.b64decode(a["contentBytes"])})
    return out


def mark_read(message_id: str) -> bool:
    """Best-effort mark-as-read. Returns False if we lack Mail.ReadWrite."""
    url = f"{GRAPH}/users/{mailbox()}/messages/{message_id}"
    try:
        with httpx.Client(timeout=30) as c:
            r = c.patch(url, headers=_headers(), json={"isRead": True})
            r.raise_for_status()
        return True
    except httpx.HTTPStatusError:
        return False  # typically 403 when only Mail.Read was granted
