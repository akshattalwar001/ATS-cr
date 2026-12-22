"""Command line for the evaluation bench (contracts/cli.md).

    python -m evals run <set> [<set> ...] | all  [--sample N] [--repeats N] [--allow-spend] [--estimate-only]
    python -m evals baseline accept <run_id> [<set> ...] | show <set>
    python -m evals cases check [<set> ...] | dispute <set> <case_id> --reason R --by NAME | undispute <set> <case_id>
    python -m evals judges check [<judge> ...] | status

Exit codes: 0 success, 1 a set failed or regressed, 2 usage or data error, 3 stopped by the spend limit.
"""
from __future__ import annotations

import argparse
import os
import sys

from . import datasets as ds

EXIT_OK, EXIT_FAIL, EXIT_DATA, EXIT_SPEND = 0, 1, 2, 3
JUDGE_NAMES = ("question_on_posting", "report_support", "review_support")


def _sets(names: list[str]) -> list[str]:
    if names == ["all"]:
        return list(ds.SET_NAMES)
    for n in names:
        if n not in ds.SET_NAMES:
            raise ds.DatasetError(f"unknown evaluation set '{n}'; expected one of {', '.join(ds.SET_NAMES)} or all")
    return names


def cmd_run(a) -> int:
    names = _sets(a.sets)          # validate before touching the environment
    from . import isolation
    isolation.isolate()            # before anything imports app (research R4)
    from . import judges, report, runner

    opts = runner.Opts(sample=a.sample, repeats=a.repeats, allow_spend=a.allow_spend,
                       estimate_only=a.estimate_only, with_llm_score=a.with_llm_score)
    try:
        planned, calls = runner.plan(names, opts)
    except ds.DatasetError as e:
        print(f"Data error: {e}", file=sys.stderr)
        return EXIT_DATA
    used_judges = sorted({j for _, s, _, _ in planned for j in getattr(s, "judges", [])})
    stale = [j for j in used_judges if judges.is_stale(j)] if not a.estimate_only else []
    missing_controls = []
    for j in stale:
        try:
            calls["judge"] = calls.get("judge", 0) + 2 * len(judges.load_controls(j))
        except (FileNotFoundError, ValueError) as e:
            missing_controls.append(j)
            print(f"Warning: judge '{j}' has no usable control cases ({e}); its self-check is skipped.", file=sys.stderr)
    cost = runner.estimate_cost(calls)
    total_calls = sum(calls.values())
    print(f"Estimate: {total_calls} AI calls ({', '.join(f'{k} {v}' for k, v in sorted(calls.items()))}), "
          f"about ${cost:.2f}.")
    if a.estimate_only:
        return EXIT_OK
    if cost > runner.spend_limit() and not a.allow_spend:
        print(f"Stopped: estimate above EVAL_SPEND_LIMIT_USD (${runner.spend_limit():.2f}). "
              "Use --sample or --allow-spend.", file=sys.stderr)
        return EXIT_SPEND

    isolation.init_db()
    from app import phoenix_ui, tracing
    os.environ.setdefault("ATS_TRACING_SERVICE", "ats-evals")   # own Phoenix project (specs/007)
    tracing_on = tracing.setup()   # specs/006: traces only when ATS_TRACING_ENDPOINT is set
    judge_info = {}
    for j in used_judges:
        if j in missing_controls:
            judge_info[j] = {"warnings": ["no control cases: self-check skipped (judge results stay unverified)"]}
            continue
        if j in stale:
            if not judges.available():
                judge_info[j] = {"warnings": ["no ANTHROPIC_API_KEY: judge not run"]}
                continue
            print(f"Judge '{j}' changed or never checked: running its self-check.")
            judges.save_self_check(judges.self_check(j))
        judge_info[j] = judges.stored_self_check(j) or {}

    run_id = report.new_run_id(names)
    started = report.now_utc()
    results, ctx = runner.execute(planned, opts, run_id=run_id)
    finished = report.now_utc()
    tracing.flush()

    steps = {}
    for _, s, _, _ in planned:
        steps.update(s.fingerprints() if hasattr(s, "fingerprints") else {})
    config = {"steps": steps, "judges": judge_info,
              "datasets": {name: ev.version for name, _, ev, _ in planned},
              "sample": a.sample, "repeats": a.repeats, "tracing": tracing_on}
    rep = report.build(run_id, started, finished, results, config,
                       {"estimated": total_calls, "made": ctx.calls_made, "failed": ctx.calls_failed,
                        "cost_usd_estimate": cost})
    rep["comparison"] = {n: report.compare(n, rep["results"][n], config["datasets"][n]) for n in rep["results"]}
    rep["phoenix"] = phoenix_ui.record_run(rep, planned, ctx.case_records)   # specs/007; never raises
    jp, mp = report.write(rep)

    print(f"\nRun {run_id}")
    for r in results:
        print(f"  {r.name}: {r.status} ({r.cases_total} cases, {r.cases_failed_to_run} could not run, {r.duration_s} s)")
    regressed = report.any_regression(rep["comparison"])
    if regressed:
        print("  Regression against baseline: see the report.")
    print(f"Report: {mp}")
    if tracing_on:
        print(f"Traces: filter ats.eval.run_id = {run_id} in the trace viewer")
    for n, ph in rep["phoenix"].items():
        print(f"Phoenix {n}: {ph.get('url') or ph.get('status')}")
    failed = any(r.status != "passed" for r in results)
    return EXIT_FAIL if failed or regressed else EXIT_OK


def cmd_baseline(a) -> int:
    from . import report
    if a.action == "accept":
        try:
            rep = report.read(a.run_id)
            names = report.accept_baseline(rep, a.sets or None)
        except (FileNotFoundError, KeyError) as e:
            print(str(e), file=sys.stderr)
            return EXIT_DATA
        print(f"Baseline set from {a.run_id} for: {', '.join(names)}")
        return EXIT_OK
    base = report.load_baseline(a.set)
    if base is None:
        print(f"No baseline for {a.set}.")
        return EXIT_OK
    print(f"{a.set}: run {base['run_id']} accepted {base['accepted_on']}, dataset v{base.get('dataset_version')}")
    for m in base["result"]["metrics"]:
        print(f"  {m['name']}: {m['value']}" + (" (unverified)" if m.get("unverified") else ""))
    return EXIT_OK


def cmd_cases(a) -> int:
    try:
        if a.action == "check":
            for n in _sets(a.sets or ["all"]):
                try:
                    s = ds.load(n)
                except ds.DatasetError as e:
                    if "missing meta.json" in str(e):
                        print(f"  {n}: no dataset yet")
                        continue
                    raise
                print(f"  {n}: v{s.version}, {len(s.active)} active cases, {len(s.disputed)} disputed")
        elif a.action == "dispute":
            v = ds.dispute(a.set, a.case_id, a.reason, a.by)
            print(f"{a.set}/{a.case_id} disputed; dataset now v{v}")
        else:
            v = ds.undispute(a.set, a.case_id)
            print(f"{a.set}/{a.case_id} restored; dataset now v{v}")
    except ds.DatasetError as e:
        print(f"Data error: {e}", file=sys.stderr)
        return EXIT_DATA
    return EXIT_OK


def cmd_judges(a) -> int:
    from . import judges
    names = a.judges or list(JUDGE_NAMES)
    if a.action == "status":
        for j in names:
            s = judges.stored_self_check(j)
            if not s:
                print(f"  {j}: never checked")
                continue
            print(f"  {j}: {'STALE' if judges.is_stale(j) else 'current'} (checked {s['checked_on']}, model {s['model']}); "
                  f"control accuracy {s['control_accuracy']}, repeat consistency {s['repeat_consistency']}, "
                  f"flip rate {s['flip_rate']}" + (f"; warnings: {'; '.join(s['warnings'])}" if s["warnings"] else ""))
            if s.get("previous"):
                p = s["previous"]
                print(f"      previous check {p.get('checked_on')}: control accuracy {p.get('control_accuracy')}, "
                      f"flip rate {p.get('flip_rate')}")
        return EXIT_OK
    if not judges.available():
        print("ANTHROPIC_API_KEY is not set: judges cannot run.", file=sys.stderr)
        return EXIT_DATA
    for j in names:
        try:
            r = judges.self_check(j)
        except (FileNotFoundError, ValueError) as e:
            print(f"  {j}: skipped ({e})")
            continue
        judges.save_self_check(r)
        print(f"  {j}: control accuracy {r['control_accuracy']}, repeat consistency {r['repeat_consistency']}, "
              f"flip rate {r['flip_rate']}" + (f"; warnings: {'; '.join(r['warnings'])}" if r["warnings"] else ""))
    return EXIT_OK


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m evals", description="ATS evaluation bench (spec 005)")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="run evaluation sets against the real models")
    r.add_argument("sets", nargs="+")
    r.add_argument("--sample", type=int)
    r.add_argument("--repeats", type=int, default=5)
    r.add_argument("--allow-spend", action="store_true")
    r.add_argument("--estimate-only", action="store_true")
    r.add_argument("--with-llm-score", action="store_true", help="fairness: also compare second-opinion scores")
    r.set_defaults(func=cmd_run)

    b = sub.add_parser("baseline", help="accept or show baselines")
    bs = b.add_subparsers(dest="action", required=True)
    ba = bs.add_parser("accept")
    ba.add_argument("run_id")
    ba.add_argument("sets", nargs="*")
    bsh = bs.add_parser("show")
    bsh.add_argument("set")
    b.set_defaults(func=cmd_baseline)

    c = sub.add_parser("cases", help="validate datasets and manage disputed cases")
    cs = c.add_subparsers(dest="action", required=True)
    cc = cs.add_parser("check")
    cc.add_argument("sets", nargs="*")
    cd = cs.add_parser("dispute")
    cd.add_argument("set")
    cd.add_argument("case_id")
    cd.add_argument("--reason", required=True)
    cd.add_argument("--by", required=True)
    cu = cs.add_parser("undispute")
    cu.add_argument("set")
    cu.add_argument("case_id")
    c.set_defaults(func=cmd_cases)

    j = sub.add_parser("judges", help="judge self-check on control cases")
    js = j.add_subparsers(dest="action", required=True)
    jc = js.add_parser("check")
    jc.add_argument("judges", nargs="*")
    jst = js.add_parser("status")
    jst.add_argument("judges", nargs="*")
    j.set_defaults(func=cmd_judges)
    return p


def main(argv: list[str] | None = None) -> int:
    a = parser().parse_args(argv)
    try:
        return a.func(a)
    except ds.DatasetError as e:
        print(f"Data error: {e}", file=sys.stderr)
        return EXIT_DATA


if __name__ == "__main__":
    sys.exit(main())
