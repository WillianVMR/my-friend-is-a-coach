"""Activities keep Intervals.icu's heart-rate load and heart rates, the time at each heart rate,
and the heart rates our load used; the athlete keeps a weighting.

`intervals_hr_load`, `intervals_lthr`, `intervals_max_hr` and
`intervals_resting_hr` are filled from the payload each activity was stored
with (`hr_load`, `lthr`, `athlete_max_hr`, `icu_resting_hr`), where it holds
them as JSON numbers, as they were sent: taking them from there needs no call
to Intervals.icu, and the sync stores the same numbers from the same payload,
so the next sync has nothing to change. Anything else there, text or nothing,
leaves the column empty.

`hr_time` stays empty: the bounded pass fills it from the streams
(`app.athlete.compute`). `load_lthr`, `load_max_hr`, `load_rest_hr` and
`load_hr_source` stay empty too: no activity has a heart-rate load of ours
before this revision. They are set all four together, and never on a row that
holds an FTP or a threshold pace behind its load.

`athlete.hr_weighting` is one of the two published constants, or empty until
the athlete chooses.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | Sequence[str] | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Column, and the key of the payload it is filled from.
_FROM_PAYLOAD = {
    "intervals_hr_load": "hr_load",
    "intervals_lthr": "lthr",
    "intervals_max_hr": "athlete_max_hr",
    "intervals_resting_hr": "icu_resting_hr",
}


def upgrade() -> None:
    for column in _FROM_PAYLOAD:
        op.add_column("activity", sa.Column(column, sa.Double(), nullable=True))
    op.add_column("activity", sa.Column("hr_time", sa.LargeBinary(), nullable=True))
    op.add_column("activity", sa.Column("load_lthr", sa.Double(), nullable=True))
    op.add_column("activity", sa.Column("load_max_hr", sa.Double(), nullable=True))
    op.add_column("activity", sa.Column("load_rest_hr", sa.Double(), nullable=True))
    op.add_column("activity", sa.Column("load_hr_source", sa.Text(), nullable=True))
    op.add_column("athlete", sa.Column("hr_weighting", sa.Double(), nullable=True))
    for column, key in _FROM_PAYLOAD.items():
        # Both names are constants of this file.
        op.execute(
            f"update activity set {column} = (raw->>'{key}')::double precision "  # noqa: S608
            f"where jsonb_typeof(raw->'{key}') = 'number'"
        )
    op.create_check_constraint(
        op.f("ck_activity_load_hr_source"),
        "activity",
        "load_hr_source in ('ours', 'intervals')",
    )
    op.create_check_constraint(
        op.f("ck_activity_load_hr_with_source"),
        "activity",
        "(load_lthr is null) = (load_hr_source is null) "
        "and (load_max_hr is null) = (load_hr_source is null) "
        "and (load_rest_hr is null) = (load_hr_source is null)",
    )
    op.create_check_constraint(
        op.f("ck_activity_load_hr_order"),
        "activity",
        "load_rest_hr > 0 and load_rest_hr < load_lthr and load_lthr < load_max_hr",
    )
    op.create_check_constraint(
        op.f("ck_activity_load_hr_or_ftp"),
        "activity",
        "load_hr_source is null or load_ftp is null",
    )
    op.create_check_constraint(
        op.f("ck_activity_load_hr_or_pace"),
        "activity",
        "load_hr_source is null or load_pace is null",
    )
    op.create_check_constraint(
        op.f("ck_athlete_hr_weighting"), "athlete", "hr_weighting in (1.67, 1.92)"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_athlete_hr_weighting"), "athlete", type_="check")
    op.drop_constraint(op.f("ck_activity_load_hr_or_pace"), "activity", type_="check")
    op.drop_constraint(op.f("ck_activity_load_hr_or_ftp"), "activity", type_="check")
    op.drop_constraint(op.f("ck_activity_load_hr_order"), "activity", type_="check")
    op.drop_constraint(op.f("ck_activity_load_hr_with_source"), "activity", type_="check")
    op.drop_constraint(op.f("ck_activity_load_hr_source"), "activity", type_="check")
    op.drop_column("athlete", "hr_weighting")
    op.drop_column("activity", "load_hr_source")
    op.drop_column("activity", "load_rest_hr")
    op.drop_column("activity", "load_max_hr")
    op.drop_column("activity", "load_lthr")
    op.drop_column("activity", "hr_time")
    for column in reversed(_FROM_PAYLOAD):
        op.drop_column("activity", column)
