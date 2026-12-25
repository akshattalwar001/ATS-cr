"""The Claude Code setup in .claude/: the failing-test Stop hook and the evaluator's guard."""
import importlib.util
import io
import json
import subprocess
from pathlib import Path

import pytest

CLAUDE = Path(__file__).resolve().parents[1] / ".claude"


def _load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gate = _load(CLAUDE / "hooks" / "test_gate.py")
guard = _load(CLAUDE / "evaluator" / "guard.py")


@pytest.fixture
def repo(tmp_path):
    def git(*args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=tmp_path, check=True,
                       capture_output=True)
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "a.py").write_text("x = 1\n")
    (tmp_path / "README.md").write_text("hi\n")
    git("init")
    git("add", ".")
    git("commit", "-m", "first")
    return tmp_path


class Runner:
    def __init__(self, *results):
        self.results, self.calls = list(results), 0

    def __call__(self, root):
        self.calls += 1
        return self.results.pop(0)


BAD, GOOD = (False, "FAILED tests/test_x.py::test_y"), (True, "1 passed")


def test_nothing_runs_when_only_other_files_changed(repo):
    (repo / "README.md").write_text("changed\n")
    run = Runner()
    assert gate.check(repo, {}, run) is None and run.calls == 0


def test_failing_tests_block_and_a_fix_lets_claude_finish(repo):
    (repo / "app" / "a.py").write_text("x = 2\n")
    run = Runner(BAD, GOOD)
    answer = gate.check(repo, {"session_id": "s"}, run)
    assert answer["decision"] == "block" and "test_y" in answer["reason"]
    (repo / "app" / "a.py").write_text("x = 3\n")
    assert gate.check(repo, {"session_id": "s", "stop_hook_active": True}, run) is None
    assert gate.check(repo, {"session_id": "s"}, run) is None and run.calls == 2   # a passing version is not re-run


def test_new_files_count_and_a_commit_does_not_hide_a_change(repo):
    (repo / "app" / "new.py").write_text("y = 1\n")
    assert gate.check(repo, {}, Runner(GOOD)) is None
    (repo / "app" / "new.py").write_text("y = broken\n")
    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-m", "sneaky"], cwd=repo,
                   check=True, capture_output=True)
    assert gate.check(repo, {}, Runner(BAD))["decision"] == "block"


def test_stopping_again_without_a_change_warns_instead_of_looping(repo):
    (repo / "app" / "a.py").write_text("x = 2\n")
    run = Runner(BAD)
    gate.check(repo, {"session_id": "s"}, run)
    answer = gate.check(repo, {"session_id": "s", "stop_hook_active": True}, run)
    assert "decision" not in answer and "still failing" in answer["systemMessage"] and run.calls == 1


def test_blocks_are_capped(repo):
    run = Runner(*[BAD] * (gate.MAX_BLOCKS + 1))
    answers = []
    for i in range(gate.MAX_BLOCKS + 1):
        (repo / "app" / "a.py").write_text(f"x = {i + 10}\n")
        answers.append(gate.check(repo, {"session_id": "s", "stop_hook_active": i > 0}, run))
    assert [a.get("decision") for a in answers] == ["block"] * gate.MAX_BLOCKS + [None]
    assert "still fail" in answers[-1]["systemMessage"]


def test_both_stop_hooks_are_configured_with_enough_time():
    stop = json.loads((CLAUDE / "settings.json").read_text(encoding="utf-8"))["hooks"]["Stop"]
    hooks = {h["command"].split("/")[-1].strip('"'): h for group in stop for h in group["hooks"]}
    assert "spec_commit_check.py" in hooks and hooks["test_gate.py"]["timeout"] > gate.TIME_LIMIT


@pytest.mark.parametrize("command", [
    "python .claude/evaluator/sandbox.py start",
    'python .claude/evaluator/sandbox.py http POST /jobs/1/apply --form "name=A; B" --upload "resume=cv.txt=a\\nb"',
    'python .claude/evaluator/sandbox.py sql "SELECT count(*) FROM jobs WHERE id > 1"',
    "git diff HEAD~1 -- app/scoring.py",
])
def test_evaluator_may_test_and_look(command):
    assert guard.bash_problem(command) is None


@pytest.mark.parametrize("command", [
    "echo x > app/main.py", "sed -i s/a/b/ app/main.py", "python -c 'print(1)'", "python seed.py", "rm -rf app",
    "python .claude/evaluator/sandbox.py start; rm -rf app", "python .claude/evaluator/sandbox.py start && git push",
    "python .claude/evaluator/sandbox.py sql \"$(cat .env)\"", "python .claude/evaluator/sandbox.py test > app/x.py",
    "python .claude/evaluator/sandbox.py start\nrm -rf app", "git commit -am x", "git diff --output=app/x.py",
    "git diff --no-index /dev/null .env", "git -c core.pager=x log", "cat .env", "",
])
def test_evaluator_may_not_change_or_leak(command):
    assert guard.bash_problem(command)


@pytest.mark.parametrize("tool, code", [("SubagentHandback", 0), ("Write", 2), ("Edit", 2), ("SendMessage", 2)])
def test_evaluator_may_hand_back_its_report_and_nothing_else_new(tool, code, monkeypatch):
    monkeypatch.setattr(guard.sys, "stdin", io.StringIO(json.dumps({"tool_name": tool, "tool_input": {}})))
    assert guard.main() == code


def test_evaluator_reads_only_inside_the_project_and_no_private_files():
    ok = [{"file_path": "app/main.py"}, {"file_path": ".env.example"}, {"pattern": "app/**/*.py"},
          {"pattern": r"\.env|/etc", "path": "app", "output_mode": "content"}]
    bad = [{"file_path": ".env"}, {"file_path": "ats.db"}, {"file_path": "uploads/cv.pdf"}, {"file_path": "../x"},
           {"file_path": str(Path.home() / ".claude" / "history.jsonl")}, {"pattern": "uploads/*"},
           {"pattern": "x", "glob": ".env", "output_mode": "content"}, {"pattern": "../*"}, {"file_path": ".git/config"}]
    assert [guard.file_problem(g) for g in ok] == [None] * len(ok)
    assert all(guard.file_problem(g) for g in bad)
