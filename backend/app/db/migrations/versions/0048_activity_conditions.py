"""Activities keep their temperatures and mean altitude, and what the athlete says of them.

Pull request 2 of the heat and altitude log (spec 4.1, 6, 7.1 and 16). `average_temp` is the
device's temperature and `average_weather_temp` the weather's, in degrees Celsius, and
`average_altitude` is in metres. Each is filled from the payload the activity was stored with
where that holds a JSON number, as it was sent: the sync stores the same number from the same
payload, so the next sync has nothing to change. Anything else there leaves it empty, and an
activity read from a file has no such payload, so one stored before this stays empty too.

The names are the record's own. A session of another lane ran
`python -m app.ingestion.conditions_check` on 2026-12-29 on the local development copy, 269
activities of the first import: `average_temp` was a number on 71 of them, `average_altitude`
on 148 and `average_weather_temp` on none, so whether Intervals.icu ever fills that one is
not known (a Verify).

The table `activity_conditions` starts empty and only the athlete's own word fills it
(`app.athlete.conditions`). The version of the code before this one names neither, so it still
runs on the new schema (spec 5.4).

The downgrade drops the table and the columns. The payload still holds the three numbers of
Intervals.icu's activities. What the athlete said cannot be worked out again, and neither can
the numbers of an activity read from a file, which is never kept.

Revision ID: 0048
Revises: 0047
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0048"
down_revision: str | Sequence[str] | None = "0047"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("activity", sa.Column("average_temp", sa.Double(), nullable=True))
    op.add_column("activity", sa.Column("average_weather_temp", sa.Double(), nullable=True))
    op.add_column("activity", sa.Column("average_altitude", sa.Double(), nullable=True))
    op.execute(
        "update activity set average_temp = (raw->>'average_temp')::double precision "
        "where jsonb_typeof(raw->'average_temp') = 'number'"
    )
    op.execute(
        "update activity set "
        "average_weather_temp = (raw->>'average_weather_temp')::double precision "
        "where jsonb_typeof(raw->'average_weather_temp') = 'number'"
    )
    op.execute(
        "update activity set average_altitude = (raw->>'average_altitude')::double precision "
        "where jsonb_typeof(raw->'average_altitude') = 'number'"
    )
    op.create_table(
        "activity_conditions",
        sa.Column("activity_id", sa.Uuid(), nullable=False),
        sa.Column("hot", sa.Boolean(), nullable=True),
        sa.Column("at_altitude", sa.Boolean(), nullable=True),
        sa.Column("temperature_c", sa.SmallInteger(), nullable=True),
        sa.Column("said_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "temperature_c is null or temperature_c between -40 and 60",
            name=op.f("ck_activity_conditions_temperature_c"),
        ),
        sa.ForeignKeyConstraint(
            ["activity_id"],
            ["activity.id"],
            name=op.f("fk_activity_conditions_activity_id_activity"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("activity_id", name=op.f("pk_activity_conditions")),
    )


def downgrade() -> None:
    op.drop_table("activity_conditions")
    op.drop_column("activity", "average_altitude")
    op.drop_column("activity", "average_weather_temp")
    op.drop_column("activity", "average_temp")
