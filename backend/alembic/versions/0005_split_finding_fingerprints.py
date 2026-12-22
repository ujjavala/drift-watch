"""Separate stable finding identity from material evidence state."""
from alembic import op
import sqlalchemy as sa

revision = "0005_split_finding_fingerprints"
down_revision = "0004_dismissal_feedback"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("findings"):
        return

    columns = {column["name"] for column in inspector.get_columns("findings")}
    if "identity_fingerprint" not in columns:
        op.add_column("findings", sa.Column("identity_fingerprint", sa.String(length=64), nullable=True))
    if "evidence_state_hash" not in columns:
        op.add_column("findings", sa.Column("evidence_state_hash", sa.String(length=64), nullable=True))


def downgrade() -> None:
    raise NotImplementedError("Finding identity and evidence-state history is retained")
