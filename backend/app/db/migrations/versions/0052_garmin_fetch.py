"""The day's Garmin token is kept sealed, and each fetch leaves its counts.

Step G5 of the Garmin connection, part B (spec 6 and 7.8). `garmin_connection` holds an
account's access token of the day, encrypted, with its end. `garmin_fetch` holds one row a
fetch: when it began, how it ended and what it counted. Both start empty. `garmin_unread`
takes two more reasons, `reader_fault` and `not_answered`. The version of the code before this
one names neither table and writes neither reason, so it still runs on the new schema (spec 5.4).

The downgrade forgets the workouts left unread for one of the two new reasons, which the check
of before does not take, and drops both tables. No activity and no daily value is touched.

Revision ID: 0052
Revises: 0051
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0052"
down_revision: str | Sequence[str] | None = "0051"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COUNTS = ("listed", "here_already", "from_garmin", "unread", "waiting", "added", "days_filled")


def upgrade() -> None:
    op.create_table(
        "garmin_connection",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("token_sealed", sa.LargeBinary(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("set_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["account.id"],
            name=op.f("fk_garmin_connection_account_id_account"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("account_id", name=op.f("pk_garmin_connection")),
    )
    op.create_table(
        "garmin_fetch",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("began_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended", sa.Text(), nullable=True),
        *(
            sa.Column(name, sa.Integer(), server_default=sa.text("0"), nullable=False)
            for name in _COUNTS
        ),
        sa.Column("stopped_at", sa.BigInteger(), nullable=True),
        sa.CheckConstraint(
            "ended in ('done', 'busy', 'out_of_time', 'rate_limited', 'unauthorized', "
            "'unreachable', 'other')",
            name=op.f("ck_garmin_fetch_ended"),
        ),
        *(
            sa.CheckConstraint(f"{name} >= 0", name=op.f(f"ck_garmin_fetch_{name}"))
            for name in _COUNTS
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["account.id"],
            name=op.f("fk_garmin_fetch_account_id_account"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_garmin_fetch")),
    )
    op.create_index(
        "ix_garmin_fetch_account_id_began_at",
        "garmin_fetch",
        ["account_id", "began_at"],
        unique=False,
    )
    op.drop_constraint(op.f("ck_garmin_unread_reason"), "garmin_unread", type_="check")
    op.create_check_constraint(
        op.f("ck_garmin_unread_reason"),
        "garmin_unread",
        "reason in ('no_file', 'not_fit', 'damaged', 'not_an_activity', 'no_recording', "
        "'too_large', 'not_one_file', 'in_the_future', 'reader_fault', 'not_answered')",
    )


def downgrade() -> None:
    op.execute("delete from garmin_unread where reason in ('reader_fault', 'not_answered')")
    op.drop_constraint(op.f("ck_garmin_unread_reason"), "garmin_unread", type_="check")
    op.create_check_constraint(
        op.f("ck_garmin_unread_reason"),
        "garmin_unread",
        "reason in ('no_file', 'not_fit', 'damaged', 'not_an_activity', 'no_recording', "
        "'too_large', 'not_one_file', 'in_the_future')",
    )
    op.drop_index("ix_garmin_fetch_account_id_began_at", table_name="garmin_fetch")
    op.drop_table("garmin_fetch")
    op.drop_table("garmin_connection")
