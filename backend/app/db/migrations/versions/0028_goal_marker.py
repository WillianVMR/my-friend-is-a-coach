"""goal keeps a marker goal: the threshold it raises, a target, the block's length.

On `goal` (spec 3.2 and 6; step 16 of stage 3, part 1): `marker`, one of
`ftp`, `threshold_pace` and `css`; `target_value`, a number above 0 in the
threshold's own unit (watts, seconds per kilometre, seconds per 100 m), stored
as a threshold's value is; and `focus_weeks`, a small whole number. The table
holds that a row has a marker exactly when its type is `marker`, that a marker
goal has a day (`event_date`, the day that names its test week) and a block of
6 to 8 weeks, and that no other type has a block length or a target value. No
row changes: the columns are added empty, and every stored goal is an event.

The downgrade is refused by the database while a marker goal is stored: it
first asks the table to hold that no row is a marker, which it cannot, so no
goal is removed to make room.

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028"
down_revision: str | Sequence[str] | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Written out as they stood on 2026-12-09: a migration does not follow the models.
_GOAL_CHECKS = {
    "marker": "marker in ('ftp', 'threshold_pace', 'css')",
    "marker_type": "(marker is not null) = (type = 'marker')",
    "marker_goal": (
        "type <> 'marker' or (event_date is not null and focus_weeks is not null "
        "and focus_weeks between 6 and 8)"
    ),
    "focus_weeks": "focus_weeks is null or type = 'marker'",
    "target_value": "target_value is null or (type = 'marker' and target_value > 0)",
}

# Asked for a moment by the downgrade, which the database refuses while a marker is stored.
_NO_MARKER = "no_marker"


def upgrade() -> None:
    op.add_column("goal", sa.Column("marker", sa.Text(), nullable=True))
    op.add_column("goal", sa.Column("target_value", sa.Double(), nullable=True))
    op.add_column("goal", sa.Column("focus_weeks", sa.SmallInteger(), nullable=True))
    for name, condition in _GOAL_CHECKS.items():
        op.create_check_constraint(op.f(f"ck_goal_{name}"), "goal", condition)


def downgrade() -> None:
    op.create_check_constraint(op.f(f"ck_goal_{_NO_MARKER}"), "goal", "type <> 'marker'")
    op.drop_constraint(op.f(f"ck_goal_{_NO_MARKER}"), "goal", type_="check")
    for name in reversed(list(_GOAL_CHECKS)):
        op.drop_constraint(op.f(f"ck_goal_{name}"), "goal", type_="check")
    op.drop_column("goal", "focus_weeks")
    op.drop_column("goal", "target_value")
    op.drop_column("goal", "marker")
