"""athlete keeps the sports practiced.

One column, an array of text that is never null, with the bike alone as its
server default: the athlete already stored, and one a sync creates later, both
start with the bike alone (spec 3.1; decided by the athlete on 2026-12-05,
step 1 of stage 3). The table holds that it is a set of bike, run and swim with
at least one entry. No other column of the athlete changes.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0016"
down_revision: str | Sequence[str] | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


CHECKS = {
    "sports_known": "sports <@ array['bike', 'run', 'swim']::text[]",
    "sports_not_empty": "cardinality(sports) >= 1",
    # A check cannot hold a subquery: with every entry one of the three,
    # counting where each stands says that none is there twice.
    "sports_once": (
        "cardinality(array_positions(sports, 'bike')) <= 1 "
        "and cardinality(array_positions(sports, 'run')) <= 1 "
        "and cardinality(array_positions(sports, 'swim')) <= 1"
    ),
}


def upgrade() -> None:
    # Made here, not at the top: a column joins the table it is added to, and an
    # upgrade may run again in one process after a downgrade.
    op.add_column(
        "athlete",
        sa.Column(
            "sports",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{bike}'"),
            nullable=False,
        ),
    )
    for name, condition in CHECKS.items():
        op.create_check_constraint(op.f(f"ck_athlete_{name}"), "athlete", condition)


def downgrade() -> None:
    for name in reversed(CHECKS):
        op.drop_constraint(op.f(f"ck_athlete_{name}"), "athlete", type_="check")
    op.drop_column("athlete", "sports")
