"""Add activity_flag: the stretches of a recording that a stream check flagged.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | Sequence[str] | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "activity_flag",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("activity_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("start_seconds", sa.Double(), nullable=False),
        sa.Column("end_seconds", sa.Double(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind in ('power_spike', 'hr_dropout', 'gap')", name=op.f("ck_activity_flag_kind")
        ),
        sa.CheckConstraint("end_seconds >= start_seconds", name=op.f("ck_activity_flag_span")),
        sa.ForeignKeyConstraint(
            ["activity_id"],
            ["activity.id"],
            name=op.f("fk_activity_flag_activity_id_activity"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_activity_flag")),
        sa.UniqueConstraint(
            "activity_id",
            "kind",
            "start_seconds",
            name="uq_activity_flag_activity_id_kind_start_seconds",
        ),
    )


def downgrade() -> None:
    op.drop_table("activity_flag")
