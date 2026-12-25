"""Is the database at the version this code expects? Nothing here changes the database.

The structure is changed only by `python -m app.db_update` (numbered steps in app/migrations/versions/).
"""
import sys
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError

from .db import DATABASE_URL

COMMAND = "python -m app.db_update"
SCRIPTS = Path(__file__).resolve().parent / "migrations"


def config():
    from alembic.config import Config
    cfg = Config()
    cfg.set_main_option("script_location", SCRIPTS.as_posix())
    return cfg


def scripts():
    from alembic.script import ScriptDirectory
    return ScriptDirectory.from_config(config())


def sqlite_path(url: str) -> Path | None:
    """The database file, or None when the database is not an SQLite file."""
    parsed = make_url(url)
    if not parsed.drivername.startswith("sqlite") or parsed.database in (None, "", ":memory:"):
        return None
    return Path(parsed.database)


def revision(url: str = DATABASE_URL) -> str | None:
    """The last step recorded in the database, or None. Never creates an SQLite file."""
    path = sqlite_path(url)
    if path is not None and not path.is_file():
        return None
    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            if not inspect(conn).has_table("alembic_version"):
                return None
            return conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
    finally:
        engine.dispose()


def state(url: str = DATABASE_URL) -> str:
    """"current", "behind" (steps still to run) or "newer" (updated by newer code)."""
    found = revision(url)
    steps = scripts()
    if found == steps.get_current_head():
        return "current"
    if found is None or any(s.revision == found for s in steps.walk_revisions()):
        return "behind"
    return "newer"


def require_current(url: str = DATABASE_URL) -> None:
    """Stop the program before it touches a database at the wrong version."""
    try:
        found = state(url)
    except OperationalError:
        sys.exit("The database cannot be reached. Check that it is running and that DATABASE_URL is right.")
    if found == "behind":
        sys.exit(f"The database is not up to date. Stop the app and run: {COMMAND}")
    if found == "newer":
        sys.exit("The database was updated by a newer version of the ATS. Use that version, "
                 "or restore the backup made before the update.")
