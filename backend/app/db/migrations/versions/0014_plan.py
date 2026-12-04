"""Add plan, plan_phase, plan_week and planned_session.

A plan made by Generate, its outline's phases and weeks, and the sessions of the
week it generated (spec 6 and 10; step 11 of stage 2). The four tables start
empty: nothing is filled in and no existing table changes.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0014"
down_revision: str | Sequence[str] | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PHASES = "('base', 'build', 'peak', 'taper')"


def _a_monday(column: str) -> str:
    return f"extract(isodow from {column}) = 1"


def _finite_from_zero(column: str) -> str:
    # PostgreSQL counts NaN above every number: "from zero" alone lets it through.
    return f"{column} >= 0 and {column} < 'infinity'::float8"


def _created_at() -> sa.Column[object]:
    return sa.Column(
        "created_at",
        sa.DateTime(timezone=True),
        server_default=sa.text("now()"),
        nullable=False,
    )


def _parent(table: str, column: str, parent: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column],
        [f"{parent}.id"],
        name=op.f(f"fk_{table}_{column}_{parent}"),
        ondelete="CASCADE",
    )


def upgrade() -> None:
    op.create_table(
        "plan",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("athlete_id", sa.Uuid(), nullable=False),
        sa.Column("made_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("week_start", sa.Date(), nullable=False),
        sa.Column("methodology_id", sa.Text(), nullable=False),
        sa.Column("methodology_hash", sa.Text(), nullable=False),
        sa.Column("parameters", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        _created_at(),
        sa.CheckConstraint(_a_monday("week_start"), name=op.f("ck_plan_week_start")),
        sa.CheckConstraint(
            "methodology_hash ~ '^[0-9a-f]{64}$'", name=op.f("ck_plan_methodology_hash")
        ),
        _parent("plan", "athlete_id", "athlete"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_plan")),
    )
    op.create_index(
        "ix_plan_athlete_id_made_at", "plan", ["athlete_id", "made_at", "id"], unique=False
    )
    op.create_index(
        "ix_plan_athlete_id_week_start", "plan", ["athlete_id", "week_start"], unique=False
    )

    op.create_table(
        "plan_phase",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("plan_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("first_day", sa.Date(), nullable=False),
        sa.Column("last_day", sa.Date(), nullable=False),
        sa.Column("no_week_case", sa.Text(), nullable=True),
        sa.Column("no_week_broken", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        _created_at(),
        sa.CheckConstraint(f"name in {PHASES}", name=op.f("ck_plan_phase_name")),
        sa.CheckConstraint("last_day >= first_day", name=op.f("ck_plan_phase_span")),
        sa.CheckConstraint(
            "no_week_case is not null or no_week_broken is null",
            name=op.f("ck_plan_phase_no_week_broken"),
        ),
        _parent("plan_phase", "plan_id", "plan"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_plan_phase")),
        sa.UniqueConstraint("plan_id", "first_day", name="uq_plan_phase_plan_id_first_day"),
    )

    op.create_table(
        "plan_week",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("plan_id", sa.Uuid(), nullable=False),
        sa.Column("week_start", sa.Date(), nullable=False),
        sa.Column("phase", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("planned_days", sa.Integer(), nullable=False),
        sa.Column("target_load", sa.Double(), nullable=False),
        sa.Column("set_by", sa.Text(), nullable=False),
        sa.Column("limited_by", sa.Text(), nullable=True),
        sa.Column("above_target", sa.Boolean(), nullable=True),
        _created_at(),
        sa.CheckConstraint(_a_monday("week_start"), name=op.f("ck_plan_week_week_start")),
        sa.CheckConstraint(f"phase in {PHASES}", name=op.f("ck_plan_week_phase")),
        sa.CheckConstraint(
            "kind in ('build', 'recovery', 'taper')", name=op.f("ck_plan_week_kind")
        ),
        sa.CheckConstraint("planned_days between 0 and 7", name=op.f("ck_plan_week_planned_days")),
        sa.CheckConstraint(_finite_from_zero("target_load"), name=op.f("ck_plan_week_target_load")),
        sa.CheckConstraint(
            "set_by in ('progression', 'ramp', 'ceiling')", name=op.f("ck_plan_week_set_by")
        ),
        sa.CheckConstraint(
            "limited_by in ('target', 'hours', 'windows', 'distribution', 'ramp')",
            name=op.f("ck_plan_week_limited_by"),
        ),
        sa.CheckConstraint(
            "(limited_by is null) = (above_target is null)",
            name=op.f("ck_plan_week_limited_by_with_above_target"),
        ),
        _parent("plan_week", "plan_id", "plan"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_plan_week")),
        sa.UniqueConstraint("plan_id", "week_start", name="uq_plan_week_plan_id_week_start"),
    )

    op.create_table(
        "planned_session",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("plan_week_id", sa.Uuid(), nullable=False),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("sport", sa.Text(), nullable=False),
        sa.Column("environment", sa.Text(), nullable=False),
        sa.Column("template_id", sa.Text(), nullable=False),
        sa.Column("level", sa.Integer(), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("is_key", sa.Boolean(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("steps", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("seconds", sa.Integer(), nullable=False),
        sa.Column("planned_load", sa.Double(), nullable=False),
        sa.Column("time_in_zones", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        _created_at(),
        sa.CheckConstraint("sport in ('bike')", name=op.f("ck_planned_session_sport")),
        sa.CheckConstraint(
            "environment in ('trainer', 'outdoor')", name=op.f("ck_planned_session_environment")
        ),
        sa.CheckConstraint("level >= 0", name=op.f("ck_planned_session_level")),
        sa.CheckConstraint(
            "reason in ('key', 'long', 'fill')", name=op.f("ck_planned_session_reason")
        ),
        sa.CheckConstraint("is_key = (reason = 'key')", name=op.f("ck_planned_session_key_reason")),
        sa.CheckConstraint(
            "category in ('low', 'moderate', 'high')", name=op.f("ck_planned_session_category")
        ),
        sa.CheckConstraint("seconds > 0", name=op.f("ck_planned_session_seconds")),
        sa.CheckConstraint(
            _finite_from_zero("planned_load"), name=op.f("ck_planned_session_planned_load")
        ),
        _parent("planned_session", "plan_week_id", "plan_week"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_planned_session")),
    )
    op.create_index(
        "ix_planned_session_plan_week_id", "planned_session", ["plan_week_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_planned_session_plan_week_id", table_name="planned_session")
    op.drop_table("planned_session")
    op.drop_table("plan_week")
    op.drop_table("plan_phase")
    op.drop_index("ix_plan_athlete_id_week_start", table_name="plan")
    op.drop_index("ix_plan_athlete_id_made_at", table_name="plan")
    op.drop_table("plan")
