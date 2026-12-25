"""Alembic's entry point. The caller (app.db_update) hands over an open connection."""
from alembic import context

context.configure(connection=context.config.attributes["connection"], target_metadata=None,
                  transaction_per_migration=True,   # a failed step leaves the earlier ones recorded
                  transactional_ddl=True)           # structure changes roll back with their step
with context.begin_transaction():
    context.run_migrations()
