"""Run the numbered database update steps.

    python -m app.db_update          back up (SQLite), then run the pending steps
    python -m app.db_update check    say whether the database is up to date; changes nothing
    python -m app.db_update trial    run the steps on a temporary copy and report; the database is not changed

Output names steps, tables and columns only, never stored values: the database holds personal data.
"""
import re
import sqlite3
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from sqlalchemy import create_engine, event, func, inspect, select, table as sql_table

from . import schema
from .db import DATABASE_URL

# LangGraph creates and manages these itself (app/orchestration/checkpoints.py).
NOT_OURS = {"alembic_version", "checkpoints", "writes", "checkpoint_blobs", "checkpoint_writes", "checkpoint_migrations"}
BUSY_SECONDS = 5


class UpdateError(Exception):
    pass


NEWER = ("The database was updated by a newer version of the ATS. Use that version, or restore the backup made before "
         "the update.")


def _engine(url: str):
    if not url.startswith("sqlite"):
        return create_engine(url)
    engine = create_engine(url, connect_args={"timeout": BUSY_SECONDS})

    # Python's SQLite driver starts no transaction for structure changes by itself, so a failed step would leave half
    # its changes behind. Take over: every transaction begins here.
    @event.listens_for(engine, "connect")
    def _no_driver_transactions(connection, _record):
        connection.isolation_level = None

    @event.listens_for(engine, "begin")
    def _begin(connection):
        connection.exec_driver_sql("BEGIN IMMEDIATE")

    return engine


def _reason(error: BaseException) -> str:
    """Error type and short reason, without the statement, its parameters or any quoted value."""
    original = getattr(error, "orig", None) or error
    lines = str(original).strip().splitlines()
    text = re.sub(r"\"[^\"]*\"|'[^']*'|\([^)]*\)=\([^)]*\)", "...", lines[0] if lines else "")
    return f"{type(original).__name__}: {text}"[:300]


def pending(url: str) -> list:
    """Steps not yet recorded in the database, oldest first."""
    found = schema.revision(url)
    steps = list(reversed(list(schema.scripts().walk_revisions())))
    ids = [s.revision for s in steps]
    return steps[ids.index(found) + 1:] if found in ids else steps


def _title(step) -> str:
    return step.doc.splitlines()[0]


def run_steps(url: str) -> None:
    from alembic import command
    engine = _engine(url)
    try:
        with engine.connect() as connection:
            cfg = schema.config()
            cfg.attributes["connection"] = connection
            command.upgrade(cfg, "head")
    except Exception as error:
        if "database is locked" in str(error):
            raise UpdateError("The database is in use. Stop the app and run the command again. The step that was "
                              "blocked changed nothing.") from None
        left = pending(url)
        step = f"{left[0].revision} ({_title(left[0])})" if left else "unknown"
        raise UpdateError(f"Step {step} failed: {_reason(error)}\nThe database is as it was after the last successful "
                          "step.") from None
    finally:
        engine.dispose()


def copy_sqlite(source: Path, target: Path) -> None:
    """A consistent copy, including what is still in the write-ahead log, checked before it is trusted."""
    src = sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True, timeout=BUSY_SECONDS)
    try:
        dst = sqlite3.connect(target)
        try:
            src.backup(dst)
            if dst.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise sqlite3.DatabaseError("the copy did not pass its integrity check")
        finally:
            dst.close()
    finally:
        src.close()


def backup(path: Path) -> Path:
    stem = f"{path.stem}.backup-{datetime.now():%Y%m%d-%H%M%S}"
    target, n = path.with_name(f"{stem}.db"), 1
    while target.exists():
        n += 1
        target = path.with_name(f"{stem}-{n}.db")
    try:
        copy_sqlite(path, target)
    except Exception as error:
        target.unlink(missing_ok=True)
        raise UpdateError(f"The backup could not be made, so nothing was changed: {_reason(error)}") from None
    return target


def structure(url: str) -> dict:
    """Tables, columns, indexes and links, in a form two databases can be compared by."""
    engine = create_engine(url)
    try:
        inspector = inspect(engine)
        found = {}
        for name in inspector.get_table_names():
            if name in NOT_OURS:
                continue
            indexes = {(tuple(i["column_names"]), bool(i["unique"])) for i in inspector.get_indexes(name)
                       if not i.get("duplicates_constraint")}
            indexes |= {(tuple(u["column_names"]), True) for u in inspector.get_unique_constraints(name)}
            found[name] = {
                "columns": {c["name"]: (c["type"].compile(engine.dialect), c["nullable"],
                                        None if str(c["default"]).startswith("nextval(") else c["default"])
                            for c in inspector.get_columns(name)},
                "indexes": indexes,
                "links": {(tuple(f["constrained_columns"]), f["referred_table"], tuple(f["referred_columns"]),
                           f.get("options", {}).get("ondelete")) for f in inspector.get_foreign_keys(name)},
            }
        return found
    finally:
        engine.dispose()


def new_structure() -> dict:
    """The structure the steps give an empty (SQLite) database."""
    with tempfile.TemporaryDirectory() as folder:
        url = f"sqlite:///{(Path(folder) / 'new.db').as_posix()}"
        run_steps(url)
        return structure(url)


def differences(found: dict, new: dict) -> tuple[list[str], list[str]]:
    """(differences from a new database, unknown tables and columns that are kept)."""
    wrong, unknown = [], [f"table {name}" for name in sorted(set(found) - set(new))]
    for name, want in sorted(new.items()):
        have = found.get(name)
        if have is None:
            wrong.append(f"table {name} is missing")
            continue
        unknown += [f"column {name}.{c}" for c in sorted(set(have["columns"]) - set(want["columns"]))]
        wrong += [f"column {name}.{c} differs" for c, spec in want["columns"].items() if have["columns"].get(c) != spec]
        wrong += [f"{part} of {name} differ" for part in ("indexes", "links") if have[part] != want[part]]
    return wrong, unknown


def row_counts(url: str) -> dict:
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            return {name: connection.execute(select(func.count()).select_from(sql_table(name))).scalar()
                    for name in sorted(inspect(connection).get_table_names()) if name not in NOT_OURS}
    finally:
        engine.dispose()


def update(url: str = DATABASE_URL) -> None:
    try:
        found, steps = schema.state(url), pending(url)
    except Exception as error:
        raise UpdateError(f"The database could not be read. Stop the app and try again. {_reason(error)}") from None
    if found == "newer":
        raise UpdateError(NEWER)
    if not steps:
        print("The database is up to date. Nothing to do.")
        return
    path = schema.sqlite_path(url)
    if path is None:
        print("Not an SQLite file, so no backup is made here. Back the database up first (README).")
    elif path.is_file() and path.stat().st_size:
        print(f"Backup: {backup(path)}")
    run_steps(url)
    for step in steps:
        print(f"Done: step {step.revision}, {_title(step)}")
    for item in differences(structure(url), new_structure())[1]:     # names only, so any database compares
        print(f"Kept, not used by the app: {item}")
    print("The database is up to date.")


def trial(url: str = DATABASE_URL) -> None:
    path = schema.sqlite_path(url)
    if path is None or not path.is_file():
        raise UpdateError("A trial needs an existing SQLite database file.")
    if schema.state(url) == "newer":
        raise UpdateError(NEWER)
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "copy.db"
        try:
            copy_sqlite(path, copy)
        except Exception as error:
            raise UpdateError(f"The copy could not be made: {_reason(error)}") from None
        copy_url = f"sqlite:///{copy.as_posix()}"
        before = row_counts(copy_url)
        run_steps(copy_url)
        after = row_counts(copy_url)
        wrong, unknown = differences(structure(copy_url), new_structure())
    print("Trial on a temporary copy, now deleted. The database itself was not changed.")
    print("Rows in each table, before -> after:")
    for name, rows in after.items():
        print(f"  {name}: {before.get(name, 0)} -> {rows}")
    for item in unknown:
        print(f"Kept, not used by the app: {item}")
    if wrong:
        raise UpdateError("The updated copy does not match a new database:\n  " + "\n  ".join(wrong))
    print("The structure matches a new database.")


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    try:
        if not argv:
            update()
        elif argv == ["trial"]:
            trial()
        elif argv == ["check"]:
            found = schema.state()
            print({"current": "The database is up to date.",
                   "behind": f"Steps are waiting. Run: {schema.COMMAND}",
                   "newer": "The database was updated by a newer version of the ATS."}[found])
            if found != "current":
                sys.exit(1)
        else:
            sys.exit("Usage: python -m app.db_update [check | trial]")
    except UpdateError as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
