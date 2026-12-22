from app import graph_client as gc


def test_normalize_group_post_builds_composite_id():
    post = {
        "id": "post123",
        "from": {"emailAddress": {"address": "ann@example.com", "name": "Ann Lee"}},
        "receivedDateTime": "2026-01-01T00:00:00Z",
        "hasAttachments": True,
    }
    norm = gc._normalize_group_post("thread456", "Application for Backend Engineer", post)
    assert norm == {
        "id": "thread456:post123",
        "subject": "Application for Backend Engineer",
        "from_email": "ann@example.com",
        "from_name": "Ann Lee",
        "received": "2026-01-01T00:00:00Z",
        "has_attachments": True,
    }


def test_normalize_group_post_handles_missing_sender():
    norm = gc._normalize_group_post("t1", "", {"id": "p1"})
    assert norm["from_email"] == ""
    assert norm["from_name"] == ""
    assert norm["id"] == "t1:p1"


def test_mailbox_type_defaults_to_mailbox(monkeypatch):
    monkeypatch.delenv("GRAPH_MAILBOX_TYPE", raising=False)
    assert gc.mailbox_type() == "mailbox"


def test_mailbox_type_reads_env(monkeypatch):
    monkeypatch.setenv("GRAPH_MAILBOX_TYPE", "Group")
    assert gc.mailbox_type() == "group"


def test_fetch_limit_defaults_to_100_and_is_clamped(monkeypatch):
    monkeypatch.delenv("GRAPH_FETCH_LIMIT", raising=False)
    assert gc.fetch_limit() == 100
    for raw, want in (("40", 40), ("0", 1), ("9999", 500), ("lots", 100)):
        monkeypatch.setenv("GRAPH_FETCH_LIMIT", raw)
        assert gc.fetch_limit() == want


class _Resp:
    def __init__(self, body, status_code=200, headers=None):
        self._body = body
        self.status_code = status_code
        self.headers = headers or {}

    def raise_for_status(self):
        pass

    def json(self):
        return self._body


class _Client:
    """Serves 120 items in pages of 50, as Graph does, and records each request."""

    def __init__(self):
        self.calls = []

    def get(self, url, headers=None, params=None):
        self.calls.append((url, params))
        start = 0 if params else int(url.rsplit("=", 1)[1])
        page = [{"id": str(i)} for i in range(start, min(start + 50, 120))]
        nxt = f"https://graph.example/next?skip={start + 50}" if start + 50 < 120 else None
        return _Resp({"value": page, **({"@odata.nextLink": nxt} if nxt else {})})


def test_get_pages_follows_next_links_up_to_the_limit(monkeypatch):
    monkeypatch.setattr(gc, "_headers", lambda: {})
    c = _Client()
    items = gc._get_pages(c, "https://graph.example/items", {"$orderby": "x"}, 100)
    assert [i["id"] for i in items] == [str(i) for i in range(100)]
    assert len(c.calls) == 2 and c.calls[0][1]["$top"] == "50" and c.calls[1][1] is None
    c = _Client()
    assert len(gc._get_pages(c, "https://graph.example/items", {}, 500)) == 120  # stops at the end


def test_get_retries_temporary_errors_then_succeeds(monkeypatch):
    waits = []
    monkeypatch.setattr(gc, "_sleep", waits.append)
    replies = [_Resp({}, 503), _Resp({}, 429, {"Retry-After": "7"}), _Resp({"value": [1]})]

    class C:
        def get(self, url, **kw):
            return replies.pop(0)
    assert gc._get(C(), "u").json() == {"value": [1]}
    assert waits == [2, 7.0]


def test_get_gives_up_after_three_attempts(monkeypatch):
    import httpx
    import pytest
    monkeypatch.setattr(gc, "_sleep", lambda s: None)
    req = httpx.Request("GET", "https://graph.example/x")

    class C:
        calls = 0

        def get(self, url, **kw):
            C.calls += 1
            return httpx.Response(503, request=req)
    with pytest.raises(httpx.HTTPStatusError):
        gc._get(C(), "https://graph.example/x")
    assert C.calls == 3
