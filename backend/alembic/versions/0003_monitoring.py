"""Add durable monitoring schedules, run history, routes, and assignments."""
from alembic import op
import sqlalchemy as sa

revision = "0003_monitoring"
down_revision = "0002_intelligence_records"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table("monitoring_schedules"):
        op.create_table(
            "monitoring_schedules",
            sa.Column("id", sa.String(), nullable=False),
            sa.Column("organization_id", sa.String(), nullable=False),
            sa.Column("enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
            sa.Column("interval_minutes", sa.Integer(), server_default="60", nullable=False),
            sa.Column("next_run_at", sa.DateTime(), nullable=True),
            sa.Column("last_run_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("organization_id"),
        )
        op.create_index("ix_monitoring_schedules_organization_id", "monitoring_schedules", ["organization_id"])

    if not inspector.has_table("monitoring_runs"):
        op.create_table(
            "monitoring_runs",
            sa.Column("id", sa.String(), nullable=False),
            sa.Column("organization_id", sa.String(), nullable=False),
            sa.Column("trigger", sa.String(length=24), server_default="manual", nullable=False),
            sa.Column("status", sa.String(length=24), server_default="running", nullable=False),
            sa.Column("started_at", sa.DateTime(), nullable=False),
            sa.Column("finished_at", sa.DateTime(), nullable=True),
            sa.Column("findings_count", sa.Integer(), server_default="0", nullable=False),
            sa.Column("routed_count", sa.Integer(), server_default="0", nullable=False),
            sa.Column("unrouted_count", sa.Integer(), server_default="0", nullable=False),
            sa.Column("error", sa.Text(), server_default="", nullable=False),
            sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_monitoring_runs_organization_id", "monitoring_runs", ["organization_id"])

    if not inspector.has_table("stakeholder_routes"):
        op.create_table(
            "stakeholder_routes",
            sa.Column("id", sa.String(), nullable=False),
            sa.Column("organization_id", sa.String(), nullable=False),
            sa.Column("team_name", sa.String(length=160), nullable=False),
            sa.Column("recipient", sa.String(length=320), nullable=False),
            sa.Column("enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("organization_id", "team_name", "recipient", name="uq_stakeholder_route"),
        )
        op.create_index("ix_stakeholder_routes_organization_id", "stakeholder_routes", ["organization_id"])

    if not inspector.has_table("routed_notifications"):
        op.create_table(
            "routed_notifications",
            sa.Column("id", sa.String(), nullable=False),
            sa.Column("organization_id", sa.String(), nullable=False),
            sa.Column("finding_id", sa.String(), nullable=False),
            sa.Column("recipient", sa.String(length=320), nullable=False),
            sa.Column("monitoring_run_id", sa.String(), nullable=True),
            sa.Column("status", sa.String(length=24), server_default="Unread", nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
            sa.ForeignKeyConstraint(["finding_id"], ["findings.id"]),
            sa.ForeignKeyConstraint(["monitoring_run_id"], ["monitoring_runs.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("organization_id", "finding_id", "recipient", name="uq_routed_finding_recipient"),
        )
        op.create_index("ix_routed_notifications_organization_id", "routed_notifications", ["organization_id"])
        op.create_index("ix_routed_notifications_finding_id", "routed_notifications", ["finding_id"])


def downgrade() -> None:
    raise NotImplementedError("Monitoring history and routing data migrations are intentionally not destructive")
