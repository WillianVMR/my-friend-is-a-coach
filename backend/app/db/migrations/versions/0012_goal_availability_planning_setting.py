"""Add goal, availability_window, availability_override and planning_setting.

What the athlete trains for, when they can train, and their limits and
preferences for planning (spec 3). The four tables start empty: nothing is
filled in and no existing table changes.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0012"
down_revision: str | Sequence[str] | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

WEEKDAYS = "('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')"


def _timestamps() -> list[sa.Column[object]]:
    return [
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
    ]


def _owner(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["athlete_id"],
        ["athlete.id"],
        name=op.f(f"fk_{table}_athlete_id_athlete"),
        ondelete="CASCADE",
    )


def upgrade() -> None:
    op.create_table(
        "goal",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("athlete_id", sa.Uuid(), nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("discipline", sa.Text(), nullable=True),
        sa.Column("sports", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("event_date", sa.Date(), nullable=True),
        sa.Column("distance_m", sa.Integer(), nullable=True),
        sa.Column("duration_s", sa.Integer(), nullable=True),
        sa.Column("target_s", sa.Integer(), nullable=True),
        sa.Column("priority", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        *_timestamps(),
        sa.CheckConstraint("type in ('event', 'marker', 'base')", name=op.f("ck_goal_type")),
        sa.CheckConstraint(
            "discipline in ('triathlon', 'cycling', 'running', 'swimming')",
            name=op.f("ck_goal_discipline"),
        ),
        sa.CheckConstraint("distance_m > 0", name=op.f("ck_goal_distance_m")),
        sa.CheckConstraint("duration_s > 0", name=op.f("ck_goal_duration_s")),
        sa.CheckConstraint("target_s > 0", name=op.f("ck_goal_target_s")),
        sa.CheckConstraint("priority in ('A', 'B', 'C')", name=op.f("ck_goal_priority")),
        sa.CheckConstraint("status in ('active', 'set_aside')", name=op.f("ck_goal_status")),
        sa.CheckConstraint(
            "type <> 'event' or (event_date is not null and priority is not null "
            "and discipline is not null and (distance_m is not null or duration_s is not null))",
            name=op.f("ck_goal_event"),
        ),
        _owner("goal"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_goal")),
    )
    op.create_index("ix_goal_athlete_id_status", "goal", ["athlete_id", "status"], unique=False)

    op.create_table(
        "availability_window",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("athlete_id", sa.Uuid(), nullable=False),
        sa.Column("weekday", sa.Text(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("sports", postgresql.ARRAY(sa.Text()), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(f"weekday in {WEEKDAYS}", name=op.f("ck_availability_window_weekday")),
        sa.CheckConstraint("end_time > start_time", name=op.f("ck_availability_window_span")),
        _owner("availability_window"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_availability_window")),
        sa.UniqueConstraint(
            "athlete_id",
            "weekday",
            "start_time",
            name="uq_availability_window_athlete_id_weekday_start_time",
        ),
    )

    op.create_table(
        "availability_override",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("athlete_id", sa.Uuid(), nullable=False),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("windows", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        *_timestamps(),
        _owner("availability_override"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_availability_override")),
        sa.UniqueConstraint(
            "athlete_id", "local_date", name="uq_availability_override_athlete_id_local_date"
        ),
    )

    op.create_table(
        "planning_setting",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("athlete_id", sa.Uuid(), nullable=False),
        sa.Column(
            "max_sessions_per_day", sa.Integer(), server_default=sa.text("2"), nullable=False
        ),
        sa.Column("weekly_minutes_max", sa.Integer(), nullable=True),
        sa.Column("long_ride_day", sa.Text(), nullable=True),
        sa.Column("rest_day", sa.Text(), nullable=True),
        sa.Column("easy_rides", sa.Text(), server_default="trainer", nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "max_sessions_per_day in (1, 2)", name=op.f("ck_planning_setting_max_sessions_per_day")
        ),
        sa.CheckConstraint(
            "weekly_minutes_max > 0", name=op.f("ck_planning_setting_weekly_minutes_max")
        ),
        sa.CheckConstraint(
            f"long_ride_day in {WEEKDAYS}", name=op.f("ck_planning_setting_long_ride_day")
        ),
        sa.CheckConstraint(f"rest_day in {WEEKDAYS}", name=op.f("ck_planning_setting_rest_day")),
        sa.CheckConstraint(
            "long_ride_day is null or rest_day is null or long_ride_day <> rest_day",
            name=op.f("ck_planning_setting_long_ride_not_rest"),
        ),
        sa.CheckConstraint(
            "easy_rides in ('trainer', 'outdoor')", name=op.f("ck_planning_setting_easy_rides")
        ),
        _owner("planning_setting"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_planning_setting")),
        sa.UniqueConstraint("athlete_id", name=op.f("uq_planning_setting_athlete_id")),
    )


def downgrade() -> None:
    op.drop_table("planning_setting")
    op.drop_table("availability_override")
    op.drop_table("availability_window")
    op.drop_index("ix_goal_athlete_id_status", table_name="goal")
    op.drop_table("goal")
