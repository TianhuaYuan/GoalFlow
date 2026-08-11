"""baseline for the pre-Alembic Cortex schema"""

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None

from alembic import op
from core.database import Base
import models  # noqa: F401


def upgrade() -> None:
    Base.metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())
