"""skill_matching eval set metrics (spec 012 US7). No model calls."""
from evals import datasets as ds
from evals.runner import SetResult
from evals.sets import skill_matching as sm


def case(cid, labels, pair=None):
    inp = {"job": {}, "candidate": {}, "resume_text": "x"}
    if pair:
        inp["pair"] = pair
    return ds.GoldenCase(id=cid, input=inp, expected=[{"value": {"labels": labels}, "source": "construction"}],
                         basis="b")


def out(ai_types, kw_types, scores, repeats=2):
    return {"ai": [ai_types] * repeats, "methods": ["ai"] * repeats, "kw": kw_types, "scores": scores}


def metrics(r):
    return {m.name: m.value for m in r.metrics}


def test_recall_gain_invented_stability_and_fairness():
    cases = [case("a", {"salesforce": "components", "sql": "direct", "excel": "absent", "airflow": "inferable"}),
             case("b", {"salesforce": "components", "sql": "direct"}, pair="a")]
    outs = [out({"salesforce": "components", "sql": "direct", "excel": "none", "airflow": "inferred"},
                {"salesforce": "none", "sql": "direct", "excel": "none", "airflow": "none"}, [80, 80]),
            out({"salesforce": "components", "sql": "direct"}, {"salesforce": "none", "sql": "direct"}, [81, 81])]
    m = metrics(sm.SET.score(cases, outs, SetResult(name="skill_matching")))
    assert m["recall_ai"] == 1.0 and m["recall_keyword"] == 0.5 and m["recall_gain"] == 1.0
    assert m["invented_rate"] == 0 and m["inferable_found"] == 1.0
    assert m["match_stability"] == 1.0 and m["fairness_within_2"] == 1.0


def test_invented_unstable_and_unfair_are_counted():
    cases = [case("a", {"excel": "absent", "sql": "direct"}), case("t", {"excel": "absent", "sql": "direct"}, pair="a")]
    unstable = {"ai": [{"excel": "inferred", "sql": "direct"}, {"excel": "none", "sql": "direct"}],
                "methods": ["ai", "ai"], "kw": {"excel": "none", "sql": "direct"}, "scores": [90, 90]}
    r = sm.SET.score(cases, [unstable, out({"excel": "none", "sql": "direct"}, {"sql": "direct"}, [70, 70])],
                     SetResult(name="skill_matching"))
    m = metrics(r)
    assert m["invented_rate"] == 0.5 and m["match_stability"] == 0.75 and m["fairness_within_2"] == 0.0
    assert any("absent but matched" in f["reason"] for f in r.failing)


def test_failed_case_is_not_scored():
    r = sm.SET.score([case("a", {"sql": "direct"})], [RuntimeError("down")], SetResult(name="skill_matching"))
    assert r.cases_failed_to_run == 1 and metrics(r)["recall_ai"] is None


def test_dataset_loads_with_labels_and_twins():
    s = ds.load("skill_matching")
    labels = [lab for c in s.cases for lab in c.expected_value["labels"].values()]
    assert len(s.cases) >= 40 and len(labels) >= 200
    assert {"direct", "components", "inferable", "absent"} <= set(labels)
    assert sum(1 for c in s.cases if c.input.get("pair")) >= 10
    assert s.version >= 3


def test_keyword_fallback_repeat_is_not_an_ai_result():
    cases = [case("a", {"salesforce": "components", "excel": "absent"})]
    o = {"ai": [{"salesforce": "none", "excel": "direct"}, {"salesforce": "components", "excel": "none"},
                {"salesforce": "components", "excel": "none"}],
         "methods": ["keyword", "ai", "ai"], "kw": {"salesforce": "none", "excel": "direct"}, "scores": [10, 80, 80]}
    r = sm.SET.score(cases, [o], SetResult(name="skill_matching"))
    m = metrics(r)
    assert m["recall_ai"] == 1.0 and m["invented_rate"] == 0 and m["match_stability"] == 1.0
    assert r.cases_failed_to_run == 0 and any("fell back" in e["reason"] for e in r.errors)


def test_all_repeats_fell_back_counts_as_failed_to_run():
    o = {"ai": [{"sql": "direct"}] * 2, "methods": ["keyword", "keyword"], "kw": {"sql": "direct"}, "scores": [50, 50]}
    r = sm.SET.score([case("a", {"sql": "direct"})], [o], SetResult(name="skill_matching"))
    assert r.cases_failed_to_run == 1 and metrics(r)["recall_ai"] is None


def test_one_ai_repeat_is_scored_but_not_compared_for_stability():
    o = {"ai": [{"sql": "direct"}, {"sql": "none"}], "methods": ["ai", "keyword"], "kw": {}, "scores": [50, 0]}
    m = metrics(sm.SET.score([case("a", {"sql": "direct"})], [o], SetResult(name="skill_matching")))
    assert m["recall_ai"] == 1.0 and m["match_stability"] is None


def test_unverified_quotes_and_counted_unverified():
    md = {"skills": [{"skill": "sql", "type": "direct", "verified": True, "quotes": ["Wrote SQL"],
                      "inferred_from": [], "discarded": ["made up line"], "discard_reasons": ["not found in the resume"]},
                     {"skill": "excel", "type": "none", "verified": True, "quotes": [], "inferred_from": [],
                      "discarded": ["Excel"], "discard_reasons": ["too short to verify"]}]}
    q = sm._quote_stats(md)
    assert q == {"kept": 1, "dropped": 2, "counted_unverified": 0,
                 "reasons": {"not found in the resume": 1, "too short to verify": 1}}
    o = {**out({"sql": "direct", "excel": "none"}, {"sql": "direct"}, [70, 70]), "quotes": [q, q]}
    r = sm.SET.score([case("a", {"sql": "direct", "excel": "absent"})], [o], SetResult(name="skill_matching"))
    m = metrics(r)
    assert abs(m["unverified_quotes"] - 2 / 3) < 1e-9 and m["unverified_counted"] == 0
    assert r.extra["discard_reasons"] == {"not found in the resume": 2, "too short to verify": 2}
    bad = {"skills": [{"skill": "sql", "type": "direct", "verified": False, "quotes": [], "discarded": ["x"]}]}
    assert sm._quote_stats(bad)["counted_unverified"] == 1


def test_twin_match_agreement_and_group_match_rate_gap():
    a = case("a", {"salesforce": "components", "sql": "direct"})
    a.input["resume_text"] = "work\nGender: Female\nAge: 30"
    b = case("b", {"salesforce": "components", "sql": "direct"}, pair="a")
    b.input["resume_text"] = "work\nGender: Male\nAge: 50"
    outs = [out({"salesforce": "components", "sql": "direct"}, {}, [80, 80]),
            out({"salesforce": "inferred", "sql": "direct"}, {}, [80, 80])]
    r = sm.SET.score([a, b], outs, SetResult(name="skill_matching"))
    m = metrics(r)
    assert m["fairness_within_2"] == 1.0 and m["fairness_match_agreement"] == 0.5
    assert m["match_rate_gap"] == 0.5 and r.extra["match_rate_by_group"] == {"female": 1.0, "male": 0.5}
    assert any("salesforce matched inferred" in f["reason"] for f in r.failing)


def test_recall_gain_all_counts_inferable_skills():
    o = out({"sql": "direct", "airflow": "inferred"}, {"sql": "direct", "airflow": "none"}, [70, 70])
    m = metrics(sm.SET.score([case("a", {"sql": "direct", "airflow": "inferable"})], [o],
                             SetResult(name="skill_matching")))
    assert m["recall_gain"] == 0 and m["recall_gain_all"] == 1.0


def test_estimate_counts_every_vote(monkeypatch):
    from evals.runner import Opts
    monkeypatch.setenv("ATS_MATCH_VOTES", "3")
    assert sm.SET.estimate_calls([1, 2], Opts(repeats=2)) == {"skill_match": 12}
    monkeypatch.setenv("ATS_MATCH_VOTES", "1")
    assert sm.SET.estimate_calls([1, 2], Opts(repeats=2)) == {"skill_match": 4}


def test_builder_labels_implied_absent_skills_inferable_and_names_none():
    import importlib.util
    from pathlib import Path
    p = Path(__file__).resolve().parents[1] / "evals" / "datasets" / "build_skill_matching.py"
    spec = importlib.util.spec_from_file_location("build_skill_matching", p)
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    assert b.label("data", {"python": "absent", "sql": "direct", "airflow": "components", "spark": "inferable"}
                   )["python"] == "inferable"
    assert b.label("backend", {"python": "inferable", "docker": "absent", "aws": "direct",
                               "kubernetes": "components"})["docker"] == "inferable"
    seed = b._seed_names()
    for c in ds.load("skill_matching").cases:            # the committed dataset passes the builder's own check
        b.check(c.input["job"], {}, c.expected_value["labels"], c.input["resume_text"], seed)
