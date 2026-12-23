"""activity says where it came from: Intervals.icu, or a file the athlete uploaded.

Step G4 of the Garmin connection (spec 6). `origin` is `intervals` or `file`. What names an
activity there is its `intervals_id`, which may now be null, or its new `origin_id`: the table
holds that each has the one of its origin and not the other, and that an athlete has one
`origin_id` once. Every stored activity is Intervals.icu's. The version of the code before this
one names no origin when it stores, and the default is right for it, so it still runs on the
new schema (spec 5.4).

The downgrade is refused by the database while an upload is stored: it first asks for an
`intervals_id` in every row, which an upload does not have, so none is removed to make room.

Revision ID: 0044
Revises: 0043
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0044"
down_revision: str | Sequence[str] | None = "0043"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Written out as they stood on 2026-12-23: a migration does not follow the models.
_CHECKS = {
    "origin": "origin in ('intervals', 'file')",
    "origin_intervals_id": "(origin = 'intervals') = (intervals_id is not null)",
    "origin_origin_id": "(origin = 'intervals') = (origin_id is null)",
}
_ONCE = "uq_activity_athlete_id_origin_origin_id"


def upgrade() -> None:
    op.add_column(
        "activity", sa.Column("origin", sa.Text(), server_default="intervals", nullable=False)
    )
    op.add_column("activity", sa.Column("origin_id", sa.Text(), nullable=True))
    op.alter_column("activity", "intervals_id", nullable=True)
    for name, condition in _CHECKS.items():
        op.create_check_constraint(op.f(f"ck_activity_{name}"), "activity", condition)
    op.create_unique_constraint(_ONCE, "activity", ["athlete_id", "origin", "origin_id"])


def downgrade() -> None:
    op.alter_column("activity", "intervals_id", nullable=False)
    op.drop_constraint(_ONCE, "activity", type_="unique")
    for name in reversed(list(_CHECKS)):
        op.drop_constraint(op.f(f"ck_activity_{name}"), "activity", type_="check")
    op.drop_column("activity", "origin_id")
    op.drop_column("activity", "origin")
