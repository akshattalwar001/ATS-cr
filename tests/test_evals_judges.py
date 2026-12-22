"""Judge self-check on control cases (spec 005 US3, T042). The judge model is stubbed; offline."""
import json

import pytest

from evals import judges


@pytest.fixture
def jdir(tmp_path, monkeypatch):
    (tmp_path / "judges").mkdir()
    (tmp_path / "controls").mkdir()
    (tmp_path / "judges" / "review_support.md").write_text("Decide support.", encoding="utf-8")
    rows = [{"id": f"y{i}", "input": {"claim": f"yes {i}", "resume": "r"}, "expected": True, "basis": "b"} for i in range(5)]
    rows += [{"id": f"n{i}", "input": {"claim": f"no {i}", "resume": "r"}, "expected": False, "basis": "b"} for i in range(5)]
    (tmp_path / "controls" / "review_support.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    monkeypatch.setattr(judges, "JUDGES", tmp_path / "judges")
    monkeypatch.setattr(judges, "CONTROLS", tmp_path / "controls")
    monkeypatch.setattr(judges, "SELF_CHECKS", tmp_path / "checks")
    return tmp_path


def _stub(monkeypatch, decide):
    monkeypatch.setattr(judges, "_call_model", lambda system, user: json.dumps({"supported": decide(json.loads(user))}))


def test_perfect_judge(jdir, monkeypatch):
    _stub(monkeypatch, lambda p: p["claim"].startswith("yes"))
    r = judges.self_check("review_support")
    assert r["control_accuracy"] == 1.0 and r["repeat_consistency"] == 1.0 and r["warnings"] == []
    assert r["controls"] == 10 and r["flip_rate"] is None


def test_low_accuracy_and_inconsistency_warn(jdir, monkeypatch):
    calls = {"n": 0}

    def decide(p):
        calls["n"] += 1
        return calls["n"] % 2 == 0          # alternates: inconsistent and about half wrong
    _stub(monkeypatch, decide)
    r = judges.self_check("review_support")
    assert r["control_accuracy"] < 0.9 and r["repeat_consistency"] == 0.0
    assert any("below" in w for w in r["warnings"])


def test_unusable_answers_are_reported(jdir, monkeypatch):
    monkeypatch.setattr(judges, "_call_model", lambda s, u: "no json here")
    r = judges.self_check("review_support")
    assert r["control_accuracy"] is None and "no usable answers" in r["warnings"][0]


def test_flip_rate_for_pairwise(jdir, monkeypatch):
    rows = [{"id": f"p{i}", "input": {"a": "first", "b": "second"}, "expected": "a", "basis": "b"} for i in range(4)]
    (jdir / "controls" / "pair.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    (jdir / "judges" / "pair.md").write_text("Pick the better.", encoding="utf-8")
    monkeypatch.setattr(judges, "PAIRWISE", {"pair"})
    # always prefers whatever is shown first: maximal order bias
    monkeypatch.setattr(judges, "_call_model", lambda s, u: json.dumps({"winner": json.loads(u)["a"]}))
    monkeypatch.setattr(judges, "verdict_of", lambda judge, reply: reply.get("winner") if reply else None)
    r = judges.self_check("pair")
    assert r["flip_rate"] == 1.0 and any("flip rate" in w for w in r["warnings"])


def test_stale_when_instructions_change(jdir, monkeypatch):
    _stub(monkeypatch, lambda p: p["claim"].startswith("yes"))
    assert judges.is_stale("review_support")
    judges.save_self_check(judges.self_check("review_support"))
    assert not judges.is_stale("review_support")
    (jdir / "judges" / "review_support.md").write_text("Decide support, strictly.", encoding="utf-8")
    assert judges.is_stale("review_support")


def test_report_support_verdict_reduces_statements():
    assert judges.verdict_of("report_support", {"statements": [{"supported": True}, {"supported": False}]}) is False
    assert judges.verdict_of("report_support", {"statements": [{"supported": True}]}) is True
    assert judges.verdict_of("question_on_posting", {"on_posting": True}) is True


def test_repo_controls_are_well_formed():
    for j in ("question_on_posting", "report_support", "review_support"):
        rows = judges.load_controls(j)
        assert len(rows) >= 20
        assert all(isinstance(r["expected"], bool) and r["basis"] for r in rows)
        assert (judges.JUDGES / f"{j}.md").is_file()


def test_previous_self_check_is_kept(jdir, monkeypatch):
    _stub(monkeypatch, lambda p: p["claim"].startswith("yes"))
    judges.save_self_check(judges.self_check("review_support"))
    _stub(monkeypatch, lambda p: True)
    judges.save_self_check(judges.self_check("review_support"))
    s = judges.stored_self_check("review_support")
    assert s["control_accuracy"] == 0.5 and s["previous"]["control_accuracy"] == 1.0
