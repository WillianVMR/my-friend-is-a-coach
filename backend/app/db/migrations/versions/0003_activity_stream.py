"""Add activity_stream; activities remember their streams; the last backfill.

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "activity_stream",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("activity_id", sa.Uuid(), nullable=False),
        sa.Column("channel", sa.Text(), nullable=False),
        sa.Column("sample_count", sa.Integer(), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["activity_id"],
            ["activity.id"],
            name=op.f("fk_activity_stream_activity_id_activity"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_activity_stream")),
        sa.UniqueConstraint(
            "activity_id", "channel", name="uq_activity_stream_activity_id_channel"
        ),
    )
    op.add_column(
        "activity", sa.Column("streams_fetched_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("activity", sa.Column("streams_error", sa.Text(), nullable=True))
    op.add_column(
        "sync_state",
        sa.Column("last_backfill", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("sync_state", "last_backfill")
    op.drop_column("activity", "streams_error")
    op.drop_column("activity", "streams_fetched_at")
    op.drop_table("activity_stream")
