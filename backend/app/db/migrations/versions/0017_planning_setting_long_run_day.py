"""planning_setting keeps the day of the long run.

One nullable column, `long_run_day`: a weekday, or null when the athlete has no
preference, which is how it starts (spec 3.4; step 8 of stage 3). The table holds
that it is a weekday and that it is neither the rest day nor the long ride's day.
No row changes: a row saved before holds no day for the long run.

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | Sequence[str] | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


WEEKDAYS = "('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')"

CHECKS = {
    "long_run_day": f"long_run_day in {WEEKDAYS}",
    "long_run_not_rest": "long_run_day is null or rest_day is null or long_run_day <> rest_day",
    "long_run_not_long_ride": (
        "long_run_day is null or long_ride_day is null or long_run_day <> long_ride_day"
    ),
}


def upgrade() -> None:
    op.add_column("planning_setting", sa.Column("long_run_day", sa.Text(), nullable=True))
    for name, condition in CHECKS.items():
        op.create_check_constraint(
            op.f(f"ck_planning_setting_{name}"), "planning_setting", condition
        )


def downgrade() -> None:
    for name in reversed(CHECKS):
        op.drop_constraint(op.f(f"ck_planning_setting_{name}"), "planning_setting", type_="check")
    op.drop_column("planning_setting", "long_run_day")
