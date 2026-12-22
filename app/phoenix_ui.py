"""Phoenix-specific views (specs/007): datasets, experiments, annotations.

The ONLY module that imports `phoenix.client`. Everything here is optional and Phoenix-only; the vendor-neutral tracing
layer is `app/tracing.py` (specs/006). Off unless ATS_PHOENIX_URL is set and the client library is installed. Every
public function catches everything: Phoenix being down never changes a result, a decision or an exit code.

What appears where in Phoenix:
- Datasets: one dataset per evaluation set and dataset version, "ats-eval-<set>-v<version>" (synthetic cases only).
- Experiments: one per bench run (named by run id), one row per case with result, reason, metrics and trace link.
- Annotations: "eval result" on each evaluation case's trace; "recruiter decision" on an application's trace when a
  recruiter confirms or overturns an automatic decision (no names, contacts or notes).
"""
from __future__ import annotations

import json
import logging
import os
import threading
from datetime import datetime, timezone

log = logging.getLogger("ats.phoenix_ui")
_S: dict = {"client": None, "override": None}
MAX_TEXT = 500


def _url() -> str:
    return os.getenv("ATS_PHOENIX_URL", "").strip().rstrip("/")


def set_client(client) -> None:
    """Tests: use a stub client (None restores normal behaviour)."""
    _S["override"] = client
    _S["client"] = None


def _client():
    if _S["override"] is not None:
        return _S["override"]
    if _S["client"] is None:
        from phoenix.client import Client
        key = os.getenv("PHOENIX_API_KEY") or None
        _S["client"] = Client(base_url=_url(), api_key=key) if key else Client(base_url=_url())
    return _S["client"]


def enabled() -> bool:
    if _S["override"] is not None:
        return True
    if not _url():
        return False
    try:
        import phoenix.client  # noqa: F401
        return True
    except Exception:
        return False


# ---------------------------------------------------------------- evaluation runs (US1, US2)

def _summary(inp) -> str:
    if not isinstance(inp, dict):
        return str(inp)[:MAX_TEXT]
    if inp.get("resume_file"):
        return f"document case: {inp['resume_file']}"
    for key in ("question", "resume_text", "role", "transcript"):
        if inp.get(key):
            v = inp[key]
            return (v if isinstance(v, str) else json.dumps(v, default=str))[:MAX_TEXT]
    return json.dumps(inp, default=str)[:MAX_TEXT]


def _dataset(client, set_name: str, version: int, cases) -> tuple[object, dict]:
    """Get or create the Phoenix dataset for one set version; returns (dataset, {case_id: example_id})."""
    name = f"ats-eval-{set_name}-v{version}"
    ds = None
    try:
        ds = client.datasets.get_dataset(dataset=name)
    except Exception:
        ds = None
    if ds is None:
        ds = client.datasets.create_dataset(
            name=name,
            inputs=[{"case_id": c.id, "summary": _summary(c.input)} for c in cases],
            outputs=[{"expected": c.expected_value} for c in cases],
            metadata=[{"case_id": c.id, "basis": c.basis[:MAX_TEXT]} for c in cases],
            dataset_description=f"ATS evaluation set '{set_name}', dataset version {version} (synthetic cases).")
    ids = {}
    examples = ds.get("examples") if isinstance(ds, dict) else getattr(ds, "examples", None)
    for ex in examples or []:
        meta = ex.get("metadata") if isinstance(ex, dict) else getattr(ex, "metadata", {})
        eid = ex.get("id") if isinstance(ex, dict) else getattr(ex, "id", None)
        if meta and meta.get("case_id") and eid:
            ids[meta["case_id"]] = eid
    return ds, ids


def _dataset_id(ds) -> str:
    return ds.get("id") if isinstance(ds, dict) else getattr(ds, "id", "")


def _iso(ts) -> datetime:
    return ts if isinstance(ts, datetime) else datetime.now(timezone.utc)


def record_run(rep: dict, planned, case_records: dict) -> dict:
    """Record a finished bench run in Phoenix. Returns {set: {"url": ...} | {"status": "..."}}; never raises."""
    if not enabled():
        return {"_": {"status": "not configured (set ATS_PHOENIX_URL)"}}
    out = {}
    try:
        client = _client()
    except Exception as e:
        return {"_": {"status": f"could not connect: {type(e).__name__}: {str(e)[:120]}"}}
    for name, _set_obj, evalset, cases in planned:
        try:
            out[name] = _record_set(client, rep, name, evalset, cases, case_records.get(name, {}))
        except Exception as e:
            out[name] = {"status": f"not updated: {type(e).__name__}: {str(e)[:160]}"}
    return out


def _record_set(client, rep, name, evalset, cases, records: dict) -> dict:
    ds, ids = _dataset(client, name, evalset.version, cases)
    result = rep["results"][name]
    exp = client.experiments.create(
        dataset_id=_dataset_id(ds), experiment_name=rep["run_id"],
        experiment_description=f"ATS bench run {rep['run_id']} ({result['status']})",
        experiment_metadata={"run_id": rep["run_id"], "status": result["status"],
                             "dataset_version": evalset.version,
                             "config": json.loads(json.dumps(rep.get("config", {}), default=str))})
    exp_id = exp.get("id") if isinstance(exp, dict) else getattr(exp, "id", "")
    per_case = result.get("extra", {}).get("per_case", {})
    annotations = []
    logged = 0
    for c in cases:
        r = records.get(c.id, {})
        if c.id not in ids:
            continue
        res = r.get("result", "passed")
        reason = r.get("reason", "")[:MAX_TEXT]
        run = client.experiments.log_run(
            experiment_id=exp_id, dataset_example_id=ids[c.id],
            output={"result": res, "reason": reason},
            start_time=_iso(r.get("start")), end_time=_iso(r.get("end")),
            trace_id=r.get("trace_id") or None,
            error=(reason or "could not run") if res == "could_not_run" else None)
        run_id = run.get("id") if isinstance(run, dict) else getattr(run, "id", "")
        client.experiments.log_evaluation(experiment_run_id=run_id, name="result", label=res,
                                          score=1.0 if res == "passed" else 0.0, explanation=reason or None)
        for metric, by_case in per_case.items():
            if c.id in by_case and by_case[c.id] is not None:
                client.experiments.log_evaluation(experiment_run_id=run_id, name=metric,
                                                  score=float(by_case[c.id]))
        if r.get("span_id"):
            annotations.append({"name": "eval result", "span_id": r["span_id"], "annotator_kind": "CODE",
                                "result": {"label": res, "score": 1.0 if res == "passed" else 0.0,
                                           "explanation": reason or None}})
            for metric, by_case in per_case.items():
                if c.id in by_case and by_case[c.id] is not None:
                    annotations.append({"name": metric, "span_id": r["span_id"], "annotator_kind": "CODE",
                                        "result": {"score": float(by_case[c.id])}})
        logged += 1
    if annotations:
        client.spans.log_span_annotations(span_annotations=annotations)
    url = ""
    try:
        url = client.experiments.get_experiment_url(dataset_id=_dataset_id(ds), experiment_id=exp_id)
    except Exception:
        pass
    return {"url": url, "dataset": f"ats-eval-{name}-v{evalset.version}", "runs": logged,
            "annotations": len(annotations)}


# ---------------------------------------------------------------- recruiter feedback (US5)

def decision_annotation(kind: str, label: str, new_status: str) -> dict:
    """The annotation body: labels and statuses only, never names, contacts or notes (FR-015)."""
    return {"annotation_name": "recruiter decision", "annotator_kind": "HUMAN", "label": label,
            "score": 1.0 if label == "confirmed" else 0.0,
            "metadata": {"kind": kind, "new_status": new_status}}


def annotate_decision(app, kind: str, label: str, new_status: str) -> None:
    """Post a recruiter confirm/overturn as a HUMAN annotation on the application's latest trace, in the background."""
    try:
        span_id = getattr(app, "trace_span_id", "") or ""
        if not span_id or not enabled():
            return
        body = decision_annotation(kind, label, new_status)

        def post():
            try:
                _client().spans.add_span_annotation(span_id=span_id, sync=True, **body)
            except Exception as e:
                log.warning("Phoenix annotation failed: %s", type(e).__name__)
        if _S["override"] is not None:
            post()      # tests: synchronous
        else:
            threading.Thread(target=post, daemon=True).start()
    except Exception:
        pass
