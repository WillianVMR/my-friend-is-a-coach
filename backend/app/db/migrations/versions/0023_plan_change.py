"""planned_session keeps its origin, its lock and its status; plan_change keeps the history.

Three columns of `planned_session` (spec 6 and 12; step 11 of stage 3):
`origin`, `engine` or `manual`; `locked`; and `status`, `planned`, `skipped` or
`deleted`. Each is not null with a default, so a session stored before is the
engine's, not locked and planned, which is what Generate stored.

One table, `plan_change`, the history of 12.2: one row for each change applied
to the newest plan of a week, with what it was asked (`commands`), every
touched session before and after, the validator's violations after it and the
token of the preview it was applied from. The table holds only the actor this
step writes, the athlete. It starts empty.

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0023"
down_revision: str | Sequence[str] | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CHECKS = {
    "origin": "origin in ('engine', 'manual')",
    "status": "status in ('planned', 'skipped', 'deleted')",
}


def _parent(table: str, column: str, parent: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column],
        [f"{parent}.id"],
        name=op.f(f"fk_{table}_{column}_{parent}"),
        ondelete="CASCADE",
    )


def upgrade() -> None:
    op.add_column(
        "planned_session",
        sa.Column("origin", sa.Text(), server_default="engine", nullable=False),
    )
    op.add_column(
        "planned_session",
        sa.Column("locked", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column(
        "planned_session",
        sa.Column("status", sa.Text(), server_default="planned", nullable=False),
    )
    for name, condition in _CHECKS.items():
        op.create_check_constraint(op.f(f"ck_planned_session_{name}"), "planned_session", condition)

    op.create_table(
        "plan_change",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("athlete_id", sa.Uuid(), nullable=False),
        sa.Column("plan_id", sa.Uuid(), nullable=False),
        sa.Column("made_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor", sa.Text(), nullable=False),
        sa.Column("commands", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("before", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("after", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("violations", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("token", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("actor in ('athlete')", name=op.f("ck_plan_change_actor")),
        sa.CheckConstraint("token ~ '^[0-9a-f]{64}$'", name=op.f("ck_plan_change_token")),
        _parent("plan_change", "athlete_id", "athlete"),
        _parent("plan_change", "plan_id", "plan"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_plan_change")),
    )
    op.create_index(
        "ix_plan_change_plan_id_made_at", "plan_change", ["plan_id", "made_at"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_plan_change_plan_id_made_at", table_name="plan_change")
    op.drop_table("plan_change")
    for name in _CHECKS:
        op.drop_constraint(op.f(f"ck_planned_session_{name}"), "planned_session", type_="check")
    for column in ("status", "locked", "origin"):
        op.drop_column("planned_session", column)
