"""A pool swim's laps: table activity_lap; an activity remembers its laps and its pool.

Step A3 of stage 5 (spec 6, 7.1, 7.2). `activity_lap` holds the intervals
Intervals.icu draws in a pool swim, its sets and its rests, as given, one row per
interval in the swim's order. `activity.laps_fetched_at` and `activity.laps_error`
say, as the streams' columns do, whether they were read or refused; every activity
starts with both empty, and the pass reads only pool swims.

`activity.pool_length_m` is filled from the payload each activity was stored with,
where it holds `pool_length` as a JSON number, as it was sent: the sync stores the
same number from the same payload, so the next sync has nothing to change.
Anything else there, text or nothing, leaves the column empty.

Revision ID: 0038
Revises: 0036
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0038"
down_revision: str | Sequence[str] | None = "0036"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "activity_lap",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("activity_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("distance_m", sa.Double(), nullable=True),
        sa.Column("moving_seconds", sa.Double(), nullable=True),
        sa.Column("elapsed_seconds", sa.Double(), nullable=True),
        sa.Column("first_sample", sa.Integer(), nullable=True),
        sa.Column("last_sample", sa.Integer(), nullable=True),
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
        sa.CheckConstraint(
            "kind in ('work', 'recovery', 'other')", name=op.f("ck_activity_lap_kind")
        ),
        sa.CheckConstraint("position >= 0", name=op.f("ck_activity_lap_position")),
        sa.ForeignKeyConstraint(
            ["activity_id"],
            ["activity.id"],
            name=op.f("fk_activity_lap_activity_id_activity"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_activity_lap")),
        sa.UniqueConstraint("activity_id", "position", name="uq_activity_lap_activity_id_position"),
    )
    op.add_column(
        "activity", sa.Column("laps_fetched_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("activity", sa.Column("laps_error", sa.Text(), nullable=True))
    op.add_column("activity", sa.Column("pool_length_m", sa.Double(), nullable=True))
    op.execute(
        "update activity set pool_length_m = (raw->>'pool_length')::double precision "
        "where jsonb_typeof(raw->'pool_length') = 'number'"
    )


def downgrade() -> None:
    op.drop_column("activity", "pool_length_m")
    op.drop_column("activity", "laps_error")
    op.drop_column("activity", "laps_fetched_at")
    op.drop_table("activity_lap")
