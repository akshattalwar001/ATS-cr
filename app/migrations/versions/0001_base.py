"""Base: create any table, column or index that is missing.

Works on an empty database, on one made by the app's earlier startup changes, and on an older one. Columns added to an
existing table allow empty values here; step 0002 fills them and tightens them.
"""
from alembic import op
import sqlalchemy as sa

from app.migrations.baseline import META

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    for table in META.sorted_tables:
        inspector = sa.inspect(bind)
        if not inspector.has_table(table.name):
            table.create(bind)
            continue
        have = {c["name"] for c in inspector.get_columns(table.name)}
        for column in table.columns:
            if column.name not in have:
                op.add_column(table.name, sa.Column(column.name, column.type, nullable=True))
        have_indexes = {i["name"] for i in sa.inspect(bind).get_indexes(table.name)}
        for index in table.indexes:
            if index.name not in have_indexes:
                index.create(bind)


def downgrade() -> None:
    raise NotImplementedError("Steps have no way back. Restore the backup instead.")
