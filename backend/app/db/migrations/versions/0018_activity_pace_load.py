"""Activities keep Intervals.icu's threshold pace and pace load, and the pace our load used.

`intervals_threshold_pace` and `intervals_pace_load` are filled from the
payload each activity was stored with, where it holds them as JSON numbers,
as they were sent: taking them from there needs no call to Intervals.icu, and
the sync stores the same numbers from the same payload, so the next sync has
nothing to change. Anything else there, text or nothing, leaves the column
empty.

`load_pace` and `load_pace_source` stay empty: no run or swim has a load of
ours before this revision. They are set as a pair, and never on a row that
holds an FTP behind its load.

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | Sequence[str] | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("activity", sa.Column("intervals_threshold_pace", sa.Double(), nullable=True))
    op.add_column("activity", sa.Column("intervals_pace_load", sa.Double(), nullable=True))
    op.add_column("activity", sa.Column("load_pace", sa.Double(), nullable=True))
    op.add_column("activity", sa.Column("load_pace_source", sa.Text(), nullable=True))
    op.execute(
        "update activity set intervals_threshold_pace = "
        "(raw->>'threshold_pace')::double precision "
        "where jsonb_typeof(raw->'threshold_pace') = 'number'"
    )
    op.execute(
        "update activity set intervals_pace_load = (raw->>'pace_load')::double precision "
        "where jsonb_typeof(raw->'pace_load') = 'number'"
    )
    op.create_check_constraint(
        op.f("ck_activity_load_pace_source"),
        "activity",
        "load_pace_source in ('ours', 'intervals')",
    )
    op.create_check_constraint(
        op.f("ck_activity_load_pace_with_source"),
        "activity",
        "(load_pace is null) = (load_pace_source is null)",
    )
    op.create_check_constraint(op.f("ck_activity_load_pace"), "activity", "load_pace > 0")
    op.create_check_constraint(
        op.f("ck_activity_load_pace_or_ftp"), "activity", "load_pace is null or load_ftp is null"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_activity_load_pace_or_ftp"), "activity", type_="check")
    op.drop_constraint(op.f("ck_activity_load_pace"), "activity", type_="check")
    op.drop_constraint(op.f("ck_activity_load_pace_with_source"), "activity", type_="check")
    op.drop_constraint(op.f("ck_activity_load_pace_source"), "activity", type_="check")
    op.drop_column("activity", "load_pace_source")
    op.drop_column("activity", "load_pace")
    op.drop_column("activity", "intervals_pace_load")
    op.drop_column("activity", "intervals_threshold_pace")
