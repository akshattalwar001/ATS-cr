"""specs/015 FR-011, FR-012: the decision is beside every tab, and automatic decisions stay marked and overturnable."""
import pytest
from test_shortlisting import get, jid, make_app, setup_module, strong, REJECT, JOB_A  # noqa: F401  (sets the test database)
from test_shortlisting import recruiter  # noqa: F401
from test_profile_tabs import TABS

from app import graph_client


def _panel(c, aid, tab="overview"):
    page = c.get(f"/recruiter/applications/{aid}?tab={tab}").text
    return page.split('<aside class="decision"')[1].split("</aside>")[0]


@pytest.mark.usefixtures("open_lock")
def test_automatic_shortlist_and_the_decision_form_are_on_every_tab(recruiter):
    aid = make_app(strong("panel1"), job_id=jid(JOB_A))
    for tab in TABS:
        panel = _panel(recruiter, aid, tab)
        for words in ["Shortlisted automatically", "threshold of", "Confirm shortlist", "Overturn", "Your decision",
                      f"/recruiter/applications/{aid}/decide"]:
            assert words in panel, (tab, words)


def test_automatic_rejection_shows_reason_confirm_overturn_and_resend(recruiter, monkeypatch):
    aid = make_app(strong("panel2", roles=REJECT), job_id=jid(JOB_A))
    panel = _panel(recruiter, aid)
    for words in ["Rejected automatically by resume screening", "A serious finding triggered this",
                  "Confirm rejection and notify candidate", f"{aid}/screening/overturn"]:
        assert words in panel, words

    def refused(to, subject, body):
        raise RuntimeError("403")
    monkeypatch.setenv("INVITE_SEND", "1")   # "Resend notice" shows only after a real send has failed
    monkeypatch.setattr(graph_client, "send_mail", refused)
    recruiter.post(f"/recruiter/applications/{aid}/screening/confirm", data={"tab": "overview"})
    panel = _panel(recruiter, aid)
    for words in ["Rejected automatically by resume screening", "Confirmed by", "Resend notice",
                  f"{aid}/screening/overturn"]:
        assert words in panel, words
