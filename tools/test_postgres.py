"""Run the whole test suite, and the restart checks, against a throwaway PostgreSQL in Docker.

    python tools/test_postgres.py

Needs Docker running. The container listens on this computer only, holds made-up data and is removed afterwards.
"""
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IMAGE = "postgres:17"


def docker(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=600)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main() -> int:
    try:
        running = docker("info").returncode == 0
    except FileNotFoundError:
        running = False
    if not running:
        print("Docker is not running. Start Docker Desktop and run this again.")
        return 2
    name, port = f"ats-test-pg-{os.getpid()}", free_port()
    # "trust": no password, reachable from this computer only, deleted afterwards.
    made = docker("run", "-d", "--name", name, "-e", "POSTGRES_HOST_AUTH_METHOD=trust", "-p", f"127.0.0.1:{port}:5432",
                  IMAGE)
    if made.returncode:
        print(f"Could not start PostgreSQL:\n{made.stderr.strip()}")
        return 2
    try:
        for _ in range(60):
            if docker("exec", name, "pg_isready", "-h", "127.0.0.1", "-U", "postgres").returncode == 0:
                break
            time.sleep(1)
        else:
            print("PostgreSQL did not become ready.")
            return 2
        env = {**os.environ, "ATS_TEST_DATABASE_URL": f"postgresql://postgres@127.0.0.1:{port}/postgres",
               "ATS_TEST_PG_CONTAINER": ""}
        failed = 0
        print("--- whole suite on PostgreSQL", flush=True)
        failed |= subprocess.run([sys.executable, "-m", "pytest", "-q", "--tb=short", "-p", "no:cacheprovider"],
                                 cwd=ROOT, env=env).returncode
        print("--- restart and outage checks", flush=True)
        env["ATS_TEST_PG_CONTAINER"] = name
        failed |= subprocess.run([sys.executable, "-m", "pytest", "-q", "--tb=short", "-p", "no:cacheprovider",
                                  "tests/test_postgres_restart.py"], cwd=ROOT, env=env).returncode
        return 1 if failed else 0
    finally:
        docker("rm", "-f", "-v", name)


if __name__ == "__main__":
    sys.exit(main())
