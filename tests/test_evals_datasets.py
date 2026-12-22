import json

import pytest

from evals import datasets as ds


def _write(root, cases, name="review", version=1):
    d = root / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "meta.json").write_text(json.dumps({
        "name": name, "version": version, "description": "t", "author": "dev", "created_on": "2026-12-22",
        "metrics": [{"name": "x", "target": 0.9, "direction": "min"}]}), encoding="utf-8")
    (d / "cases.jsonl").write_text("\n".join(json.dumps(c) for c in cases) + "\n", encoding="utf-8")


def _case(cid="c1", text="Python developer, jo@example.com", **over):
    c = {"id": cid, "input": {"resume": text}, "expected": [{"value": "x", "source": "construction"}],
         "basis": "built that way", "disputed": None}
    c.update(over)
    return c


def test_valid_set_loads(tmp_path):
    _write(tmp_path, [_case("a"), _case("b")])
    s = ds.load("review", tmp_path)
    assert s.version == 1 and [c.id for c in s.active] == ["a", "b"]
    assert s.metrics["x"].passes(0.95) and not s.metrics["x"].passes(0.5)


@pytest.mark.parametrize("bad", [
    {"basis": ""},
    {"expected": [{"value": "x", "source": "expert"}]},
    {"expected": "x"},
])
def test_invalid_cases_refused(tmp_path, bad):
    _write(tmp_path, [_case(**bad)])
    with pytest.raises(ds.DatasetError):
        ds.load("review", tmp_path)


def test_duplicate_ids_and_unknown_set(tmp_path):
    _write(tmp_path, [_case("a"), _case("a")])
    with pytest.raises(ds.DatasetError, match="duplicate"):
        ds.load("review", tmp_path)
    with pytest.raises(ds.DatasetError, match="unknown"):
        ds.load("nope", tmp_path)


@pytest.mark.parametrize("text,ok", [
    ("Contact someone@gmail.com", False),
    ("Call +1 415 555 2671", False),
    ("Contact jo@example.com or ana@acme.test", True),
    ("Call +1 (415) 555-0142", True),
    ("Call 555-0142", True),
])
def test_real_data_guard(tmp_path, text, ok):
    _write(tmp_path, [_case(text=text)])
    if ok:
        ds.load("review", tmp_path)
    else:
        with pytest.raises(ds.DatasetError, match="real-looking"):
            ds.load("review", tmp_path)


def test_dispute_and_undispute_bump_version(tmp_path):
    _write(tmp_path, [_case("a"), _case("b")])
    assert ds.dispute("review", "a", "wrong basis", "dev", tmp_path) == 2
    s = ds.load("review", tmp_path)
    assert [c.id for c in s.active] == ["b"] and [c.id for c in s.disputed] == ["a"]
    assert ds.undispute("review", "a", tmp_path) == 3
    assert len(ds.load("review", tmp_path).active) == 2
    with pytest.raises(ds.DatasetError):
        ds.undispute("review", "a", tmp_path)


@pytest.mark.parametrize("text", ["Software Engineer, Acme  2016 - 2023", "BSc, State University 2012-2016"])
def test_year_ranges_are_not_phone_numbers(tmp_path, text):
    _write(tmp_path, [_case(text=text)])
    assert len(ds.load("review", tmp_path).active) == 1
