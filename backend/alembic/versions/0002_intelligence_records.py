"""Add demo ownership flags and initiative intelligence records."""
from alembic import op
import sqlalchemy as sa

revision = "0002_intelligence_records"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns_by_table = {
        table: {column["name"] for column in inspector.get_columns(table)}
        for table in ("teams", "initiatives", "evidence")
        if inspector.has_table(table)
    }
    for table, columns in columns_by_table.items():
        if "is_demo" not in columns:
            op.add_column(table, sa.Column("is_demo", sa.Boolean(), nullable=False,
                                           server_default=sa.text("false")))

    if not inspector.has_table("initiative_dependencies"):
        op.create_table(
            "initiative_dependencies",
            sa.Column("id", sa.String(), nullable=False),
            sa.Column("organization_id", sa.String(), nullable=False),
            sa.Column("source_initiative_id", sa.String(), nullable=False),
            sa.Column("target_initiative_id", sa.String(), nullable=False),
            sa.Column("description", sa.Text(), server_default="", nullable=False),
            sa.Column("owner", sa.String(length=320), server_default="", nullable=False),
            sa.Column("status", sa.String(length=24), server_default="Proposed", nullable=False),
            sa.Column("due_date", sa.Date(), nullable=True),
            sa.Column("is_demo", sa.Boolean(), server_default=sa.text("false"), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
            sa.ForeignKeyConstraint(["source_initiative_id"], ["initiatives.id"]),
            sa.ForeignKeyConstraint(["target_initiative_id"], ["initiatives.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("organization_id", "source_initiative_id", "target_initiative_id",
                                name="uq_dependency_org_pair"),
        )
        op.create_index("ix_initiative_dependencies_organization_id", "initiative_dependencies", ["organization_id"])
        op.create_index("ix_initiative_dependencies_source_initiative_id", "initiative_dependencies", ["source_initiative_id"])
        op.create_index("ix_initiative_dependencies_target_initiative_id", "initiative_dependencies", ["target_initiative_id"])

    if not inspector.has_table("decision_records"):
        op.create_table(
            "decision_records",
            sa.Column("id", sa.String(), nullable=False),
            sa.Column("organization_id", sa.String(), nullable=False),
            sa.Column("initiative_id", sa.String(), nullable=True),
            sa.Column("evidence_id", sa.String(), nullable=True),
            sa.Column("title", sa.String(length=240), nullable=False),
            sa.Column("scope", sa.String(length=240), nullable=False),
            sa.Column("decision", sa.Text(), nullable=False),
            sa.Column("rationale", sa.Text(), server_default="", nullable=False),
            sa.Column("status", sa.String(length=24), server_default="Proposed", nullable=False),
            sa.Column("owner", sa.String(length=320), server_default="", nullable=False),
            sa.Column("is_demo", sa.Boolean(), server_default=sa.text("false"), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
            sa.ForeignKeyConstraint(["initiative_id"], ["initiatives.id"]),
            sa.ForeignKeyConstraint(["evidence_id"], ["evidence.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_decision_records_organization_id", "decision_records", ["organization_id"])
        op.create_index("ix_decision_records_initiative_id", "decision_records", ["initiative_id"])
        op.create_index("ix_decision_records_evidence_id", "decision_records", ["evidence_id"])
        op.create_index("ix_decision_records_scope", "decision_records", ["scope"])


def downgrade() -> None:
    raise NotImplementedError("Intelligence data migrations are intentionally not destructive")
