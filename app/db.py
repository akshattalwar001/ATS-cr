import os
import re
from pathlib import Path

from sqlalchemy import create_engine, event, inspect
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker, DeclarativeBase

from .textlimits import clean


def _load_dotenv():
    """Load KEY=VALUE pairs from a project-root .env into os.environ.

    Minimal, dependency-free. Existing environment variables always win, so a real
    exported value is never overridden by the file.
    """
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if not env_path.is_file():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./ats.db")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)
# SQLite: wait up to 30 s for the single writer, so concurrent runs (mailbox fetch, uploads) queue instead of
# failing with "database is locked" (specs/010).


def engine_options(url: str) -> dict:
    # hide_parameters: a failed statement is logged without the values, which are candidate details.
    if url.startswith("sqlite"):
        return {"hide_parameters": True, "connect_args": {"check_same_thread": False, "timeout": 30}}
    # pool_pre_ping: a connection that died with a database restart is replaced before it is used.
    return {"hide_parameters": True, "pool_pre_ping": True}


engine = create_engine(DATABASE_URL, **engine_options(DATABASE_URL))
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


_QUOTED = re.compile(r"\"[^\"]*\"|'[^']*'")


@event.listens_for(Engine, "handle_error")
def _no_values_in_errors(context):
    """PostgreSQL's error text quotes values ("Failing row contains (...)"), which would reach logs and audit details.

    Keep only the main sentence, with quoted parts removed, and the names of what was involved.
    """
    error = context.original_exception
    diag = getattr(error, "diag", None)          # only the PostgreSQL driver has it
    if diag is None or context.sqlalchemy_exception is None:
        return
    where = ".".join(n for n in (diag.table_name, diag.column_name or diag.constraint_name) if n)
    short = f"{_QUOTED.sub('...', diag.message_primary or 'database error')} [{error.sqlstate} {where}]".strip()
    error.args = (short,)
    context.sqlalchemy_exception.args = (f"({type(error).__name__}) {short}",)


class Base(DeclarativeBase):
    pass


@event.listens_for(Session, "before_flush")
def _no_null_characters(session, _context, _instances):
    """PostgreSQL refuses them; they reach us from emails, resumes and typed text."""
    for row in [*session.new, *session.dirty]:
        for column in inspect(row).mapper.column_attrs:
            value = row.__dict__.get(column.key)
            if isinstance(value, str) and "\x00" in value:
                setattr(row, column.key, clean(value))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
