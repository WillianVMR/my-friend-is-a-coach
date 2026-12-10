"""plan_phase keeps a marker goal's focus.

One column, `focus` (spec 6, 10.2; step 16 of stage 3, part 2): the sport of a
marker goal's focus block on the phase that holds it, `bike`, `run` or `swim`,
or null. The table holds that it is null or one of the three, and that only a
`base` phase has one. Generate writes it with the row. No row changes: a phase
stored before has no focus.

The downgrade drops the checks and the column; a focus stored is lost with it,
and nothing is refused, since nothing else depends on it.

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0031"
down_revision: str | Sequence[str] | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Written out as they stood on 2026-12-10: a migration does not follow the models.
_PLAN_PHASE_CHECKS = {
    "focus": "focus is null or focus in ('bike', 'run', 'swim')",
    "focus_base": "focus is null or name = 'base'",
}


def upgrade() -> None:
    op.add_column("plan_phase", sa.Column("focus", sa.Text(), nullable=True))
    for name, condition in _PLAN_PHASE_CHECKS.items():
        op.create_check_constraint(op.f(f"ck_plan_phase_{name}"), "plan_phase", condition)


def downgrade() -> None:
    for name in reversed(list(_PLAN_PHASE_CHECKS)):
        op.drop_constraint(op.f(f"ck_plan_phase_{name}"), "plan_phase", type_="check")
    op.drop_column("plan_phase", "focus")
