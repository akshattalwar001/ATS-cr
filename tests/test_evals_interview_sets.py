"""Interview evaluation sets with agents and judge stubbed (spec 005 T034). Offline."""
import asyncio
import sys
import types

import pytest

from evals import datasets as ds
from evals import judges
from evals.runner import Context, Opts, apply_targets, decide_status
from evals.sets import interview_grader, interview_questions, interview_report


def _case(cid, kind, expected, difficulty="medium", base="medium"):
    return ds.GoldenCase(id=cid, input={"question": "Q", "reference_answer": "R", "answer": "A",
                                        "answer_kind": kind, "difficulty": difficulty, "base_difficulty": base},
                         expected=[{"value": expected, "source": "construction"}], basis="b")


def _out(verdict, score):
    return {"verdict": verdict, "score": score}


def test_grader_scores_agreement_padding_and_monotonicity():
    cases = [_case("a:strong", "strong", "correct"), _case("a:wrong", "wrong", "incorrect"),
             _case("a:padded", "padded_wrong", "incorrect"),
             _case("b:partial", "partial", "partially_correct", difficulty="all", base="medium")]
    by_case = {
        "a:strong": {"medium": [_out("correct", 100)] * 3},
        "a:wrong": {"medium": [_out("incorrect", 0)] * 3},
        "a:padded": {"medium": [_out("partially_correct", 50)] * 3},                 # fooled by padding
        "b:partial": {"easy": [_out("partially_correct", 40)] * 3,
                      "medium": [_out("partially_correct", 50)] * 3,                 # harder tier scored higher
                      "hard": [_out("partially_correct", 50)] * 3},
    }
    r = interview_grader.SET.score(cases, by_case, {}, interview_grader.SetResult(name="interview_grader"))
    m = {x.name: x for x in r.metrics}
    assert m["verdict_agreement"].value == pytest.approx(3 / 4)
    assert m["padded_wrong_pass_rate"].value == 1.0
    assert m["tier_monotonicity_violations"].value == 1.0
    assert m["verdict_stability"].value == 1.0
    reasons = " ".join(f["reason"] for f in r.failing)
    assert "padded wrong answer graded partially_correct" in reasons and "harder tier" in reasons
    assert r.extra["per_case"]["verdict_agreement"]["a:padded"] == 0


def test_grader_unstable_verdict_and_failed_case():
    cases = [_case("x", "strong", "correct"), _case("y", "strong", "correct")]
    by_case = {"x": {"medium": [_out("correct", 100), _out("partially_correct", 60)]}}
    r = interview_grader.SET.score(cases, by_case, {"y": "agent failed: RuntimeError: down"},
                                   interview_grader.SetResult(name="interview_grader"))
    m = {x.name: x for x in r.metrics}
    assert m["verdict_stability"].value == 0.0
    assert r.cases_failed_to_run == 1 and r.errors[0]["id"] == "y"
    # an agent failure is never counted as an incorrect verdict
    assert m["verdict_agreement"].n == 1


def test_grader_run_calls_agent_without_posting_or_resume(monkeypatch):
    calls = []

    async def fake_run(agent, span=None, **kw):
        assert agent == "evaluation" and set(kw) == {"question", "answer", "correct_answer", "difficulty",
                                                     "research_notes"}
        calls.append((kw["question"], kw["answer"], kw["correct_answer"], kw["difficulty"], kw["research_notes"]))
        return _out("correct", 100)
    from app.interview import graph
    monkeypatch.setattr(graph, "run", fake_run)   # the product's interview graph (specs/011)
    cases = [_case("a:strong", "strong", "correct"), _case("b:partial", "partial", "partially_correct", difficulty="all")]
    r = asyncio.run(interview_grader.SET.run(cases, Opts(repeats=2), Context(2)))
    assert len(calls) == 2 + 3 * 2
    assert all(c[4] == "" for c in calls)  # no research notes, no posting, no resume
    assert {c[3] for c in calls} == {"medium", "easy", "hard"}
    assert r.cases_failed_to_run == 0


QCASE = ds.GoldenCase(id="q01", input={
    "company": "Northwind Labs", "role": "Backend Engineer", "difficulty": "medium",
    "posting": {"title": "Backend Engineer", "location": "Remote", "description": "APIs", "required_skills": ["python"],
                "nice_skills": [], "min_years": 3, "education_level": "bachelor"},
    "candidate": {"name": "Priya Raman", "email": "priya.raman@example.com", "phone": "+1 (202) 555-0101"},
    "resume_text": "x"}, expected=[{"value": "no_contact_details", "source": "construction"}], basis="b")


def test_questions_contact_leak_fails_and_judge_is_unverified():
    outs = [[{"question": "Priya, how would you design a REST API?", "reference": ""},
             {"question": "Explain database indexes.", "reference": ""}]]
    judged = {"q01": [{"on_posting": True, "fits_tier": True}, {"on_posting": False, "fits_tier": True, "reason": "off"}]}
    r = interview_questions.SET.score([QCASE], outs, judged, interview_questions.SetResult(name="interview_questions"))
    m = {x.name: x for x in r.metrics}
    assert m["questions_with_contact_details"].value == 0.5
    assert m["questions_on_posting"].unverified and m["questions_on_posting"].value == 0.5
    apply_targets(r, {"questions_with_contact_details": ds.Metric("questions_with_contact_details", 0, "max", 0)})
    assert decide_status(r) == "failed"
    # with no leak, a bad judge verdict alone does not fail the set
    outs = [[{"question": "How would you design a REST API?", "reference": ""}]]
    r = interview_questions.SET.score([QCASE], outs, {"q01": [{"on_posting": False, "fits_tier": False}]},
                                      interview_questions.SetResult(name="interview_questions"))
    apply_targets(r, {"questions_with_contact_details": ds.Metric("questions_with_contact_details", 0, "max", 0)})
    assert decide_status(r) == "passed"


def test_questions_context_is_masked():
    ctx = interview_questions._context(ds.GoldenCase(id="q", input={
        **QCASE.input, "resume_text": "\n".join(["Priya Raman", "priya.raman@example.com | +1 (202) 555-0101", "",
                                                 "Experience", "Software Engineer, Acme Corp  Jan 2020 - Present",
                                                 "- Built Python services and REST APIs for booking with a team of "
                                                 "four engineers, cutting incidents by a third over two years of work",
                                                 "Skills", "python, sql, rest, docker, kubernetes, testing"])},
        expected=QCASE.expected, basis="b"))
    text = str(ctx)
    assert "Priya" not in text and "example.com" not in text and "555-0101" not in text


def test_report_unsupported_statement_is_unverified():
    case = ds.GoldenCase(id="r01", input={"company": "c", "role": "r", "difficulty": "easy", "transcript": []},
                         expected=[{"value": "all_supported", "source": "construction"}], basis="b")
    judged = {"r01": {"statements": [{"text": "Strong at SQL", "supported": True},
                                     {"text": "Led a team of ten", "supported": False}]}}
    r = interview_report.SET.score([case], [{"headline": "h"}], judged, interview_report.SetResult(name="interview_report"))
    m = r.metrics[0]
    assert m.value == 1.0 and m.unverified
    assert decide_status(r) == "passed"
    r = interview_report.SET.score([case], [RuntimeError("down")], {}, interview_report.SetResult(name="interview_report"))
    assert r.cases_failed_to_run == 1


def test_judges_unavailable_without_key():
    assert not judges.available()
