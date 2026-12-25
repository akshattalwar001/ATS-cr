"""A throwaway copy of the app for the evaluator subagent (.claude/agents/evaluator.md).

    python .claude/evaluator/sandbox.py start [--data demo|copy]
    python .claude/evaluator/sandbox.py test [tests/test_x.py ...] [-k EXPR]
    python .claude/evaluator/sandbox.py login
    python .claude/evaluator/sandbox.py http GET /recruiter [--find TEXT ...]
    python .claude/evaluator/sandbox.py http POST /jobs/1/apply --form name=A --upload "resume=cv.txt=Line 1\\nLine 2"
    python .claude/evaluator/sandbox.py sql "SELECT status, count(*) FROM applications GROUP BY status"
    python .claude/evaluator/sandbox.py stop

`start` copies the project files git knows about (never .env, databases, uploads or outbox) to a temporary folder and
runs the app there on its own database. No keys are passed on, so nothing can reach Claude, the hiring mailbox or a
candidate, and AI steps take their "service is down" path.

  demo (default)  made-up candidates from seed.py
  copy            a copy of the real database. Personal data must not be printed, so `http` shows only the status and
                  whether each --find text is there, and `sql` hides every text value. Resume files are not copied.

`stop` deletes the copy and says whether any project file changed since `start`.
"""
import argparse
import json
import os
import re
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VENV = next((p for p in (ROOT / ".venv/Scripts/python.exe", ROOT / ".venv/bin/python") if p.is_file()), None)
sys.path.insert(0, str(ROOT / ".claude" / "hooks"))
sys.dont_write_bytecode = True
import test_gate  # noqa: E402

LOGIN = "evaluator@example.com"
SECRET_PREFIXES = ("ANTHROPIC", "GRAPH_", "ATS_", "GROQ", "TAVILY", "INVITE_", "INTAKE_", "PHOENIX", "ADMIN_", "EVAL_",
                   "OPENAI", "AZURE", "AWS_")
MAX_TEXT = 6000


def state_file() -> Path:
    return test_gate._state_file(ROOT).parent.parent / "evaluator" / "state.json"


def load() -> dict:
    try:
        return json.loads(state_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        sys.exit("No copy is running. Use: python .claude/evaluator/sandbox.py start")


def save(s: dict) -> None:
    state_file().parent.mkdir(parents=True, exist_ok=True)
    state_file().write_text(json.dumps(s), encoding="utf-8")


def clean_env(folder: Path) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(SECRET_PREFIXES)}
    env.update(DATABASE_URL=f"sqlite:///{(folder / 'sandbox.db').as_posix()}", UPLOAD_DIR=str(folder / "uploads"),
               OUTBOX_DIR=str(folder / "outbox"), SECRET_KEY=secrets.token_urlsafe(48), INVITE_SEND="0",
               PUBLIC_BASE_URL="", MODEL_SERVER_URL="http://127.0.0.1:9", ATS_RESUME_ON_STARTUP="0",
               ATS_MATCHING_ROLLOUT="0", ATS_FAIRNESS_RESCORE="0", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    return env


def copy_project(dest: Path) -> None:
    for name in test_gate._git(ROOT, "ls-files", "-z", "-co", "--exclude-standard").split("\0"):
        src = ROOT / name
        if name and src.is_file():
            (dest / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest / name)


def start(args) -> None:
    if state_file().exists():
        stop(None)
    folder = Path(tempfile.mkdtemp(prefix="ats-evaluator-"))
    code = folder / "code"
    copy_project(code)
    (folder / "uploads").mkdir()
    env = clean_env(folder)
    if args.data == "copy":
        real = ROOT / "ats.db"
        if not real.is_file():
            sys.exit("There is no ats.db to copy. Use --data demo.")
        src = sqlite3.connect(f"file:{real.as_posix()}?mode=ro", uri=True)
        dst = sqlite3.connect(folder / "sandbox.db")
        src.backup(dst)
        src.close(), dst.close()
    password = secrets.token_urlsafe(16)
    prep = ("import sys; from app.main import _ensure_schema, hash_pw; from app.db import Base, engine, SessionLocal; "
            "from app.models import Recruiter; Base.metadata.create_all(engine); _ensure_schema(); db = SessionLocal(); "
            "db.add(Recruiter(email=sys.argv[1], password_hash=hash_pw(sys.stdin.read()))); db.commit()")
    steps = [([sys.executable, "-c", prep, LOGIN], password)]
    if args.data == "demo":
        steps.append(([sys.executable, "seed.py"], ""))
    for cmd, given in steps:
        r = subprocess.run(cmd, cwd=code, env=env, input=given, capture_output=True, text=True, timeout=300)
        if r.returncode:
            sys.exit(f"Could not prepare the copy:\n{r.stderr[-1500:]}")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    log = open(folder / "app.log", "w", encoding="utf-8")
    flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port)], cwd=code, env=env,
                            stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, creationflags=flags,
                            start_new_session=os.name != "nt")
    save({"folder": str(folder), "pid": proc.pid, "port": port, "data": args.data, "password": password, "cookies": {},
          "before": test_gate.fingerprint(ROOT, (".",))})
    for _ in range(120):
        try:
            socket.create_connection(("127.0.0.1", port), 1).close()
            break
        except OSError:
            if proc.poll() is not None:
                sys.exit("The app did not start:\n" + (folder / "app.log").read_text(encoding="utf-8")[-1500:])
            time.sleep(0.5)
    else:
        sys.exit("The app did not answer within 60 seconds.")
    print(f"Running on 127.0.0.1:{port} with {args.data} data. Next: login")


def test(args) -> None:
    code = Path(load()["folder"]) / "code"
    env = clean_env(code.parent)
    if not args.paths and not args.k:
        os.environ.clear()
        os.environ.update(env)
        ok, report = test_gate.run_tests(code)
        print(report)
        sys.exit(0 if ok else 1)
    bad = [p for p in args.paths if not p.startswith("tests/")]
    if bad:
        sys.exit(f"Only paths under tests/: {bad}")
    cmd = [sys.executable, "-m", "pytest", "-q", "--tb=short", "-p", "no:cacheprovider", *args.paths]
    r = subprocess.run(cmd + (["-k", args.k] if args.k else []), cwd=code, env=env, capture_output=True, text=True,
                       encoding="utf-8", timeout=480)
    print(r.stdout[-MAX_TEXT:])
    sys.exit(r.returncode)


def request(s: dict, method: str, path: str, form=(), upload=()):
    import httpx
    if not path.startswith("/") or path.startswith("//"):
        sys.exit("Give a path on the copy, such as /recruiter")
    data: dict = {}
    for pair in form:
        k, _, v = pair.partition("=")
        data.setdefault(k, []).append(v)
    files = []
    for spec in upload:
        field, name, text = spec.split("=", 2)
        files.append((field, (name, text.replace("\\n", "\n").encode())))
    headers = {"Cookie": "; ".join(f"{k}={v}" for k, v in s["cookies"].items())} if s["cookies"] else {}
    r = httpx.request(method, f"http://127.0.0.1:{s['port']}{path}", headers=headers, data=data or None,
                      files=files or None, timeout=120)
    for line in r.headers.get_list("set-cookie"):
        pair, _, rest = line.partition(";")
        name, _, value = pair.partition("=")
        s["cookies"].pop(name, None)
        if "1970" not in rest and "max-age=0" not in rest.lower():   # otherwise the app is deleting it (sign out)
            s["cookies"][name] = value
    save(s)
    return r


def login(args) -> None:
    s = load()
    r = request(s, "POST", "/recruiter/login", [f"email={LOGIN}", f"password={s['password']}"])
    print("Logged in as a recruiter." if r.status_code == 303 else f"Login failed: {r.status_code}")


def page_text(html: str) -> str:
    from html import unescape
    html = re.sub(r"(?s)<(script|style|svg)\b.*?</\1>", " ", html)
    html = re.sub(r"<(form|input|select|option|textarea|button|a)\b([^>]*)>", r" [\1\2] ", html)
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html)))


def http(args) -> None:
    s = load()
    r = request(s, args.method.upper(), args.path, args.form, args.upload)
    print(f"{r.status_code} {r.headers.get('location', '')}".strip())
    text = page_text(r.text)
    for want in args.find:
        print(f"{'FOUND' if want in text or want in r.text else 'NOT FOUND'}: {want}")
    if s["data"] == "copy":
        print("(page not shown: this copy holds real candidate data)")
    elif not args.find:
        print(text[:MAX_TEXT])


def sql(args) -> None:
    s = load()
    con = sqlite3.connect(f"file:{(Path(s['folder']) / 'sandbox.db').as_posix()}?mode=ro", uri=True)
    cur = con.execute(args.query)
    print(" | ".join(d[0] for d in cur.description or []))
    for row in cur.fetchmany(50):
        print(" | ".join("[hidden]" if s["data"] == "copy" and isinstance(v, (str, bytes)) else str(v)[:500] for v in row))
    con.close()


def stop(args) -> None:
    s = load()
    if os.name == "nt":
        shown = subprocess.run(["tasklist", "/FI", f"PID eq {s['pid']}", "/NH"], capture_output=True, text=True).stdout
        if "python" in shown.lower():
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(s["pid"])], capture_output=True)
    else:
        try:
            os.killpg(s["pid"], 15)
        except OSError:
            pass
    folder = Path(s["folder"])
    for _ in range(20):
        shutil.rmtree(folder, ignore_errors=True)
        if not folder.exists():
            break
        time.sleep(0.5)
    state_file().unlink(missing_ok=True)
    print("Copy deleted." if not folder.exists() else f"Could not delete {folder}: delete it by hand.")
    same = test_gate.fingerprint(ROOT, (".",)) == s["before"]
    print("Project files: unchanged since start." if same else "Project files: CHANGED since start. Say so in the report.")


def main() -> None:
    if VENV and Path(sys.prefix).resolve() != VENV.parents[1].resolve():
        sys.exit(subprocess.run([str(VENV), __file__, *sys.argv[1:]]).returncode)
    sys.stdout.reconfigure(encoding="utf-8")
    # Git Bash turns an argument like /recruiter into C:/Program Files/Git/recruiter: turn it back.
    sys.argv[1:] = [re.sub(r"[A-Za-z]:/(?:Program Files|PROGRA~1)/Git/", "/", a) for a in sys.argv[1:]]
    p = argparse.ArgumentParser(prog="sandbox.py")
    sub = p.add_subparsers(required=True)
    c = sub.add_parser("start")
    c.add_argument("--data", choices=("demo", "copy"), default="demo")
    c.set_defaults(run=start)
    c = sub.add_parser("test")
    c.add_argument("paths", nargs="*")
    c.add_argument("-k")
    c.set_defaults(run=test)
    sub.add_parser("login").set_defaults(run=login)
    c = sub.add_parser("http")
    c.add_argument("method")
    c.add_argument("path")
    c.add_argument("--form", action="append", default=[], metavar="NAME=VALUE")
    c.add_argument("--upload", action="append", default=[], metavar="FIELD=FILE.txt=TEXT")
    c.add_argument("--find", action="append", default=[])
    c.set_defaults(run=http)
    c = sub.add_parser("sql")
    c.add_argument("query")
    c.set_defaults(run=sql)
    sub.add_parser("stop").set_defaults(run=stop)
    args = p.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
