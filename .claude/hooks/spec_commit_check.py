"""Stop hook: when an OpenSpec change is archived but not committed, have Claude ask the user about committing it.

A change is finished when its folder is in openspec/changes/archive/. If that folder still has
uncommitted files, this hook blocks the stop once and tells Claude to:
  1. ask the user whether to commit it (never commit without a yes),
  2. on a yes, launch a subagent that stages only that change's files and commits them,
  3. then ask whether to push (never push without a yes).

Does nothing on ordinary turns, and never loops: when the stop was already continued by a hook
(`stop_hook_active`), it lets Claude stop. Never fails the turn: any error means "do nothing".

Re-ask guard: once a change has been raised, a marker in .git/spec-commit-handoff/ keeps it quiet
for REMIND_HOURS, so "not now" is respected. A committed change drops out on its own (clean folder)
and its marker is removed.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, timeout=20).stdout


ARCHIVE = "openspec/changes/archive"
REMIND_HOURS = 12


def _marker_dir(root: Path) -> Path | None:
    git_dir = _git(root, "rev-parse", "--git-dir").strip()
    if not git_dir:
        return None
    d = Path(git_dir) if Path(git_dir).is_absolute() else root / git_dir
    return d / "spec-commit-handoff"


def _marker(mdir: Path, folder: str) -> Path:
    return mdir / folder.replace("/", "__")


def pending_changes(root: Path) -> list[str]:
    base = root / ARCHIVE
    if not base.is_dir():
        return []
    folders = [f"{ARCHIVE}/{d.name}" for d in sorted(base.iterdir()) if d.is_dir()]
    return [f for f in folders if _git(root, "status", "--porcelain", "--", f).strip()]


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
    changes = pending_changes(root)
    mdir = _marker_dir(root)
    if mdir is not None:
        if mdir.is_dir():  # drop markers of changes that are committed now
            for m in mdir.iterdir():
                if m.name not in {_marker(mdir, f).name for f in changes}:
                    m.unlink(missing_ok=True)
        fresh = time.time() - REMIND_HOURS * 3600
        changes = [f for f in changes
                   if not (_marker(mdir, f).exists() and _marker(mdir, f).stat().st_mtime > fresh)]
    if not changes:
        return 0
    if mdir is not None:
        mdir.mkdir(parents=True, exist_ok=True)
        for f in changes:
            _marker(mdir, f).write_text(time.strftime("%Y-%m-%dT%H:%M:%S"), encoding="utf-8")
    names = ", ".join(changes)
    reason = (
        f"OpenSpec change archived but not committed: {names}. Before stopping:\n"
        "1. Ask the user whether to commit it (one question, Commit / Not now), unless you already "
        "asked this turn. The GitHub repo is public: if the change describes a security problem that "
        "is not fixed yet, say so in the question and recommend Not now. Do NOT commit without a yes.\n"
        "2. On a yes, launch ONE general-purpose subagent (Agent tool) per change to commit it. Tell "
        "it to: read the change's proposal.md, design.md and tasks.md; run `git status --porcelain`; "
        "stage ONLY the archived change folder, the openspec/specs/ files it updated, and the files "
        "the change names or that this session changed for it (app code, templates, tests, CLAUDE.md, "
        ".env.example); leave unrelated or unknown files (e.g. .archify/, TODO.md, briefs/) unstaged; "
        "never stage docs/, .env, ats.db, uploads/, outbox/, .session_key or .graph_token_cache.json; "
        "write a commit message with a short imperative subject naming the change and a body of 2-5 "
        "lines on what changed; end it with the project's Co-Authored-By attribution line; run "
        "`git commit` (no --no-verify, no amend); NEVER push; report the commit hash, subject and the "
        "files left unstaged.\n"
        "3. Check the subagent's result with `git log -1 --stat`, tell the user what was committed, and "
        "ask whether to push. Push only after the user says yes."
    )
    print(json.dumps({"decision": "block", "reason": reason}))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
