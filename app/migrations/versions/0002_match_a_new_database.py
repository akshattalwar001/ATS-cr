"""Make an older database match a new one.

Columns added at startup allowed empty values and carried database defaults. Fill the empty values, require them, drop the
defaults, correct the types and add missing links. A new database passes through unchanged. Unknown columns are kept.
"""
from alembic import op
import sqlalchemy as sa

from app.migrations.baseline import META

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

# The default each column had when startup added it, where it is not the empty value of its type.
STARTING_VALUES = {
    ("jobs", "interview_difficulty"): "medium",
    ("jobs", "proctoring_level"): "standard",
    ("jobs", "verification_questions"): 2,
    ("jobs", "whole_skills"): [],
    ("applications", "doc_meta"): {},
    ("applications", "shingles"): [],
    ("applications", "screening_checks"): {},
    ("applications", "pipeline"): {},
    ("interview_turns", "kind"): "skill",
}


def _starting_value(table: str, column):
    if (table, column.name) in STARTING_VALUES:
        return STARTING_VALUES[(table, column.name)]
    if isinstance(column.type, sa.Boolean):
        return False
    if isinstance(column.type, (sa.Integer, sa.Float)):
        return 0
    if isinstance(column.type, sa.String):
        return ""
    return None                     # no sensible value: an empty one stays and the step fails, changing nothing


def upgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect
    for table in META.sorted_tables:
        inspector = sa.inspect(bind)
        have = {c["name"]: c for c in inspector.get_columns(table.name)}
        linked = {tuple(f["constrained_columns"]) for f in inspector.get_foreign_keys(table.name)}
        changes = {}
        for column in table.columns:
            old = have[column.name]
            if column.primary_key:
                continue
            retype = old["type"].compile(dialect) != column.type.compile(dialect)
            tighten = old["nullable"] and not column.nullable
            if tighten:
                value = _starting_value(table.name, column)
                if value is not None:
                    bind.execute(table.update().where(column.is_(None)).values({column.name: value}))
            if retype or tighten or old["default"] is not None:
                changes[column.name] = dict(
                    existing_type=old["type"], existing_nullable=old["nullable"], nullable=column.nullable,
                    server_default=None, **({"type_": column.type} if retype else {}))
        links = [f for f in table.foreign_key_constraints if tuple(f.column_keys) not in linked]
        if not changes and not links:
            continue
        with op.batch_alter_table(table.name) as batch:
            for name, change in changes.items():
                batch.alter_column(name, **change)
            for link in links:
                batch.create_foreign_key(f"fk_{table.name}_{'_'.join(link.column_keys)}", link.referred_table.name,
                                         list(link.column_keys), [e.column.name for e in link.elements],
                                         ondelete=link.ondelete)


def downgrade() -> None:
    raise NotImplementedError("Steps have no way back. Restore the backup instead.")
