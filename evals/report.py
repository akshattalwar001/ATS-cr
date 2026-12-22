"""Evaluation run reports and baselines (data-model.md: EvaluationRun, Baseline)."""
from __future__ import annotations

import json
from dataclasses import asdict
from datetime import date, datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPORTS = HERE / "reports"
BASELINES = HERE / "baselines"


def new_run_id(set_names: list[str], when: datetime | None = None) -> str:
    when = when or datetime.now()
    tag = "all" if len(set_names) > 3 else "+".join(set_names)
    return f"{when:%Y%m%d-%H%M%S}-{tag}"


def _metric_dict(mr) -> dict:
    d = asdict(mr)
    if d.get("ci"):
        d["ci_low"], d["ci_high"] = d["ci"]
    d.pop("ci", None)
    return d


def build(run_id: str, started_at: datetime, finished_at: datetime, results: list, config: dict,
          calls: dict, comparison: dict | None = None) -> dict:
    return {
        "run_id": run_id,
        "started_at": started_at.isoformat(),
        "finished_at": finished_at.isoformat(),
        "sets": [r.name for r in results],
        "config": config,
        "calls": calls,
        "results": {r.name: {
            "status": r.status,
            "duration_s": r.duration_s,
            "cases_total": r.cases_total,
            "cases_failed_to_run": r.cases_failed_to_run,
            "case_ids": r.case_ids,
            "metrics": [_metric_dict(m) for m in r.metrics],
            "failing": r.failing,
            "errors": r.errors,
            "extra": r.extra,
        } for r in results},
        "comparison": comparison or {},
    }


def _fmt(v) -> str:
    if v is None:
        return "n/a"
    if isinstance(v, float):
        return f"{v:.3f}"
    return str(v)


def to_markdown(rep: dict) -> str:
    lines = [f"# Evaluation run {rep['run_id']}", "",
             f"Started {rep['started_at']}, finished {rep['finished_at']}.",
             f"Calls: estimated {rep['calls'].get('estimated')}, made {rep['calls'].get('made')}, "
             f"failed {rep['calls'].get('failed')}; estimated cost ${rep['calls'].get('cost_usd_estimate')}.", ""]
    cfg = rep.get("config", {})
    if rep.get("phoenix"):
        lines += ["## Phoenix", ""] + [f"- {n}: " + (f"[experiment]({p['url']}) in dataset `{p.get('dataset')}`, "
                                                     f"{p.get('runs')} runs, {p.get('annotations')} trace annotations"
                                                     if p.get("url") else p.get("status", "")) for n, p in rep["phoenix"].items()] + [""]
    if cfg.get("tracing"):
        lines += [f"Traces: each case is a trace labelled `ats.eval.run_id = {rep['run_id']}` in the trace viewer.", ""]
    if cfg.get("steps"):
        lines += ["## Configuration", "", "| Step | Model | Fingerprint |", "|---|---|---|"]
        lines += [f"| {k} | {v.get('model')} | {v.get('fingerprint')} |" for k, v in cfg["steps"].items()]
        lines.append("")
    if cfg.get("datasets"):
        lines += ["Dataset versions: " + ", ".join(f"{k} v{v}" for k, v in cfg["datasets"].items()), ""]
    if cfg.get("judges"):
        lines += ["## Judge self-checks (judge results are unverified)", ""]
        for j, s in cfg["judges"].items():
            prev = s.get("previous") or {}
            lines.append(f"- {j}: control accuracy {_fmt(s.get('control_accuracy'))}, repeat consistency "
                         f"{_fmt(s.get('repeat_consistency'))}, flip rate {_fmt(s.get('flip_rate'))}"
                         + (f"; warnings: {'; '.join(s['warnings'])}" if s.get("warnings") else "")
                         + (f" (previous check {prev.get('checked_on')}: accuracy {_fmt(prev.get('control_accuracy'))})"
                            if prev else ""))
        lines.append("")
    for name, r in rep["results"].items():
        lines += [f"## {name}: {r['status'].upper()}", "",
                  f"{r['cases_total']} cases, {r['cases_failed_to_run']} could not run, {r['duration_s']} s.", "",
                  "| Metric | Value | 95% interval | Target | Result |", "|---|---|---|---|---|"]
        for m in r["metrics"]:
            ci = f"{_fmt(m.get('ci_low'))}–{_fmt(m.get('ci_high'))}" if m.get("ci_low") is not None else ""
            tgt = f"{'≥' if m.get('direction') == 'min' else '≤'} {m['target']}" if m.get("target") is not None else ""
            res = "unverified" if m.get("unverified") else {True: "pass", False: "FAIL", None: ""}[m.get("passed")]
            lines.append(f"| {m['name']} | {_fmt(m['value'])} | {ci} | {tgt} | {res} |")
        comp = rep.get("comparison", {}).get(name)
        if comp is not None:
            lines.append("")
            if comp.get("baseline") is None:
                lines.append("No baseline yet: accept this run with `python -m evals baseline accept "
                             f"{rep['run_id']} {name}`.")
            else:
                if comp.get("note"):
                    lines.append(comp["note"])
                lines += ["", "| Metric | Baseline | Now | Change | |", "|---|---|---|---|---|"]
                for mname, c in comp["metrics"].items():
                    flag = "REGRESSION" + (" (within noise)" if c.get("within_noise") else "") if c["regression"] else ""
                    lines.append(f"| {mname} | {_fmt(c['baseline'])} | {_fmt(c['value'])} | {_fmt(c['change'])} | {flag} |")
        if r["failing"]:
            lines += ["", "Failing cases:", ""] + [f"- `{f['id']}`: {f['reason']}" for f in r["failing"][:50]]
            if len(r["failing"]) > 50:
                lines.append(f"- … and {len(r['failing']) - 50} more (see the JSON report)")
        if r["errors"]:
            lines += ["", "Could not run:", ""] + [f"- `{e['id']}`: {e['reason']}" for e in r["errors"][:20]]
        lines.append("")
    return "\n".join(lines)


def write(rep: dict, out_dir: Path | None = None) -> tuple[Path, Path]:
    out = out_dir or REPORTS
    out.mkdir(parents=True, exist_ok=True)
    jp, mp = out / f"{rep['run_id']}.json", out / f"{rep['run_id']}.md"
    jp.write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
    mp.write_text(to_markdown(rep), encoding="utf-8")
    return jp, mp


def read(run_id: str, out_dir: Path | None = None) -> dict:
    p = (out_dir or REPORTS) / f"{run_id}.json"
    if not p.is_file():
        raise FileNotFoundError(f"no report {p}")
    return json.loads(p.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- baselines (User Story 2)

def baseline_path(set_name: str, base_dir: Path | None = None) -> Path:
    return (base_dir or BASELINES) / f"{set_name}.json"


def load_baseline(set_name: str, base_dir: Path | None = None) -> dict | None:
    p = baseline_path(set_name, base_dir)
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None


def accept_baseline(rep: dict, set_names: list[str] | None = None, base_dir: Path | None = None) -> list[str]:
    names = set_names or list(rep["results"])
    out = base_dir or BASELINES
    out.mkdir(parents=True, exist_ok=True)
    for n in names:
        if n not in rep["results"]:
            raise KeyError(f"run {rep['run_id']} has no results for '{n}'")
        data = {"run_id": rep["run_id"], "accepted_on": date.today().isoformat(), "set": n,
                "config": rep.get("config", {}), "dataset_version": rep.get("config", {}).get("datasets", {}).get(n),
                "result": rep["results"][n]}
        baseline_path(n, out).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return names


def _per_case(result: dict, ids: set[str]) -> dict:
    """Recompute rate metrics over a subset of cases when the set stored per-case booleans."""
    per_case = result.get("extra", {}).get("per_case", {})
    out = {}
    for mname, by_case in per_case.items():
        vals = [v for cid, v in by_case.items() if cid in ids and v is not None]
        out[mname] = (sum(vals) / len(vals)) if vals else None
    return out


def compare(set_name: str, result: dict, dataset_version: int | None, base_dir: Path | None = None) -> dict:
    """Compare one set's result with its baseline (FR-028)."""
    base = load_baseline(set_name, base_dir)
    if base is None:
        return {"baseline": None}
    bres = base["result"]
    note = ""
    now_vals = {m["name"]: m for m in result["metrics"]}
    base_vals = {m["name"]: m for m in bres["metrics"]}
    version_changed = base.get("dataset_version") != dataset_version
    now_ids, base_ids = set(result.get("case_ids", [])), set(bres.get("case_ids", []))
    if version_changed or now_ids != base_ids:
        shared = now_ids & base_ids
        why = (f"Dataset version changed (baseline v{base.get('dataset_version')}, now v{dataset_version})"
               if version_changed else
               f"This run and the baseline covered different cases ({len(now_ids)} vs {len(base_ids)}, e.g. --sample)")
        note = f"{why}; compared on {len(shared)} cases present in both where per-case data allows."
        now_sub, base_sub = _per_case(result, shared), _per_case(bres, shared)
        for k, v in now_sub.items():
            if k in now_vals:
                now_vals[k] = {**now_vals[k], "value": v}
        for k, v in base_sub.items():
            if k in base_vals:
                base_vals[k] = {**base_vals[k], "value": v}
    out = {}
    for name, m in now_vals.items():
        b = base_vals.get(name)
        if not b or m.get("value") is None or b.get("value") is None:
            continue
        change = m["value"] - b["value"]
        direction, target = m.get("direction"), m.get("target")
        tol = m.get("tolerance") if m.get("tolerance") is not None else 0.05
        if direction == "max" and target == 0:
            regression = change > 0                      # zero-target measure: any increase
        elif direction == "max":
            regression = change > tol
        elif direction == "min":
            regression = -change > tol
        else:
            regression = False
        width = None
        if m.get("ci_low") is not None:
            width = m["ci_high"] - m["ci_low"]
        out[name] = {"baseline": b["value"], "value": m["value"], "change": round(change, 4),
                     "regression": bool(regression),
                     "within_noise": bool(regression and width is not None and abs(change) < width)}
    return {"baseline": base["run_id"], "accepted_on": base.get("accepted_on"), "note": note, "metrics": out,
            "baseline_steps": base.get("config", {}).get("steps", {})}


def any_regression(comparison: dict) -> bool:
    return any(c.get("metrics") and any(m["regression"] for m in c["metrics"].values())
               for c in comparison.values())


def now_utc() -> datetime:
    return datetime.now(timezone.utc)
