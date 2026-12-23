"""Load and validate evaluation datasets (data-model.md: EvaluationSet, GoldenCase).

Deliberately imports nothing from `app`, so it can run before `evals.isolation.isolate()`.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

ROOT = Path(os.getenv("EVAL_DATASETS_DIR") or Path(__file__).resolve().parent / "datasets")

SET_NAMES = ("interview_grader", "interview_questions", "interview_report", "review", "llm_score",
             "fairness", "screening", "skill_matching")

# Same pattern as app.parser.EMAIL_RE / PHONE_RE, copied so this module never imports the app.
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"(?:\+?\d[\d\s().-]{8,}\d)")
SAFE_EMAIL_DOMAINS = ("example.com", "example.org", "example.net")


class DatasetError(Exception):
    """A dataset is malformed or holds real-looking personal data."""


@dataclass
class Metric:
    name: str
    target: float
    direction: str  # "min": value must be >= target; "max": value must be <= target
    tolerance: float = 0.05

    def passes(self, value: float | None) -> bool | None:
        if value is None:
            return None
        return value >= self.target if self.direction == "min" else value <= self.target


@dataclass
class GoldenCase:
    id: str
    input: dict
    expected: list[dict]
    basis: str
    disputed: dict | None = None

    @property
    def expected_value(self):
        return self.expected[0]["value"] if self.expected else None


@dataclass
class EvalSet:
    name: str
    version: int
    description: str
    author: str
    created_on: str
    metrics: dict[str, Metric]
    cases: list[GoldenCase] = field(default_factory=list)

    @property
    def active(self) -> list[GoldenCase]:
        return [c for c in self.cases if not c.disputed]

    @property
    def disputed(self) -> list[GoldenCase]:
        return [c for c in self.cases if c.disputed]


# ---------------------------------------------------------------- real-data guard (research R6)

def _strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _strings(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _strings(v)


def _safe_email(addr: str) -> bool:
    domain = addr.rsplit("@", 1)[-1].lower().rstrip(".")
    return domain in SAFE_EMAIL_DOMAINS or domain.endswith(".test")


YEAR_PAIR_RE = re.compile(r"^\s*(?:19|20)\d{2}\s*[-–/]\s*(?:19|20)\d{2}\s*$")


def _safe_phone(raw: str) -> bool:
    digits = re.sub(r"\D", "", raw)
    if YEAR_PAIR_RE.match(raw) or len(digits) < 10:
        return True  # a date range such as "2016 - 2023", or too short to be a full phone number
    last7 = digits[-7:]
    return last7.startswith("555") and 100 <= int(last7[3:]) <= 199


def real_data_violations(obj) -> list[str]:
    """Return every real-looking email or phone number found in any string inside `obj`."""
    found = []
    for s in _strings(obj):
        found += [e for e in EMAIL_RE.findall(s) if not _safe_email(e)]
        found += [p.strip() for p in PHONE_RE.findall(s) if not _safe_phone(p)]
    return found


# ---------------------------------------------------------------- loading

def set_dir(name: str, root: Path | None = None) -> Path:
    return (root or ROOT) / name


def _parse_case(set_name: str, line_no: int, raw: dict) -> GoldenCase:
    where = f"{set_name} line {line_no}"
    cid = raw.get("id")
    if not isinstance(cid, str) or not cid:
        raise DatasetError(f"{where}: missing case id")
    expected = raw.get("expected")
    if not isinstance(expected, list):
        raise DatasetError(f"{set_name}/{cid}: 'expected' must be a list of {{value, source}}")
    for e in expected:
        if not isinstance(e, dict) or "value" not in e:
            raise DatasetError(f"{set_name}/{cid}: each expected entry needs a value")
        if e.get("source") != "construction":
            raise DatasetError(f"{set_name}/{cid}: expected source must be 'construction' in this version "
                               "(human labelling is out of scope)")
    basis = raw.get("basis")
    if not isinstance(basis, str) or not basis.strip():
        raise DatasetError(f"{set_name}/{cid}: 'basis' must say how the expected outcome follows from the case")
    inp = raw.get("input")
    if not isinstance(inp, dict):
        raise DatasetError(f"{set_name}/{cid}: 'input' must be an object")
    bad = real_data_violations(inp)
    if bad:
        raise DatasetError(f"{set_name}/{cid}: real-looking contact details refused: {', '.join(bad)}")
    disputed = raw.get("disputed")
    if disputed is not None and not (isinstance(disputed, dict) and disputed.get("reason")):
        raise DatasetError(f"{set_name}/{cid}: 'disputed' must be null or {{reason, by, on}}")
    return GoldenCase(id=cid, input=inp, expected=expected, basis=basis, disputed=disputed)


def load(name: str, root: Path | None = None) -> EvalSet:
    if name not in SET_NAMES:
        raise DatasetError(f"unknown evaluation set '{name}'; expected one of {', '.join(SET_NAMES)}")
    d = set_dir(name, root)
    meta_path, cases_path = d / "meta.json", d / "cases.jsonl"
    if not meta_path.is_file() or not cases_path.is_file():
        raise DatasetError(f"{name}: missing {meta_path.name} or {cases_path.name} in {d}")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if meta.get("name") != name:
        raise DatasetError(f"{name}: meta.json name is '{meta.get('name')}'")
    if not isinstance(meta.get("version"), int) or meta["version"] < 1:
        raise DatasetError(f"{name}: meta.json version must be a positive integer")
    metrics = {}
    for mm in meta.get("metrics", []):
        if mm.get("direction") not in ("min", "max"):
            raise DatasetError(f"{name}: metric {mm.get('name')} needs direction 'min' or 'max'")
        metrics[mm["name"]] = Metric(mm["name"], float(mm["target"]), mm["direction"], float(mm.get("tolerance", 0.05)))
    cases, seen = [], set()
    for i, line in enumerate(cases_path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError as e:
            raise DatasetError(f"{name} line {i}: not valid JSON ({e})") from e
        case = _parse_case(name, i, raw)
        if case.id in seen:
            raise DatasetError(f"{name}: duplicate case id '{case.id}'")
        seen.add(case.id)
        cases.append(case)
    return EvalSet(name=name, version=meta["version"], description=meta.get("description", ""),
                   author=meta.get("author", ""), created_on=meta.get("created_on", ""),
                   metrics=metrics, cases=cases)


# ---------------------------------------------------------------- disputes

def _rewrite(name: str, root: Path | None, change) -> int:
    d = set_dir(name, root)
    lines = (d / "cases.jsonl").read_text(encoding="utf-8").splitlines()
    out, hit = [], False
    for line in lines:
        if not line.strip():
            continue
        raw = json.loads(line)
        if change(raw):
            hit = True
        out.append(json.dumps(raw, ensure_ascii=False))
    if not hit:
        raise DatasetError(f"{name}: no case changed")
    (d / "cases.jsonl").write_text("\n".join(out) + "\n", encoding="utf-8")
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    meta["version"] = int(meta["version"]) + 1
    (d / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return meta["version"]


def dispute(name: str, case_id: str, reason: str, by: str, root: Path | None = None) -> int:
    def change(raw):
        if raw.get("id") == case_id:
            raw["disputed"] = {"reason": reason, "by": by, "on": date.today().isoformat()}
            return True
        return False
    return _rewrite(name, root, change)


def undispute(name: str, case_id: str, root: Path | None = None) -> int:
    def change(raw):
        if raw.get("id") == case_id and raw.get("disputed"):
            raw["disputed"] = None
            return True
        return False
    return _rewrite(name, root, change)
