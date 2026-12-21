"""Persist structured dismissal feedback and scan fingerprints."""
from alembic import op
import sqlalchemy as sa

revision = "0004_dismissal_feedback"
down_revision = "0003_monitoring"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if inspector.has_table("findings"):
        columns = {column["name"] for column in inspector.get_columns("findings")}
        if "fingerprint" not in columns:
            op.add_column("findings", sa.Column("fingerprint", sa.String(length=64), nullable=True))

    if inspector.has_table("audit_events"):
        columns = {column["name"] for column in inspector.get_columns("audit_events")}
        if "reason" not in columns:
            op.add_column("audit_events", sa.Column("reason", sa.Text(), nullable=True))
        if "feedback_category" not in columns:
            op.add_column("audit_events", sa.Column("feedback_category", sa.String(length=40), nullable=True))
        if "finding_fingerprint" not in columns:
            op.add_column("audit_events", sa.Column("finding_fingerprint", sa.String(length=64), nullable=True))

        audit_events = sa.table(
            "audit_events",
            sa.column("id", sa.String()),
            sa.column("action", sa.String()),
            sa.column("reason", sa.Text()),
        )
        legacy_dismissals = bind.execute(sa.select(audit_events.c.id, audit_events.c.action).where(
            audit_events.c.action.like("dismiss: %"))).all()
        for event_id, action in legacy_dismissals:
            bind.execute(sa.update(audit_events).where(audit_events.c.id == event_id).values(
                action="dismiss", reason=action[len("dismiss: "):]))

    if inspector.has_table("monitoring_runs"):
        columns = {column["name"] for column in inspector.get_columns("monitoring_runs")}
        if "suppressed_count" not in columns:
            op.add_column("monitoring_runs", sa.Column(
                "suppressed_count", sa.Integer(), server_default="0", nullable=False))


def downgrade() -> None:
    raise NotImplementedError("Dismissal feedback is retained; downgrade would discard audit history")