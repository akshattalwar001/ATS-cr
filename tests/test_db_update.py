"""Numbered database updates (change update-database-safely). Made-up data only."""
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from app import db_update, models, pyversion, schema  # noqa: F401  (models registers the tables)
from app.db import Base
from legacy_db import make_old

ROOT = Path(__file__).resolve().parent.parent
HEAD = "0003"


def url_of(path: Path) -> str:
    return f"sqlite:///{path.as_posix()}"


def query(path: Path, statement: str):
    con = sqlite3.connect(path)
    try:
        rows = con.execute(statement).fetchall()
        con.commit()
        return rows
    finally:
        con.close()


def backups(folder: Path) -> list:
    return sorted(folder.glob("*.backup-*.db"))


def run(url: str, *command: str):
    env = {**os.environ, "DATABASE_URL": url, "PYTHONPATH": str(ROOT)}
    return subprocess.run([sys.executable, *command], cwd=ROOT, env=env, capture_output=True, text=True, input="",
                          timeout=120)


@pytest.fixture
def extra_step(monkeypatch, tmp_path):
    """The real steps plus one more, written by the test."""
    folder = tmp_path / "steps"
    shutil.copytree(schema.SCRIPTS, folder, ignore=shutil.ignore_patterns("__pycache__"))
    monkeypatch.setattr(schema, "SCRIPTS", folder)

    def write(body: str):
        (folder / "versions" / "0004_test.py").write_text(
            '"""Test step."""\nfrom alembic import op\nimport sqlalchemy as sa\n'
            'revision = "0004"\ndown_revision = "0003"\nbranch_labels = None\ndepends_on = None\n\n\n'
            f"def upgrade():\n    {body}\n", encoding="utf-8")
        shutil.rmtree(folder / "versions" / "__pycache__", ignore_errors=True)
    return write


# ---------------------------------------------------------------- a new database
def test_a_new_database_is_created_current_and_a_second_run_does_nothing(tmp_path, capsys):
    url = url_of(tmp_path / "new.db")
    assert schema.state(url) == "behind" and not (tmp_path / "new.db").exists()
    db_update.update(url)
    assert schema.state(url) == "current"
    capsys.readouterr()
    db_update.update(url)
    assert "Nothing to do" in capsys.readouterr().out
    assert backups(tmp_path) == []
    assert query(tmp_path / "new.db", "SELECT * FROM audit_log") == []


def differences_from_models(url: str, metadata: sa.MetaData) -> list:
    engine = sa.create_engine(url)
    with engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={
            "compare_type": True,
            "include_name": lambda name, kind, parents: kind != "table" or name not in db_update.NOT_OURS})
        found = compare_metadata(context, metadata)
    engine.dispose()
    return found


def test_the_steps_match_the_models_so_a_model_change_needs_a_step(tmp_path):
    url = url_of(tmp_path / "new.db")
    db_update.run_steps(url)
    assert differences_from_models(url, Base.metadata) == []
    changed = sa.MetaData()
    for table in Base.metadata.sorted_tables:
        table.to_metadata(changed)
    changed.tables["jobs"].append_column(sa.Column("a_new_setting", sa.Boolean()))
    assert differences_from_models(url, changed)


# ---------------------------------------------------------------- an existing database
@pytest.mark.parametrize("today", [True, False], ids=["today", "older"])
def test_an_old_database_ends_up_like_a_new_one_and_keeps_every_row(tmp_path, today):
    path = tmp_path / "old.db"
    url = make_old(path, today=today)
    before = db_update.row_counts(url)
    db_update.update(url)
    after = db_update.row_counts(url)
    assert db_update.differences(db_update.structure(url), db_update.new_structure()) == ([], [])
    assert after == before                       # no job had shortlisting on, so no audit entry either
    assert query(path, "SELECT interview_difficulty, proctoring_level, verification_questions, whole_skills, "
                       "auto_reject FROM jobs") == [("medium", "standard", 2, "[]", 0)]
    assert query(path, "SELECT kind, claim FROM interview_turns") == [("skill", "")]
    assert query(path, "SELECT pipeline, screening_checks, processing_run_id, person_key, created_at "
                       "FROM applications") == [("{}", "{}", None, "", "2026-01-02 03:04:05.000000")]


def test_unknown_columns_and_tables_are_kept_and_named(tmp_path, capsys):
    path = tmp_path / "old.db"
    url = make_old(path)
    query(path, "ALTER TABLE jobs ADD COLUMN retired_field TEXT DEFAULT 'kept value'")
    query(path, "CREATE TABLE retired_table (x INTEGER)")
    db_update.update(url)
    out = capsys.readouterr().out
    assert "column jobs.retired_field" in out and "table retired_table" in out and "kept value" not in out
    assert query(path, "SELECT retired_field FROM jobs") == [("kept value",)]


def test_unknown_columns_are_named_when_the_database_is_not_a_file(tmp_path, capsys, monkeypatch):
    """PostgreSQL has no file to copy; it must still be told what was kept."""
    path = tmp_path / "old.db"
    url = make_old(path)
    query(path, "ALTER TABLE jobs ADD COLUMN retired_field TEXT")
    monkeypatch.setattr(db_update.schema, "sqlite_path", lambda url: None)
    db_update.update(url)
    out = capsys.readouterr().out
    assert "no backup is made here" in out and "column jobs.retired_field" in out


# ---------------------------------------------------------------- shortlisting off, once
def test_shortlisting_is_switched_off_once_and_audited(tmp_path):
    path = tmp_path / "old.db"
    url = make_old(path)
    query(path, "UPDATE jobs SET auto_shortlist = 1")
    statuses = query(path, "SELECT status, auto_status FROM applications")
    db_update.update(url)
    assert query(path, "SELECT auto_shortlist FROM jobs") == [(0,)]
    assert query(path, "SELECT actor, detail FROM audit_log WHERE action = 'auto_shortlist_switched_off'") == [
        ("system", "jobs=1")]
    assert query(path, "SELECT status, auto_status FROM applications") == statuses
    query(path, "UPDATE jobs SET auto_shortlist = 1")        # a later choice by a recruiter
    db_update.update(url)
    assert query(path, "SELECT auto_shortlist FROM jobs") == [(1,)]


# ---------------------------------------------------------------- failures
def test_a_failed_step_leaves_the_last_good_step_and_can_be_run_again(tmp_path, extra_step):
    path = tmp_path / "new.db"
    url = url_of(path)
    extra_step("op.create_table('half_done', sa.Column('x', sa.Integer()))\n    raise RuntimeError('broken')")
    with pytest.raises(db_update.UpdateError, match=r"Step 0004 \(Test step\.\) failed: RuntimeError: broken"):
        db_update.update(url)
    assert schema.revision(url) == HEAD
    assert query(path, "SELECT name FROM sqlite_master WHERE name = 'half_done'") == []
    extra_step("op.create_table('half_done', sa.Column('x', sa.Integer()))")
    db_update.update(url)
    assert schema.revision(url) == "0004"


def test_a_database_in_use_is_not_changed(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    url = make_old(path)
    monkeypatch.setattr(db_update, "BUSY_SECONDS", 0.2)
    other = sqlite3.connect(path)
    other.execute("BEGIN IMMEDIATE")
    try:
        with pytest.raises(db_update.UpdateError, match="Stop the app"):
            db_update.update(url)
    finally:
        other.close()
    assert schema.revision(url) is None


# ---------------------------------------------------------------- backup
def test_an_existing_database_is_backed_up_before_the_first_step(tmp_path, capsys):
    url = make_old(tmp_path / "old.db")
    db_update.update(url)
    [copy] = backups(tmp_path)
    assert copy.name in capsys.readouterr().out
    assert schema.revision(url_of(copy)) is None and query(copy, "SELECT COUNT(*) FROM jobs") == [(1,)]


def test_no_change_when_the_backup_fails(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    url = make_old(path)
    before = path.read_bytes()

    def broken(source, target):
        target.write_bytes(b"partial")
        raise OSError("disk full")

    monkeypatch.setattr(db_update, "copy_sqlite", broken)
    with pytest.raises(db_update.UpdateError, match="nothing was changed"):
        db_update.update(url)
    assert path.read_bytes() == before and backups(tmp_path) == []


# ---------------------------------------------------------------- trial
def test_a_trial_reports_counts_only_and_leaves_the_database_alone(tmp_path, capsys, monkeypatch):
    path = tmp_path / "old.db"
    url = make_old(path)
    before = path.read_bytes()
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(db_update.tempfile, "tempdir", str(scratch))
    db_update.trial(url)
    out = capsys.readouterr().out
    assert "The structure matches a new database." in out and "candidates: 1 -> 1" in out
    assert "Zelda" not in out and "zelda" not in out
    assert path.read_bytes() == before and list(scratch.iterdir()) == [] and backups(tmp_path) == []


def test_a_failed_trial_shows_no_stored_value_and_deletes_the_copy(tmp_path, extra_step, monkeypatch):
    url = make_old(tmp_path / "old.db")
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(db_update.tempfile, "tempdir", str(scratch))
    extra_step("name = op.get_bind().execute(sa.text('SELECT name FROM candidates')).scalar()\n"
               "    raise ValueError(f'bad value {name!r}')")
    with pytest.raises(db_update.UpdateError) as failed:
        db_update.trial(url)
    assert "Step 0004" in str(failed.value) and "Zelda" not in str(failed.value)
    assert list(scratch.iterdir()) == []


# ---------------------------------------------------------------- refusing to start
PROGRAMS = {"web app": ("-c", "import app.main"), "email intake": ("-m", "app.email_intake", "poll"),
            "login script": ("create_recruiter.py", "someone@example.com"), "demo data": ("seed.py",)}


@pytest.mark.parametrize("program", PROGRAMS)
def test_nothing_starts_on_a_database_that_is_behind(tmp_path, program):
    path = tmp_path / "old.db"
    url = make_old(path)
    before = path.read_bytes()
    result = run(url, *PROGRAMS[program])
    assert result.returncode != 0 and "python -m app.db_update" in result.stderr
    assert path.read_bytes() == before


def test_a_new_setup_is_refused_until_the_command_has_run(tmp_path):
    url = url_of(tmp_path / "new.db")
    assert "python -m app.db_update" in run(url, "-c", "import app.main").stderr
    assert not (tmp_path / "new.db").exists()
    assert run(url, "-m", "app.db_update", "check").returncode == 1
    assert run(url, "-m", "app.db_update").returncode == 0
    assert run(url, "-c", "import app.main").returncode == 0


def test_a_database_from_newer_code_is_refused(tmp_path):
    path = tmp_path / "new.db"
    url = url_of(path)
    db_update.run_steps(url)
    query(path, "UPDATE alembic_version SET version_num = '9999'")
    result = run(url, "-c", "import app.main")
    assert result.returncode != 0 and "newer version" in result.stderr
    for command in (db_update.update, db_update.trial):
        with pytest.raises(db_update.UpdateError, match="newer version"):
            command(url)


# ---------------------------------------------------------------- Python version
def test_only_python_3_12_is_accepted():
    pyversion.require((3, 12, 10))
    for other in ((3, 10, 0), (3, 13, 1)):
        with pytest.raises(SystemExit, match="needs Python 3.12"):
            pyversion.require(other)
