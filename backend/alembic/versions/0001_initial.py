"""Initial tenant-scoped DriftWatch schema."""
from alembic import op
from main import Base

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    Base.metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    # The initial migration may contain customer data; dropping its tables is never a safe rollback.
    raise NotImplementedError("Initial schema downgrade is intentionally disabled to protect customer data")
