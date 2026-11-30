"""Add daily_load: the athlete's load, fitness, fatigue and form per day and sport.

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "daily_load",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("athlete_id", sa.Uuid(), nullable=False),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("sport", sa.Text(), nullable=False),
        sa.Column("load", sa.Double(), nullable=False),
        sa.Column("fitness_load", sa.Double(), nullable=False),
        sa.Column("fitness", sa.Double(), nullable=False),
        sa.Column("fatigue", sa.Double(), nullable=False),
        sa.Column("form", sa.Double(), nullable=False),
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
            ["athlete_id"],
            ["athlete.id"],
            name=op.f("fk_daily_load_athlete_id_athlete"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_daily_load")),
        sa.UniqueConstraint(
            "athlete_id", "local_date", "sport", name="uq_daily_load_athlete_id_local_date_sport"
        ),
    )


def downgrade() -> None:
    op.drop_table("daily_load")
