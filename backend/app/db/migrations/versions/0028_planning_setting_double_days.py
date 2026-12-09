"""planning_setting keeps the athlete's double threshold days.

One column, `double_days`: a JSON array of the weekdays the athlete named for
double threshold days, in weekday order and each once, empty when they named
none, which is how it starts (spec 3.4; double-threshold days, stage 3). The
table holds that it is an array; which days go with the others is the rules'
(`app.athlete.preferences.check`). No row changes: a row saved before holds no
double threshold day.

It revises 0026 because another lane holds 0027 in a branch not merged yet;
whichever of the two merges second is to point at the other.

Revision ID: 0028
Revises: 0026
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0028"
down_revision: str | Sequence[str] | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "planning_setting",
        sa.Column(
            "double_days",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        op.f("ck_planning_setting_double_days"),
        "planning_setting",
        "jsonb_typeof(double_days) = 'array'",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_planning_setting_double_days"), "planning_setting", type_="check")
    op.drop_column("planning_setting", "double_days")
