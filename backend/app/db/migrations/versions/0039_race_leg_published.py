"""race_leg_published keeps what a publish sent of each leg of a race day.

Step B2 of stage 5, part 2 (spec 6, 10.6, 14.2). One row a leg of a goal: the event's
id at Intervals.icu, the `external_id`, the day, the sport, the event's and the
workout's names as sent, the hash of what was sent, and when. It holds what was sent,
never the race day's numbers, which are worked out when read. `goal_id` is no foreign
key: a goal deleted after its legs were sent leaves its rows, which carry what the
removal of their events needs. The table starts empty.

Revision ID: 0039
Revises: 0038
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0039"
down_revision: str | Sequence[str] | None = "0038"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "race_leg_published",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("athlete_id", sa.Uuid(), nullable=False),
        sa.Column("goal_id", sa.Uuid(), nullable=False),
        sa.Column("leg", sa.SmallInteger(), nullable=False),
        sa.Column("remote_event_id", sa.BigInteger(), nullable=False),
        sa.Column("external_id", sa.Text(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("sport", sa.Text(), nullable=False),
        sa.Column("event_name", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("published_hash", sa.Text(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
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
        sa.CheckConstraint("leg >= 1", name=op.f("ck_race_leg_published_leg")),
        sa.CheckConstraint(
            "sport in ('bike', 'run', 'swim')", name=op.f("ck_race_leg_published_sport")
        ),
        sa.ForeignKeyConstraint(
            ["athlete_id"],
            ["athlete.id"],
            name=op.f("fk_race_leg_published_athlete_id_athlete"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_race_leg_published")),
        sa.UniqueConstraint("goal_id", "leg", name="uq_race_leg_published_goal_id_leg"),
    )
    op.create_index(
        "ix_race_leg_published_athlete_id", "race_leg_published", ["athlete_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_race_leg_published_athlete_id", table_name="race_leg_published")
    op.drop_table("race_leg_published")
