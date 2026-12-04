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
