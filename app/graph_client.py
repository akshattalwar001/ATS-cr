"""Microsoft Graph client for reading the hiring mailbox.

Supports two auth modes (set GRAPH_AUTH_MODE):

  * "app" (default) - APP-ONLY. The app authenticates as itself with a client
    secret; no human sign-in. Requires the APPLICATION permission Mail.Read
    (admin-consented) plus an Application Access Policy scoping the app to the
    hiring mailbox. Runs fully unattended.

  * "delegated" - the app acts on behalf of a signed-in user (device-code
    login, token cached to disk). Kept as a fallback.

Either way the live Graph calls live here; the ingest logic in ``email_intake``
only sees plain dicts, so it stays unit-testable without the network.
"""
import base64
import os

import httpx

GRAPH = "https://graph.microsoft.com/v1.0"


def _cfg(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def auth_mode() -> str:
    return _cfg("GRAPH_AUTH_MODE", "app").lower()


def mailbox() -> str:
    return _cfg("INTAKE_MAILBOX", "hiring@cloudrebootinc.com")


def graph_configured() -> bool:
    """True when the settings needed for the chosen auth mode are present."""
    if not (_cfg("GRAPH_TENANT_ID") and _cfg("GRAPH_CLIENT_ID")):
        return False
    if auth_mode() == "app":
        return bool(_cfg("GRAPH_CLIENT_SECRET"))
    return True  # delegated needs only tenant + client id to start sign-in


def _authority() -> str:
    return f"https://login.microsoftonline.com/{_cfg('GRAPH_TENANT_ID')}"


# ---------- app-only (client credentials) ----------

def _app_only_token() -> str:
    import msal
    app = msal.ConfidentialClientApplication(
        _cfg("GRAPH_CLIENT_ID"), authority=_authority(),
        client_credential=_cfg("GRAPH_CLIENT_SECRET"))
    # ".default" means "all application permissions already consented for this app".
    result = app.acquire_token_for_client(scopes=["https://graph.microsoft.com/.default"])
    if "access_token" not in result:
        raise RuntimeError(f"App-only auth failed: {result.get('error_description', result)}")
    return result["access_token"]


# ---------- delegated (device code + cached refresh token) ----------

def _delegated_scopes() -> list[str]:
    return [s.strip() for s in _cfg("GRAPH_SCOPES", "Mail.Read").split(",") if s.strip()]


def _cache_path() -> str:
    return _cfg("GRAPH_TOKEN_CACHE", ".graph_token_cache.json")


def _load_cache():
    import msal
    cache = msal.SerializableTokenCache()
    if os.path.exists(_cache_path()):
        with open(_cache_path(), "r", encoding="utf-8") as f:
            cache.deserialize(f.read())
    return cache


def _save_cache(cache) -> None:
    if cache.has_state_changed:
        with open(_cache_path(), "w", encoding="utf-8") as f:
            f.write(cache.serialize())


def _delegated_app(cache):
    import msal
    return msal.PublicClientApplication(_cfg("GRAPH_CLIENT_ID"), authority=_authority(), token_cache=cache)


def bootstrap_login() -> None:
    """Delegated mode only: one-time interactive device-code sign-in."""
    if auth_mode() == "app":
        raise RuntimeError("Auth mode is 'app' (app-only): no sign-in needed. Just run 'poll'.")
    if not graph_configured():
        raise RuntimeError("Set GRAPH_TENANT_ID and GRAPH_CLIENT_ID in .env before signing in.")
    cache = _load_cache()
    app = _delegated_app(cache)
    flow = app.initiate_device_flow(scopes=_delegated_scopes())
    if "user_code" not in flow:
        raise RuntimeError(f"Could not start device flow: {flow.get('error_description', flow)}")
    print(flow["message"])
    result = app.acquire_token_by_device_flow(flow)
    _save_cache(cache)
    if "access_token" not in result:
        raise RuntimeError(f"Sign-in failed: {result.get('error_description', result)}")
    print("Signed in. Token cached to", _cache_path())


def _delegated_token() -> str:
    cache = _load_cache()
    app = _delegated_app(cache)
    accounts = app.get_accounts()
    if not accounts:
        raise RuntimeError("No cached sign-in. Run: python -m app.email_intake login")
    result = app.acquire_token_silent(_delegated_scopes(), account=accounts[0])
    _save_cache(cache)
    if not result or "access_token" not in result:
        raise RuntimeError("Token refresh failed; sign in again: python -m app.email_intake login")
    return result["access_token"]


# ---------- token dispatch + REST helpers ----------

def get_token() -> str:
    if not graph_configured():
        missing = "GRAPH_CLIENT_SECRET" if auth_mode() == "app" else "GRAPH_TENANT_ID/GRAPH_CLIENT_ID"
        raise RuntimeError(f"Graph not configured for mode '{auth_mode()}' (check {missing} in .env).")
    return _app_only_token() if auth_mode() == "app" else _delegated_token()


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
