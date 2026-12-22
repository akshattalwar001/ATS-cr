import pytest

from evals import metrics as m


def test_raw_agreement():
    assert m.raw_agreement(["a", "b", "c"], ["a", "b", "x"]) == pytest.approx(2 / 3)
    assert m.raw_agreement([], []) is None
    with pytest.raises(ValueError):
        m.raw_agreement(["a"], [])


def test_kappa_perfect_chance_and_single_class():
    assert m.cohen_kappa(["a", "b", "a", "b"], ["a", "b", "a", "b"]) == pytest.approx(1.0)
    # Rater 2 always says "a"; observed 0.5 equals chance 0.5.
    assert m.cohen_kappa(["a", "b", "a", "b"], ["a", "a", "a", "a"]) == pytest.approx(0.0)
    assert m.cohen_kappa(["a", "a"], ["a", "a"]) is None
    assert m.cohen_kappa([], []) is None


def test_kappa_known_value():
    # Classic 2x2 example: 20 yes/yes, 5 yes/no, 10 no/yes, 15 no/no -> kappa 0.4
    e = ["y"] * 25 + ["n"] * 25
    a = ["y"] * 20 + ["n"] * 5 + ["y"] * 10 + ["n"] * 15
    assert m.cohen_kappa(e, a) == pytest.approx(0.4)


def test_spearman():
    assert m.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0)
    assert m.spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)
    assert m.spearman([1, 1, 1], [1, 2, 3]) is None
    assert m.spearman([1], [2]) is None


def test_wilson_bounds():
    lo, hi = m.wilson_interval(0, 20)
    assert lo == 0.0 and 0 < hi < 0.2
    lo, hi = m.wilson_interval(20, 20)
    assert hi == 1.0 and 0.8 < lo < 1
    lo, hi = m.wilson_interval(10, 20)
    assert lo < 0.5 < hi
    assert m.wilson_interval(0, 0) is None


def test_impact_ratios():
    r = m.impact_ratios({"A": 0.5, "B": 0.35})
    assert r["A"] == 1.0 and r["B"] == pytest.approx(0.7)
    assert m.impact_ratios({"A": 0.5, "B": 0.45})["B"] == pytest.approx(0.9)
    assert m.impact_ratios({"A": 0.0, "B": 0.0}) == {"A": None, "B": None}


def test_precision_recall_and_spread():
    assert m.precision_recall(9, 1, 3) == (0.9, 0.75)
    assert m.precision_recall(0, 0, 0) == (None, None)
    s = m.spread([60, 70, 80])
    assert s["range"] == 20 and s["mean"] == 70 and s["sd"] == pytest.approx(8.1649, rel=1e-3)
    assert m.spread([]) is None
