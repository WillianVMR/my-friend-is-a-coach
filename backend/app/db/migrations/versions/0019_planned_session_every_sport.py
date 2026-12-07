"""planned_session takes the run and the swim.

Two checks widen, keeping their names: the sport is the bike, the run or the
swim, and the environment any the methodology's schema knows (`ENVIRONMENTS` of
`app/methodology/schema.py`): the trainer and outdoors, the treadmill, the pool
and open water. Generate plans the sports of the athlete's profile from here on
(step 10 of stage 3). No row changes.

The downgrade puts the checks of 0014 back, which the database refuses while a
stored session is a run or a swim, or in another environment: a stored plan is
never changed or deleted, so it is not removed to make room.

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-07
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0019"
down_revision: str | Sequence[str] | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


WIDE = {
    "sport": "sport in ('bike', 'run', 'swim')",
    "environment": "environment in ('trainer', 'outdoor', 'treadmill', 'pool', 'open_water')",
}

NARROW = {
    "sport": "sport in ('bike')",
    "environment": "environment in ('trainer', 'outdoor')",
}


def _replace(checks: dict[str, str]) -> None:
    for name, condition in checks.items():
        op.drop_constraint(op.f(f"ck_planned_session_{name}"), "planned_session", type_="check")
        op.create_check_constraint(op.f(f"ck_planned_session_{name}"), "planned_session", condition)


def upgrade() -> None:
    _replace(WIDE)


def downgrade() -> None:
    _replace(NARROW)
