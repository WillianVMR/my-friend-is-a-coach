"""Activities keep our grade factor and Intervals.icu's grade-adjusted pace.

Step A1 of stage 5 (spec 6, 7.1 and 8.3). `grade_factor` is ours, set by the pass
that computes from the streams (`app.athlete.compute`) for a run that is not
indoor; it stays empty here, and the pass's new formula version makes every
activity due again. `intervals_gap` is Intervals.icu's `gap` field, filled from the
payload each activity was stored with where it holds a JSON number, as it was
sent: the sync stores the same number from the same payload, so the next sync has
nothing to change. Anything else there, text or nothing, leaves it empty.

The downgrade drops both columns; the payload still holds the `gap` of every
activity.

Revision ID: 0037
Revises: 0036
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0037"
down_revision: str | Sequence[str] | None = "0036"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("activity", sa.Column("intervals_gap", sa.Double(), nullable=True))
    op.add_column("activity", sa.Column("grade_factor", sa.Double(), nullable=True))
    op.execute(
        "update activity set intervals_gap = (raw->>'gap')::double precision "
        "where jsonb_typeof(raw->'gap') = 'number'"
    )


def downgrade() -> None:
    op.drop_column("activity", "grade_factor")
    op.drop_column("activity", "intervals_gap")
