# Processing time before and after (SC-006)

Measured 2026-12-23 on the developer laptop (Windows, SQLite, OneDrive folder), seeding the demo data
(3 jobs, 49 applications, every application processed) with no AI keys, so every AI step is skipped in both
versions. "Old" is the last commit before this feature (sequential `pipeline._process`); "new" is the
checkpointed LangGraph graph with synchronous checkpoint writes.

| Run | Old (s) | New (s) |
|---|---|---|
| 1 | 68.25 (cold start) | 31.20 |
| 2 | 39.58 | 31.58 |
| 3 | 38.78 | 36.53 |
| **Median** | **39.58** | **31.58** |

Result: the new graph is within the 20% limit (no slower; the difference is within the run-to-run noise of
this machine). Times include writing the resume files and seeding, not only processing.
