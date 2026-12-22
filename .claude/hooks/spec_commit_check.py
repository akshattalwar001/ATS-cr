"""Stop hook: when a spec cycle has finished but is not committed, have Claude commit it through a subagent.

A spec cycle is finished when specs/<NNN-name>/spec.md says `**Status**: Implemented`. If that spec
folder still has uncommitted changes, this hook blocks the stop and tells Claude to:
  1. launch a subagent that stages only that feature's files and commits them with a written message,
  2. then ask the user whether to push (never push without a yes).

Does nothing on ordinary turns, and never loops: when the stop was already continued by a hook
(`stop_hook_active`), it lets Claude stop. Never fails the turn: any error means "do nothing".

Re-fire guard: once a spec is handed off, a marker in .git/spec-commit-handoff/ suppresses it for
HANDOFF_MINUTES, so a stop while the commit subagent is still running does not start a second one.
A committed spec drops out on its own (clean folder) and its marker is removed; an expired marker
means the commit never landed, so the hook asks again.
"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, timeout=20).stdout


HANDOFF_MINUTES = 15


def _marker_dir(root: Path) -> Path | None:
    git_dir = _git(root, "rev-parse", "--git-dir").strip()
    if not git_dir:
        return None
    d = Path(git_dir) if Path(git_dir).is_absolute() else root / git_dir
    return d / "spec-commit-handoff"


def _marker(mdir: Path, folder: str) -> Path:
    return mdir / folder.replace("/", "__")


def pending_specs(root: Path) -> list[str]:
    out = []
    for spec in sorted((root / "specs").glob("*/spec.md")):
        try:
            text = spec.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if not re.search(r"^\*\*Status\*\*:\s*Implemented\b", text, re.M):
            continue
        folder = spec.parent.relative_to(root).as_posix()
        if _git(root, "status", "--porcelain", "--", folder).strip():
            out.append(folder)
    return out


def main() -> int:
    try:
        data = json.load(sys.stdin)
    except Exception:
        data = {}
    if data.get("stop_hook_active"):
        return 0
    top = ""
    # The hook's cwd may come in a form this Python can't open (e.g. /c/Users/... from Git Bash);
    # this file's own project (.claude/hooks/ -> project root) is the reliable fallback.
    for cand in (data.get("cwd"), os.environ.get("CLAUDE_PROJECT_DIR"), Path(__file__).resolve().parents[2]):
        if cand and Path(cand).is_dir():
            top = _git(Path(cand), "rev-parse", "--show-toplevel").strip()
            if top:
                break
    if not top:
        return 0
    root = Path(top)
    specs = pending_specs(root)
    mdir = _marker_dir(root)
    if mdir is not None:
        if mdir.is_dir():  # drop markers of specs that are committed now
            for m in mdir.iterdir():
                if m.name not in {_marker(mdir, f).name for f in specs}:
                    m.unlink(missing_ok=True)
        fresh = time.time() - HANDOFF_MINUTES * 60
        specs = [f for f in specs if not (_marker(mdir, f).exists() and _marker(mdir, f).stat().st_mtime > fresh)]
    if not specs:
        return 0
    if mdir is not None:
        mdir.mkdir(parents=True, exist_ok=True)
        for f in specs:
            _marker(mdir, f).write_text(time.strftime("%Y-%m-%dT%H:%M:%S"), encoding="utf-8")
    names = ", ".join(specs)
    reason = (
        f"Spec cycle finished but not committed: {names}. Before stopping:\n"
        "1. Launch ONE general-purpose subagent (Agent tool) per spec folder to commit it. Tell it to: "
        "read the folder's spec.md, plan.md and tasks.md; run `git status --porcelain`; stage ONLY the "
        "spec folder and the files the spec, plan or tasks name, or that this session changed for "
        "the feature (app code, templates, tests, CLAUDE.md, .env.example); leave unrelated or "
        "unknown untracked files (e.g. .archify/) unstaged; never stage .env, ats.db, uploads/, "
        "outbox/ or .graph_token_cache.json; write a commit message with a short imperative subject "
        "naming the feature and spec number and a body of 2-5 lines on what changed; end it with the "
        "project's Co-Authored-By attribution line; run `git commit` (no --no-verify, no amend); "
        "NEVER push; report the commit hash, subject and the files left unstaged.\n"
        "2. Check the subagent's result with `git log -1 --stat`.\n"
        "3. Tell the user what was committed and ask whether to push to the remote (one question, "
        "Push / Not now buttons). Push only after the user says yes."
    )
    print(json.dumps({"decision": "block", "reason": reason}))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
