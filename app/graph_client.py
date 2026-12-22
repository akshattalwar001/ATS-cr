"""Microsoft Graph client for reading the hiring mailbox.

Supports two auth modes (set GRAPH_AUTH_MODE):

  * "app" (default) - APP-ONLY. The app authenticates as itself with a client
    secret; no human sign-in. Requires the APPLICATION permission Mail.Read
    (admin-consented) plus an Application Access Policy scoping the app to the
    hiring mailbox. Runs fully unattended.

  * "delegated" - the app acts on behalf of a signed-in user (device-code
    login, token cached to disk). Kept as a fallback.

Also supports two mailbox shapes (set GRAPH_MAILBOX_TYPE):

  * "mailbox" (default) - a real user or shared mailbox, read via the standard
    ``/users/{mailbox}/mailFolders`` messages API.

  * "group" - INTAKE_MAILBOX is actually a Microsoft 365 Group (its inbox is
    not a mailbox on the "users" shard; Graph rejects /users/ URIs against it
    with ErrorGroupIsUsedInNonGroupURI). Groups expose mail as conversations ->
    threads -> posts instead, via ``/groups/{id}/threads``. Needs the delegated
    permission Group.Read.All (admin-consented) rather than Mail.Read(.Shared).
    Group posts have no read/unread flag in Graph, so this mode can't filter on
    isRead or mark messages read; idempotency instead relies entirely on the
    ``source_message_id`` dedup already done in ``email_intake.ingest_message``.

Either way the live Graph calls live here; the ingest logic in ``email_intake``
only sees plain dicts, so it stays unit-testable without the network.
"""
import base64
import os
import time

import httpx

GRAPH = "https://graph.microsoft.com/v1.0"
RETRY_STATUSES = {429, 500, 502, 503, 504}
_sleep = time.sleep  # replaced in tests


def _get(c, url: str, *, attempts: int = 3, **kwargs):
    """GET with retries for Graph's temporary errors (throttling, 5xx), honouring `Retry-After` up to 20 s.

    Raises like `raise_for_status` once the attempts run out or on any other error status.
    """
    for i in range(attempts):
        r = c.get(url, **kwargs)
        if r.status_code not in RETRY_STATUSES or i == attempts - 1:
            r.raise_for_status()
            return r
        try:
            wait = float(r.headers.get("Retry-After", ""))
        except ValueError:
            wait = 2 ** (i + 1)
        _sleep(max(0.0, min(wait, 20.0)))
    return r


def _cfg(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def auth_mode() -> str:
    return _cfg("GRAPH_AUTH_MODE", "app").lower()


def mailbox() -> str:
    return _cfg("INTAKE_MAILBOX", "hiring@cloudrebootinc.com")


def mailbox_type() -> str:
    """"mailbox" (default, a real user/shared mailbox) or "group" (a Microsoft 365 Group)."""
    return _cfg("GRAPH_MAILBOX_TYPE", "mailbox").lower()


def fetch_limit() -> int:
    """How many items one fetch reads: unread messages for a mailbox, conversations for a group.

    `GRAPH_FETCH_LIMIT`, default 100, kept between 1 and 500.
    """
    try:
        n = int(_cfg("GRAPH_FETCH_LIMIT", "100"))
    except ValueError:
        n = 100
    return max(1, min(n, 500))


def _get_pages(c, url: str, params: dict, limit: int) -> list[dict]:
    """GET a Graph collection, following `@odata.nextLink` until `limit` items or the end."""
    items: list[dict] = []
    params = {**params, "$top": str(min(limit, 50))}
    while url and len(items) < limit:
        r = _get(c, url, headers=_headers(), params=params)
        body = r.json()
        items.extend(body.get("value", []))
        url = body.get("@odata.nextLink")
        params = None  # the next link already carries the query
    return items[:limit]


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


def list_unread(top: int | None = None) -> list[dict]:
    """Unread messages in the hiring mailbox inbox, newest first (normalized). At most `fetch_limit()`."""
    top = top or fetch_limit()
    if mailbox_type() == "group":
        return _list_group_posts(top)
    url = f"{GRAPH}/users/{mailbox()}/mailFolders/inbox/messages"
    params = {
        "$filter": "isRead eq false",
        "$orderby": "receivedDateTime desc",
        "$select": "id,subject,from,receivedDateTime,hasAttachments",
    }
    with httpx.Client(timeout=30) as c:
        return [normalize_message(m) for m in _get_pages(c, url, params, top)]


PAGE_SIZE = 50


def iter_unread_pages(max_items: int):
    """Unread messages newest first, one page (list) at a time, at most `max_items` in all (specs/009).

    Pages are fetched lazily, so a caller that stops early never reads the rest. Each page uses its own short-lived
    client because the caller may spend minutes scoring resumes between pages. In group mode the posts are read
    with ``_list_group_posts`` and handed out in pages, capped at `max_items` posts as well.
    """
    max_items = max(1, int(max_items))
    if mailbox_type() == "group":
        posts = _list_group_posts(max_items)[:max_items]
        for i in range(0, len(posts), PAGE_SIZE):
            yield posts[i:i + PAGE_SIZE]
        return
    url = f"{GRAPH}/users/{mailbox()}/mailFolders/inbox/messages"
    params = {
        "$filter": "isRead eq false",
        "$orderby": "receivedDateTime desc",
        "$select": "id,subject,from,receivedDateTime,hasAttachments",
        "$top": str(min(max_items, PAGE_SIZE)),
    }
    read = 0
    while url and read < max_items:
        with httpx.Client(timeout=30) as c:
            body = _get(c, url, headers=_headers(), params=params).json()
        page = [normalize_message(m) for m in body.get("value", [])][:max_items - read]
        read += len(page)
        url = body.get("@odata.nextLink")
        params = None  # the next link already carries the query
        if page:
            yield page


def download_attachments(message_id: str) -> list[dict]:
    """Return file attachments as ``[{"name": str, "bytes": bytes}]``."""
    if mailbox_type() == "group":
        return _download_group_attachments(message_id)
    url = f"{GRAPH}/users/{mailbox()}/messages/{message_id}/attachments"
    out = []
    with httpx.Client(timeout=60) as c:
        r = _get(c, url, headers=_headers())
        for a in r.json().get("value", []):
            if a.get("@odata.type", "").endswith("fileAttachment") and a.get("contentBytes"):
                out.append({"name": a.get("name", ""), "bytes": base64.b64decode(a["contentBytes"])})
    return out


def send_mail(to: str, subject: str, body: str) -> None:
    """Send a plain-text email as the signed-in user (delegated mode, needs the Mail.Send scope).

    Raises on any failure; callers decide what to show. Only delegated mode is supported:
    sending as another mailbox in app-only mode would need a tenant-wide Mail.Send permission.
    """
    if auth_mode() == "app":
        raise RuntimeError("Sending mail needs GRAPH_AUTH_MODE=delegated (signed-in sender).")
    payload = {
        "message": {
            "subject": subject,
            "body": {"contentType": "Text", "content": body},
            "toRecipients": [{"emailAddress": {"address": to}}],
        },
        "saveToSentItems": True,
    }
    with httpx.Client(timeout=30) as c:
        r = c.post(f"{GRAPH}/me/sendMail", headers=_headers(), json=payload)
        if r.status_code == 403:
            raise RuntimeError("Graph refused the send (403): the app registration or the cached sign-in "
                               "lacks Mail.Send. Add it to GRAPH_SCOPES in .env and run 'login' again.")
        r.raise_for_status()


def mark_read(message_id: str) -> bool:
    """Best-effort mark-as-read. Returns False if we lack Mail.ReadWrite."""
    if mailbox_type() == "group":
        return True  # Group conversation posts have no read/unread state in Graph.
    url = f"{GRAPH}/users/{mailbox()}/messages/{message_id}"
    try:
        with httpx.Client(timeout=30) as c:
            r = c.patch(url, headers=_headers(), json={"isRead": True})
            r.raise_for_status()
        return True
    except httpx.HTTPStatusError:
        return False  # typically 403 when only Mail.Read was granted


# ---------- Microsoft 365 Group mailbox (conversations/threads/posts) ----------

_group_id_cache: dict[str, str] = {}


def _resolve_group_id() -> str:
    """Look up the Group's object id from its email address (cached per process)."""
    addr = mailbox()
    if addr in _group_id_cache:
        return _group_id_cache[addr]
    url = f"{GRAPH}/groups"
    params = {"$filter": f"mail eq '{addr}'", "$select": "id", "$count": "true"}
    headers = {**_headers(), "ConsistencyLevel": "eventual"}
    with httpx.Client(timeout=30) as c:
        r = _get(c, url, headers=headers, params=params)
        items = r.json().get("value", [])
    if not items:
        raise RuntimeError(f"No Microsoft 365 Group found with mail '{addr}'.")
    gid = items[0]["id"]
    _group_id_cache[addr] = gid
    return gid


def _normalize_group_post(thread_id: str, topic: str, post: dict) -> dict:
    """Reduce a Graph conversationPost to the plain shape email_intake expects.

    ``id`` is a composite ``"{thread_id}:{post_id}"`` since fetching a post's
    attachments later needs both (groups have no top-level "message" lookup
    by post id alone, unlike a regular mailbox).
    """
    sender = (post.get("from") or {}).get("emailAddress") or {}
    return {
        "id": f"{thread_id}:{post.get('id', '')}",
        "subject": topic or "",
        "from_email": (sender.get("address") or "").strip(),
        "from_name": (sender.get("name") or "").strip(),
        "received": post.get("receivedDateTime") or "",
        "has_attachments": bool(post.get("hasAttachments")),
    }


def _list_group_posts(top: int = 100) -> list[dict]:
    """Recent posts across all threads in the Group's conversations, newest first.

    Groups have no per-post read state in Graph, so (unlike ``list_unread`` for a
    real mailbox) this can't filter on isRead. ``email_intake.ingest_message``'s
    existing ``source_message_id`` dedup (the ``already_seen`` status) is what
    makes repeated polling idempotent in this mode.
    """
    gid = _resolve_group_id()
    url = f"{GRAPH}/groups/{gid}/threads"
    params = {"$expand": "posts", "$orderby": "lastDeliveredDateTime desc"}
    with httpx.Client(timeout=30) as c:
        threads = _get_pages(c, url, params, top)
    out = []
    for t in threads:
        topic = t.get("topic") or ""
        for p in t.get("posts") or []:
            out.append(_normalize_group_post(t.get("id", ""), topic, p))
    out.sort(key=lambda m: m["received"], reverse=True)
    return out


def _download_group_attachments(message_id: str) -> list[dict]:
    thread_id, _, post_id = message_id.partition(":")
    url = f"{GRAPH}/groups/{_resolve_group_id()}/threads/{thread_id}/posts/{post_id}/attachments"
    out = []
    with httpx.Client(timeout=60) as c:
        r = _get(c, url, headers=_headers())
        for a in r.json().get("value", []):
            if a.get("@odata.type", "").endswith("fileAttachment") and a.get("contentBytes"):
                out.append({"name": a.get("name", ""), "bytes": base64.b64decode(a["contentBytes"])})
    return out
