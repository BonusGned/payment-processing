"""outbox composite index on (status, created_at)

Revision ID: 002
Revises: 001
Create Date: 2026-04-21
"""

from collections.abc import Sequence

from alembic import op

revision: str = "002"
down_revision: str | None = "001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index("ix_outbox_status", table_name="outbox")
    op.create_index(
        "ix_outbox_status_created_at",
        "outbox",
        ["status", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_outbox_status_created_at", table_name="outbox")
    op.create_index("ix_outbox_status", "outbox", ["status"])
