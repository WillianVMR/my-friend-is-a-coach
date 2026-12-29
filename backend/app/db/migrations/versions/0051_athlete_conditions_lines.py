"""The athlete keeps the numbers a session counts as hot and as at altitude from.

Pull request 3 of the heat and altitude log (spec 3.1, 4.1 and 6). `hot_from_c` is in whole
degrees Celsius and `altitude_from_m` in whole metres. Both stay empty until the athlete sets
them in the profile, and no number of the training reads them. The version of the code before
this one names neither, so it still runs on the new schema (spec 5.4).

Revision ID: 0051
Revises: 0049
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0051"
down_revision: str | Sequence[str] | None = "0049"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("athlete", sa.Column("hot_from_c", sa.SmallInteger(), nullable=True))
    op.add_column("athlete", sa.Column("altitude_from_m", sa.SmallInteger(), nullable=True))
    op.create_check_constraint(
        op.f("ck_athlete_hot_from_c"), "athlete", "hot_from_c between -40 and 60"
    )
    op.create_check_constraint(
        op.f("ck_athlete_altitude_from_m"), "athlete", "altitude_from_m between 1 and 9000"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_athlete_altitude_from_m"), "athlete", type_="check")
    op.drop_constraint(op.f("ck_athlete_hot_from_c"), "athlete", type_="check")
    op.drop_column("athlete", "altitude_from_m")
    op.drop_column("athlete", "hot_from_c")
