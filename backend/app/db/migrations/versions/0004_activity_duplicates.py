"""Activities say which group of copies they belong to and whether they count.

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("activity", sa.Column("dedup_group_id", sa.Uuid(), nullable=True))
    # Every activity already stored counts until the next reconciliation says otherwise.
    op.add_column(
        "activity",
        sa.Column("is_canonical", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("activity", "is_canonical")
    op.drop_column("activity", "dedup_group_id")
