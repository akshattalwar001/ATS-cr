"""Build an SQLite database the way an earlier version of the app did, with made-up data only.

The original tables are the base tables without the columns that were later added at startup; `today=True` then adds those
columns with the same statements the app used to run.
"""
import json
import re
import sqlite3
from pathlib import Path

import sqlalchemy as sa

from app.migrations.baseline import META
from data.legacy_columns import COLUMNS

ADDED = {tuple(re.match(r"ALTER TABLE (\w+) ADD COLUMN (\w+)", ddl).groups()) for ddl in COLUMNS}


def _original() -> sa.MetaData:
    old = sa.MetaData()
    for table in META.sorted_tables:
        kept = [c for c in table.columns if (table.name, c.name) not in ADDED]
        copies = [sa.Column(c.name, c.type, primary_key=c.primary_key, nullable=c.nullable,
                            unique=c.unique, *[sa.ForeignKey(f.target_fullname, ondelete=f.ondelete)
                                               for f in c.foreign_keys]) for c in kept]
        unique = [sa.UniqueConstraint(*[c.name for c in u.columns]) for u in table.constraints
                  if isinstance(u, sa.UniqueConstraint)]
        new = sa.Table(table.name, old, *copies, *unique)
        for index in table.indexes:
            names = [c.name for c in index.columns]
            if all(n in new.c for n in names):
                sa.Index(index.name, *[new.c[n] for n in names], unique=index.unique)
    return old


def _value(column):
    """A made-up value for a required column."""
    if column.name == "email":
        return "zelda.testperson@example.com"
    if column.name in ("name", "title"):
        return "Zelda Testperson"
    if isinstance(column.type, sa.Boolean):
        return True
    if isinstance(column.type, (sa.Integer, sa.Float)):
        return 1
    if isinstance(column.type, sa.JSON):
        return json.dumps([])
    if isinstance(column.type, sa.DateTime):
        return "2026-01-02 03:04:05.000000"
    return "made-up"


def make_old(path: Path, today: bool = True) -> str:
    """One row in every table. Returns the database URL."""
    url = f"sqlite:///{path.as_posix()}"
    old = _original()
    engine = sa.create_engine(url)
    old.create_all(engine)
    engine.dispose()
    con = sqlite3.connect(path)
    for table in old.sorted_tables:
        names = [c.name for c in table.columns if not c.nullable or c.primary_key]
        values = [1 if table.c[n].primary_key or table.c[n].foreign_keys else _value(table.c[n]) for n in names]
        con.execute(f"INSERT INTO {table.name} ({', '.join(names)}) VALUES ({', '.join('?' * len(names))})", values)
    if today:
        for ddl in COLUMNS:
            con.execute(ddl)
    con.commit()
    con.close()
    return url
