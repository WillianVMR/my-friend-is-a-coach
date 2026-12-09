"""goal keeps how many lighter days a B event has before it.

On `goal` (spec 3.2 and 6; step 15 of stage 3, part 2): `light_days`, a small
whole number or null. The table holds that a row has one only when its
priority is B, and then from 3 to 5. A B event stored before this column came
keeps null, which the application reads as the default number of lighter
days. No row changes: the column is added empty.

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0027"
down_revision: str | Sequence[str] | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Written out as it stood on 2026-12-09: a migration does not follow the models.
_LIGHT_DAYS_CHECK = "light_days is null or (priority = 'B' and light_days between 3 and 5)"


def upgrade() -> None:
    op.add_column("goal", sa.Column("light_days", sa.SmallInteger(), nullable=True))
    op.create_check_constraint(op.f("ck_goal_light_days"), "goal", _LIGHT_DAYS_CHECK)


def downgrade() -> None:
    op.drop_constraint(op.f("ck_goal_light_days"), "goal", type_="check")
    op.drop_column("goal", "light_days")
