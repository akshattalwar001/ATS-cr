"""AI judges for checks a rule cannot settle (research R12).

Judge results are unverified in this version (no human labels): they are reported but never decide a
set's pass or fail (FR-023). The self-check on control cases (User Story 3) lives in `self_check`.
"""
from __future__ import annotations

import json
import os
import re
import time
from datetime import date
from pathlib import Path

from .fingerprint import file_fingerprint

HERE = Path(__file__).resolve().parent
JUDGES = HERE / "judges"
CONTROLS = HERE / "controls"
SELF_CHECKS = HERE / "baselines" / "judges"
DEFAULT_MODEL = "claude-haiku-4-5-20251001"
ACCURACY_WARN = 0.90
FLIP_WARN = 0.10


def model() -> str:
    return os.getenv("EVAL_JUDGE_MODEL", DEFAULT_MODEL)


def available() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY"))


def instructions(judge: str) -> str:
    p = JUDGES / f"{judge}.md"
    if not p.is_file():
        raise FileNotFoundError(f"no judge instructions at {p}")
    return p.read_text(encoding="utf-8")


def fingerprint(judge: str) -> str:
    return file_fingerprint(JUDGES / f"{judge}.md", model())


def _call_model(system: str, user: str) -> str:
    """The one live call. Tests replace this function."""
    import anthropic
    client = anthropic.Anthropic()
    for attempt in range(4):
        try:
            msg = client.messages.create(model=model(), max_tokens=800, system=system,   # SDK 2.x: no temperature
                                         messages=[{"role": "user", "content": user}])
            return msg.content[0].text
        except anthropic.RateLimitError:
            if attempt == 3:
                raise
            time.sleep(min(2 ** attempt * 2, 20))
    raise RuntimeError("unreachable")


def ask(judge: str, payload: dict) -> dict | None:
    """Ask a judge for a JSON verdict on `payload`. None on any failure."""
    try:
        text = _call_model(instructions(judge), json.dumps(payload, ensure_ascii=False, indent=1))
        m = re.search(r"\{.*\}", text, re.S)
        return json.loads(m.group(0)) if m else None
    except Exception:
        return None


def ask_both_orders(judge: str, a: str, b: str, extra: dict | None = None) -> tuple[dict | None, dict | None]:
    """For pairwise judges: ask with (a, b) and with (b, a) to measure order bias."""
    base = dict(extra or {})
    return ask(judge, {**base, "a": a, "b": b}), ask(judge, {**base, "a": b, "b": a})


# ---------------------------------------------------------------- self-check (User Story 3)

def load_controls(judge: str, root: Path | None = None) -> list[dict]:
    p = (root or CONTROLS) / f"{judge}.jsonl"
    if not p.is_file():
        raise FileNotFoundError(f"no control cases at {p}")
    out = []
    for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        c = json.loads(line)
        for k in ("id", "input", "expected", "basis"):
            if k not in c:
                raise ValueError(f"{p.name} line {i}: missing '{k}'")
        out.append(c)
    return out


def verdict_of(judge: str, reply: dict | None):
    """Reduce a judge reply to the value compared with a control's `expected`."""
    if reply is None:
        return None
    key = {"review_support": "supported", "question_on_posting": "on_posting",
           "report_support": "all_supported"}.get(judge)
    if judge == "report_support" and "statements" in reply:
        return all(s.get("supported") for s in reply["statements"])
    return reply.get(key) if key else reply


PAIRWISE: set[str] = set()  # none of the current judges compare two candidate texts


def self_check(judge: str, root: Path | None = None) -> dict:
    controls = load_controls(judge, root)
    correct = consistent = flips = pair_n = answered = 0
    for c in controls:
        r1, r2 = ask(judge, c["input"]), ask(judge, c["input"])
        v1, v2 = verdict_of(judge, r1), verdict_of(judge, r2)
        if v1 is not None:
            answered += 1
            correct += int(v1 == c["expected"])
        if v1 is not None and v2 is not None:
            consistent += int(v1 == v2)
        if judge in PAIRWISE and {"a", "b"} <= set(c["input"]):
            x, y = ask_both_orders(judge, c["input"]["a"], c["input"]["b"])
            if x is not None and y is not None:
                pair_n += 1
                flips += int(verdict_of(judge, x) != verdict_of(judge, y))
    n = len(controls)
    acc = correct / answered if answered else None
    rep = consistent / answered if answered else None
    flip = flips / pair_n if pair_n else None
    warnings = []
    if acc is None:
        warnings.append("judge gave no usable answers")
    elif acc < ACCURACY_WARN:
        warnings.append(f"control accuracy {acc:.2f} below {ACCURACY_WARN}")
    if flip is not None and flip > FLIP_WARN:
        warnings.append(f"flip rate {flip:.2f} above {FLIP_WARN}")
    if answered < n:
        warnings.append(f"{n - answered} of {n} controls got no usable answer")
    return {"judge": judge, "fingerprint": fingerprint(judge), "model": model(), "controls": n,
            "control_accuracy": acc, "repeat_consistency": rep, "flip_rate": flip, "warnings": warnings,
            "checked_on": date.today().isoformat()}


def save_self_check(result: dict, out_dir: Path | None = None) -> Path:
    out = out_dir or SELF_CHECKS
    out.mkdir(parents=True, exist_ok=True)
    p = out / f"{result['judge']}.json"
    if p.is_file():
        prev = json.loads(p.read_text(encoding="utf-8"))
        result = {**result, "previous": {k: prev.get(k) for k in
                                         ("fingerprint", "model", "control_accuracy", "repeat_consistency",
                                          "flip_rate", "checked_on")}}
    p.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return p


def stored_self_check(judge: str, out_dir: Path | None = None) -> dict | None:
    p = (out_dir or SELF_CHECKS) / f"{judge}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None


def is_stale(judge: str, out_dir: Path | None = None) -> bool:
    s = stored_self_check(judge, out_dir)
    return s is None or s.get("fingerprint") != fingerprint(judge)
