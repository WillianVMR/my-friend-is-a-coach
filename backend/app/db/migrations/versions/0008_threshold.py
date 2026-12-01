"""Add threshold: the values the athlete confirmed, each holding from a day.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "threshold",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("athlete_id", sa.Uuid(), nullable=False),
        sa.Column("sport", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("value", sa.Double(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind in ('ftp', 'threshold_pace', 'css', 'lthr', 'max_hr')",
            name=op.f("ck_threshold_kind"),
        ),
        sa.CheckConstraint(
            "source in ('manual', 'imported', 'estimated')", name=op.f("ck_threshold_source")
        ),
        sa.CheckConstraint("sport in ('bike', 'run', 'swim')", name=op.f("ck_threshold_sport")),
        sa.CheckConstraint("value > 0", name=op.f("ck_threshold_value")),
        sa.ForeignKeyConstraint(
            ["athlete_id"],
            ["athlete.id"],
            name=op.f("fk_threshold_athlete_id_athlete"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_threshold")),
    )
    op.create_index(
        "ix_threshold_athlete_id_sport_kind_valid_from",
        "threshold",
        ["athlete_id", "sport", "kind", "valid_from"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_threshold_athlete_id_sport_kind_valid_from", table_name="threshold")
    op.drop_table("threshold")
