"""planned_session keeps a brick leg's place.

One column, `brick_leg`: a session's place among the legs of its day's brick,
from 1, or null for a session that is no leg (the brick step of stage 3). The
table holds that it is null or from 1 to 3; whether the legs of a day make a
brick is the validator's (`S-BRICK`). Generate writes it with the row, and it
is not one of the publisher's five columns. No row changes: a session stored
before is no leg.

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: str | Sequence[str] | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("planned_session", sa.Column("brick_leg", sa.SmallInteger(), nullable=True))
    op.create_check_constraint(
        op.f("ck_planned_session_brick_leg"),
        "planned_session",
        "brick_leg is null or brick_leg between 1 and 3",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_planned_session_brick_leg"), "planned_session", type_="check")
    op.drop_column("planned_session", "brick_leg")
