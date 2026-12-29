"""A check-in keeps what the athlete took during the workout and how their gut felt.

Step F2 (spec 6, 10.7 and 16). Both columns start empty and only the athlete's own answer
fills them (`app.athlete.check_in`). A row may hold these alone. The version of the code
before this one does not name them, so it still runs on the new schema (spec 5.4); it reads
a row that holds these alone as an answer with nothing in it.

The downgrade drops both, with what was logged in them: it cannot be worked out again. Before
that it deletes every row with neither an effort nor a feel, one of what was taken alone,
because the code of version 0048 reads any row as an answer given.

Revision ID: 0049
Revises: 0048
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0049"
down_revision: str | Sequence[str] | None = "0048"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("activity_check_in", sa.Column("carbs_g", sa.SmallInteger(), nullable=True))
    op.add_column("activity_check_in", sa.Column("gut", sa.SmallInteger(), nullable=True))
    op.create_check_constraint(
        op.f("ck_activity_check_in_carbs_g"),
        "activity_check_in",
        "carbs_g is null or carbs_g between 0 and 2000",
    )
    op.create_check_constraint(
        op.f("ck_activity_check_in_gut"),
        "activity_check_in",
        "gut is null or gut between 0 and 10",
    )


def downgrade() -> None:
    op.execute("delete from activity_check_in where effort is null and feel is null")
    # Each takes its check with it.
    op.drop_column("activity_check_in", "gut")
    op.drop_column("activity_check_in", "carbs_g")
