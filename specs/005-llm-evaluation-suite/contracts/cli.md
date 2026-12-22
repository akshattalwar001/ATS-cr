# Contract: `python -m evals` command line

All commands run from the repository root. Exit code 0 means success (and for `run`, every set passed),
1 means a set failed or regressed, 2 means a usage or data error (for example the real-data guard
refused a case), 3 means the run was stopped by the spend limit.

## `run`

```text
python -m evals run <set> [<set> ...] | all
    [--sample N]          # random sample of N cases per set (fixed seed, reported)
    [--repeats N]         # grader and llm_score repeats (default 5)
    [--allow-spend]       # continue when the estimate exceeds EVAL_SPEND_LIMIT_USD
    [--estimate-only]     # print the call and cost estimate, call no model
```

Behaviour:
1. Points `DATABASE_URL` and uploads at a temporary location before importing `app` (research R4).
2. Loads datasets and refuses any case failing the real-data guard (exit 2).
3. Prints the estimate; stops with exit 3 above the limit unless `--allow-spend`.
4. Reruns the self-check of any judge whose fingerprint changed.
5. Runs the sets, writes `evals/reports/<run_id>.json` and `.md`, prints a summary and the comparison
   with each set's baseline.

## `baseline`

```text
python -m evals baseline accept <run_id> [<set> ...]   # store the run's results as baseline(s)
python -m evals baseline show <set>
```

## `cases`

```text
python -m evals cases check [<set> ...]   # validate format and the real-data guard; no model calls
python -m evals cases dispute <set> <case_id> --reason "..." --by "NAME"   # exclude a case until fixed
python -m evals cases undispute <set> <case_id>
```

There is no label import or export in this version (human labelling is out of scope).

## `judges`

```text
python -m evals judges check [<judge> ...]   # run the self-check on control cases, store results
python -m evals judges status                 # fingerprint, control accuracy, repeat consistency, flip rate
```

## Environment

| Variable | Default | Purpose |
|---|---|---|
| `GROQ_API_KEY`, `ANTHROPIC_API_KEY` | (none) | Same keys the product uses; a set whose step has no key is reported `incomplete` |
| `EVAL_SPEND_LIMIT_USD` | `5` | Spend limit per run |
| `EVAL_CONCURRENCY` | `3` | Parallel AI calls |
| `EVAL_JUDGE_MODEL` | an Anthropic model | Model for all judges |
