"""plan_week takes a target set in the week's brief.

One check widens, keeping its name: a week's target is set by the progression,
the ramp, the ceiling or its brief (the week brief, decided by the athlete on
2026-12-08). No row changes.

The downgrade puts the check of 0014 back, which the database refuses while a
stored week's target was set in its brief: a stored plan is never changed or
deleted, so it is not removed to make room.

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-08
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0024"
down_revision: str | Sequence[str] | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


WIDE = "set_by in ('progression', 'ramp', 'ceiling', 'brief')"

NARROW = "set_by in ('progression', 'ramp', 'ceiling')"


def _replace(condition: str) -> None:
    op.drop_constraint(op.f("ck_plan_week_set_by"), "plan_week", type_="check")
    op.create_check_constraint(op.f("ck_plan_week_set_by"), "plan_week", condition)


def upgrade() -> None:
    _replace(WIDE)


def downgrade() -> None:
    _replace(NARROW)
