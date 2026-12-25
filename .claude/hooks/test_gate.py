"""Stop hook: Claude cannot finish while the tests fail, if app code or tests changed.

What counts as changed: the content of the files in WATCHED, compared with the last version whose tests passed.
Committing changes nothing here, so a commit cannot be used to slip past the check. With no result on record yet,
the check runs only when git shows changes in those files.

No endless loops:
  * a version that passed is never tested again; a version that failed is not re-tested until a file changes;
  * a failing version blocks once. If Claude stops again without changing anything (for example to ask the user a
    question), it may stop, and the user sees a warning;
  * at most MAX_BLOCKS blocks in a row, then Claude may stop with the same warning.

By hand: `python .claude/hooks/test_gate.py --run` runs the tests now and records the result (use it after a
one-off failure). Tests run as GROUPS processes at once, split by file; one process takes over 3 minutes.
State is in .git/test-gate/, so it is never committed.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

WATCHED = ("app", "tests", "evals", "tools", "seed.py", "create_recruiter.py", "requirements.txt", "pytest.ini",
           ".env.example", "design-system")
GROUPS = 6
MAX_BLOCKS = 3
TIME_LIMIT = 480        # seconds; keep below this hook's timeout in .claude/settings.json


def _git(root: Path, *args: str) -> str:
    r = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8", timeout=60)
    if r.returncode:
        raise RuntimeError(f"git {args[0]} failed: {r.stderr.strip()[:200]}")
    return r.stdout


def fingerprint(root: Path, watched=WATCHED) -> str:
    """One hash over the watched files' names and contents (ignored files left out)."""
    names = _git(root, "ls-files", "-z", "-co", "--exclude-standard", "--", *watched).split("\0")
    h = hashlib.sha256()
    for name in sorted({n for n in names if n}):
        try:
            data = (root / name).read_bytes()
        except OSError:
            continue                                     # deleted but not yet staged
        h.update(name.encode() + b"\0" + hashlib.sha256(data).digest())
    return h.hexdigest()


def _state_file(root: Path) -> Path:
    return (root / _git(root, "rev-parse", "--git-dir").strip()).resolve() / "test-gate" / "state.json"


def load(root: Path) -> dict:
    try:
        return json.loads(_state_file(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save(root: Path, state: dict) -> None:
    f = _state_file(root)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(state), encoding="utf-8")


def _python(root: Path) -> str:
    for p in (root / ".venv/Scripts/python.exe", root / ".venv/bin/python"):
        if p.is_file():
            return str(p)
    return sys.executable


def split(root: Path) -> list[list[str]]:
    """Test files in GROUPS lists of about equal size. File size stands in for running time."""
    groups = [[0, []] for _ in range(GROUPS)]
    for f in sorted((root / "tests").rglob("test_*.py"), key=lambda p: (-p.stat().st_size, p.name)):
        g = min(groups, key=lambda g: g[0])
        g[0] += f.stat().st_size
        g[1].append(f.relative_to(root).as_posix())
    return [g[1] for g in groups if g[1]]


def run_tests(root: Path) -> tuple[bool, str]:
    """(passed, short report)."""
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    procs, start = [], time.time()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        for i, files in enumerate(split(root)):
            out = open(Path(tmp) / f"{i}.txt", "w+", encoding="utf-8", errors="replace")
            procs.append((subprocess.Popen(
                [_python(root), "-m", "pytest", "-q", "--tb=line", "-p", "no:cacheprovider", *files],
                cwd=root, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT), out))
        ok, passed, lines = True, 0, []
        for proc, out in procs:
            try:
                code = proc.wait(timeout=max(1, TIME_LIMIT - (time.time() - start)))
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                code = None
            out.seek(0)
            text = out.read()
            out.close()
            m = re.search(r"(\d+) passed", text)
            passed += int(m[1]) if m else 0
            if code == 0:
                continue
            ok = False
            found = [s.strip()[:300] for s in text.splitlines() if s.startswith(("FAILED", "ERROR"))]
            if code is None:
                found.append(f"Not finished after {TIME_LIMIT} seconds.")
            lines += found or [f"pytest stopped with exit code {code}: "
                               + " | ".join(text.strip().splitlines()[-3:])[:500]]
    if not procs:
        return False, "No test files found in tests/."
    more = [f"... and {len(lines) - 20} more"] if len(lines) > 20 else []
    return ok, "\n".join([f"{passed} passed in {time.time() - start:.0f}s", *lines[:20], *more])


def check(root: Path, data: dict, run=run_tests) -> dict | None:
    """The hook's answer: None lets Claude stop."""
    state, now = load(root), fingerprint(root)
    if state.get("passed") == now:
        return None
    if not state and not _git(root, "status", "--porcelain", "--", *WATCHED).strip():
        return None                                      # nothing changed and never run here
    if state.get("failed") == now:
        return {"systemMessage": "Tests are still failing and nothing has changed since the last check:\n"
                                 + state.get("report", "")}
    session = data.get("session_id", "")
    blocks = state.get("blocks", 0) if data.get("stop_hook_active") and state.get("session") == session else 0
    ok, report = run(root)
    if ok:
        save(root, {"passed": now})
        return None
    save(root, {**({"passed": state["passed"]} if "passed" in state else {}), "failed": now, "report": report,
                "blocks": blocks + 1, "session": session})
    if blocks >= MAX_BLOCKS:
        return {"systemMessage": f"Tests still fail after {MAX_BLOCKS} attempts to fix them:\n{report}"}
    return {"decision": "block", "reason": (
        f"App code or tests changed and the tests fail (block {blocks + 1} of {MAX_BLOCKS}):\n{report}\n"
        "Fix the cause, then finish. Never weaken, skip or delete a test to get past this. If a test is wrong because "
        "the behaviour was changed on purpose, or you need a decision, ask the user. If the failure was a one-off, run "
        "`python .claude/hooks/test_gate.py --run`.")}


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    if "--run" in sys.argv:
        now = fingerprint(root)
        ok, report = run_tests(root)
        save(root, {"passed": now} if ok else {**load(root), "failed": now, "report": report})
        print(report)
        return 0 if ok else 1
    try:
        data = json.load(sys.stdin)
    except ValueError:
        data = {}
    try:
        answer = check(root, data)
    except Exception as e:                               # say so: a silent pass would look like passing tests
        answer = {"systemMessage": f"The test check could not run, so the tests were NOT checked: {e}"}
    if answer:
        print(json.dumps(answer))
    return 0


if __name__ == "__main__":
    sys.exit(main())
