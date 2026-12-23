"""An activity and a daily value may come from Garmin; an unreadable workout is remembered.

Step G5 of the Garmin connection (spec 6). The check on `activity.origin` takes `garmin`
beside `intervals` and `file`. `garmin_unread` holds one row for a workout whose file cannot
become an activity: its number at Garmin, why and when, so that it is not downloaded again at
every fetch. It starts empty. `wellness_day.from_garmin` names the daily values Garmin filled,
none on every day stored so far. The version of the code before this one stores nothing of
Garmin's and names neither the table nor the column, so it still runs on the new schema
(spec 5.4).

The downgrade is refused by the database while an activity of Garmin's is stored, hidden or
not: the check of before does not take it, so none is erased to make room. It drops the table, and
the column: a value Garmin filled stays, and nothing says any more that it was Garmin's.

Revision ID: 0045
Revises: 0044
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0045"
down_revision: str | Sequence[str] | None = "0044"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(op.f("ck_activity_origin"), "activity", type_="check")
    op.create_check_constraint(
        op.f("ck_activity_origin"), "activity", "origin in ('intervals', 'file', 'garmin')"
    )
    op.create_table(
        "garmin_unread",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("athlete_id", sa.Uuid(), nullable=False),
        sa.Column("garmin_id", sa.BigInteger(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("tried_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "reason in ('no_file', 'not_fit', 'damaged', 'not_an_activity', 'no_recording', "
            "'too_large', 'not_one_file', 'in_the_future')",
            name=op.f("ck_garmin_unread_reason"),
        ),
        sa.ForeignKeyConstraint(
            ["athlete_id"],
            ["athlete.id"],
            name=op.f("fk_garmin_unread_athlete_id_athlete"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_garmin_unread")),
        sa.UniqueConstraint(
            "athlete_id", "garmin_id", name="uq_garmin_unread_athlete_id_garmin_id"
        ),
    )
    op.add_column(
        "wellness_day",
        sa.Column(
            "from_garmin",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        op.f("ck_wellness_day_from_garmin"),
        "wellness_day",
        "from_garmin <@ array['resting_hr', 'hrv', 'sleep_seconds', 'sleep_score']::text[]",
    )


def downgrade() -> None:
    op.drop_column("wellness_day", "from_garmin")
    op.drop_table("garmin_unread")
    op.drop_constraint(op.f("ck_activity_origin"), "activity", type_="check")
    op.create_check_constraint(
        op.f("ck_activity_origin"), "activity", "origin in ('intervals', 'file')"
    )
