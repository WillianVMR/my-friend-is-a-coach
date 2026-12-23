"""Activities keep the time at each power and at each speed.

Pull request B of the done intensity (spec 4.3, 6 and 8.1). Both columns stay empty here:
the bounded pass fills them from the stored streams (`app.athlete.compute`), and its new
formula version makes every activity due again. Nothing reads them yet: no route, no screen
and no load. The version of the code before this one names neither, so it still runs on the
new schema (spec 5.4).

The downgrade drops both; the pass can work them out again from the streams.

Revision ID: 0046
Revises: 0045
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0046"
down_revision: str | Sequence[str] | None = "0045"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("activity", sa.Column("power_time", sa.LargeBinary(), nullable=True))
    op.add_column("activity", sa.Column("speed_time", sa.LargeBinary(), nullable=True))


def downgrade() -> None:
    op.drop_column("activity", "speed_time")
    op.drop_column("activity", "power_time")
