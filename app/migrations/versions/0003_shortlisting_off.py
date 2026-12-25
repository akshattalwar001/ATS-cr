"""Switch automatic shortlisting off for every job that already exists, once.

It stays locked until a fairness pass (app/fairness_gate.py); after that a recruiter may turn it on again, and this step,
having run, never undoes it. No application's status or suggestion changes.
"""
from datetime import datetime, timezone

from alembic import op

from app.migrations.baseline import META

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    jobs, audit_log = META.tables["jobs"], META.tables["audit_log"]
    bind = op.get_bind()
    changed = bind.execute(jobs.update().where(jobs.c.auto_shortlist.is_(True)).values(auto_shortlist=False)).rowcount
    if changed:
        bind.execute(audit_log.insert().values(at=datetime.now(timezone.utc), actor="system",
                                               action="auto_shortlist_switched_off", application_id=None,
                                               detail=f"jobs={changed}"))


def downgrade() -> None:
    raise NotImplementedError("Steps have no way back. Restore the backup instead.")
