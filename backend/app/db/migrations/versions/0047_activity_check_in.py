"""An activity keeps the athlete's check-in: how hard it was, how it felt, and why.

Pull request 1 of the check-in (spec 4.1, 6 and 16). The table starts empty and only the
athlete's own answer fills it (`app.athlete.check_in`). Nothing else reads it: no load, no
plan, no rule and no tool of the coach. The version of the code before this one does not name
it, so it still runs on the new schema (spec 5.4).

The downgrade drops the table, and every answer with it: they cannot be worked out again.

Revision ID: 0047
Revises: 0046
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0047"
down_revision: str | Sequence[str] | None = "0046"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "activity_check_in",
        sa.Column("activity_id", sa.Uuid(), nullable=False),
        sa.Column("effort", sa.SmallInteger(), nullable=True),
        sa.Column("feel", sa.Text(), nullable=True),
        sa.Column(
            "reasons",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "effort is null or effort between 1 and 10",
            name=op.f("ck_activity_check_in_effort"),
        ),
        sa.CheckConstraint(
            "feel is null or feel in ('strong', 'good', 'normal', 'poor', 'weak')",
            name=op.f("ck_activity_check_in_feel"),
        ),
        sa.CheckConstraint(
            "reasons <@ array['too_hard', 'tired', 'slept_badly', 'ill', 'short_of_food', "
            "'heat', 'no_time', 'pain', 'equipment']::text[]",
            name=op.f("ck_activity_check_in_reasons"),
        ),
        sa.ForeignKeyConstraint(
            ["activity_id"],
            ["activity.id"],
            name=op.f("fk_activity_check_in_activity_id_activity"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("activity_id", name=op.f("pk_activity_check_in")),
    )


def downgrade() -> None:
    op.drop_table("activity_check_in")
