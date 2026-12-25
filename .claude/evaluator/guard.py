"""PreToolUse hook for the evaluator subagent: it may look and test, never change the project.

Bash: only the sandbox tool and read-only git, one plain command at a time. Read, Grep, Glob: only inside the
project, and never the files that hold secrets or candidate data. Anything unexpected is refused.
"""
import json
import re
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SANDBOX = ".claude/evaluator/sandbox.py"
GIT = {"diff", "log", "show", "status"}
PRIVATE = re.compile(r"(^|/)(\.env(?!\.example)[^/]*|[^/]*\.db[^/]*|uploads|outbox|proctoring|\.session_key|"
                     r"\.graph_token_cache\.json|\.git)(/|$)", re.I)


def bash_problem(command: str) -> str | None:
    if "\n" in command or "`" in command or "$" in command:
        return "One plain command only: no variables, substitutions or line breaks."
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    words = list(lexer)
    if any(w and set(w) <= set("();<>|&") for w in words):
        return "One plain command only: no pipes, redirects or chaining."
    if len(words) > 2 and words[0] in ("python", "python3") and words[1] == SANDBOX:
        return None
    if len(words) > 1 and words[0] == "git" and words[1] in GIT:
        if any(w.startswith(("--output", "--ext-diff", "--no-index")) for w in words) or PRIVATE.search(command):
            return "That git option or file is not allowed here."
        return None
    return f"Allowed commands: python {SANDBOX} <start|test|login|http|sql|stop>, and git diff, log, show or status."


def file_problem(given: dict) -> str | None:
    for key in ("file_path", "path"):
        if given.get(key):
            p = (ROOT / given[key]).resolve()
            if p != ROOT and ROOT not in p.parents:
                return "Only files inside the project may be read."
            if PRIVATE.search(p.relative_to(ROOT).as_posix()):
                return "That file holds secrets or candidate data."
    for key in ("pattern", "glob"):
        text = str(given.get(key) or "").replace("\\", "/")
        if key == "pattern" and "output_mode" in given:
            continue                                     # Grep's pattern is a regex, not a path
        if ".." in text or re.match(r"/|[A-Za-z]:", text) or PRIVATE.search(text):
            return "That pattern reaches outside the project or into private files."
    return None


def main() -> int:
    data = json.load(sys.stdin)
    tool, given = data["tool_name"], data["tool_input"]
    if tool == "Bash":
        problem = bash_problem(given["command"])
    elif tool in ("Read", "Grep", "Glob"):
        if tool == "Grep":
            given.setdefault("output_mode", "")
        problem = file_problem(given)
    elif tool == "SubagentHandback":                     # only returns the report to the caller
        problem = None
    else:
        problem = f"The evaluator may not use {tool}."
    if problem:
        print(problem, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"Refused: the evaluator's guard could not check this call ({type(e).__name__}).", file=sys.stderr)
        sys.exit(2)
