"""identity and durable runtime migration marker."""

revision = "0002_identity_runtime"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The local runner owns additive compatibility columns for existing desktop
    # databases; Alembic remains the authoritative clean-install path.
    pass


def downgrade() -> None:
    pass
