"""goal keeps a triathlon's format and legs; planning_setting has room for the athlete's split.

On `goal` (spec 3.2 and 6; step 15 of stage 3): `format`, one of `sprint`,
`olympic`, `half`, `full` and `custom`, and `swim_m`, `bike_m` and `run_m`,
the three legs in whole metres, each above 0. The table holds that a row has a
format exactly when its discipline is triathlon, and that its three legs are
all set when it has a format and all null when it has none. A row whose
discipline is null (a marker or a base, which the application does not write
yet) has neither. On `planning_setting`: `split`, a JSON object or null, for
the athlete's own split by sport, which a later piece of the step writes. No
row changes: every stored event is a cycling one, with no format and no legs.

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0026"
down_revision: str | Sequence[str] | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Written out as they stood on 2026-12-08: a migration does not follow the models.
_LEGS = ("swim_m", "bike_m", "run_m")
_GOAL_CHECKS = {
    "format": "format in ('sprint', 'olympic', 'half', 'full', 'custom')",
    **{leg: f"{leg} > 0" for leg in _LEGS},
    "triathlon_format": "(format is not null) = (discipline is not distinct from 'triathlon')",
    "legs": " and ".join(f"(format is null) = ({leg} is null)" for leg in _LEGS),
}


def upgrade() -> None:
    op.add_column("goal", sa.Column("format", sa.Text(), nullable=True))
    for leg in _LEGS:
        op.add_column("goal", sa.Column(leg, sa.Integer(), nullable=True))
    for name, condition in _GOAL_CHECKS.items():
        op.create_check_constraint(op.f(f"ck_goal_{name}"), "goal", condition)
    op.add_column(
        "planning_setting",
        sa.Column("split", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.create_check_constraint(
        op.f("ck_planning_setting_split"),
        "planning_setting",
        "split is null or jsonb_typeof(split) = 'object'",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_planning_setting_split"), "planning_setting", type_="check")
    op.drop_column("planning_setting", "split")
    for name in reversed(list(_GOAL_CHECKS)):
        op.drop_constraint(op.f(f"ck_goal_{name}"), "goal", type_="check")
    for leg in reversed(_LEGS):
        op.drop_column("goal", leg)
    op.drop_column("goal", "format")
