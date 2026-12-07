"""planning_setting keeps the athlete's brick days.

One column, `bricks`: a JSON object of weekday to the kind of brick the athlete
picked for it (`bike_run`, `swim_bike`, `swim_run`, `swim_bike_run`), empty when
they picked none, which is how it starts (spec 3.4; the brick step of stage 3).
The table holds that it is an object; which days and kinds can go together is
the rules' (`app.athlete.preferences.check`). No row changes: a row saved before
holds no brick.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0020"
down_revision: str | Sequence[str] | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "planning_setting",
        sa.Column(
            "bricks",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        op.f("ck_planning_setting_bricks"),
        "planning_setting",
        "jsonb_typeof(bricks) = 'object'",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_planning_setting_bricks"), "planning_setting", type_="check")
    op.drop_column("planning_setting", "bricks")
