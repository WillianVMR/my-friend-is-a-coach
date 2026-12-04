"""planned_session keeps what was published of it.

Five nullable columns, written by the publisher alone (spec 14.2; step 13 of
stage 2): Intervals.icu's own id of the event, the hash of what was last sent,
when it was sent, and the length and load Intervals.icu answered. No row
changes: a session stored before is one never published, with all five null.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | Sequence[str] | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _columns() -> tuple[sa.Column[object], ...]:
    # Made anew each time: a column joins the table it is added to, and an upgrade
    # may run again in one process after a downgrade.
    return (
        sa.Column("remote_event_id", sa.BigInteger(), nullable=True),
        sa.Column("published_hash", sa.Text(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("remote_seconds", sa.Integer(), nullable=True),
        sa.Column("remote_load", sa.Integer(), nullable=True),
    )


CHECKS = {
    "remote_event_id": "remote_event_id > 0",
    "published_together": (
        "(remote_event_id is null) = (published_hash is null) "
        "and (published_hash is null) = (published_at is null)"
    ),
    "remote_when_published": (
        "remote_event_id is not null or (remote_seconds is null and remote_load is null)"
    ),
    "remote_seconds": "remote_seconds >= 0",
    "remote_load": "remote_load >= 0",
}


def upgrade() -> None:
    for column in _columns():
        op.add_column("planned_session", column)
    for name, condition in CHECKS.items():
        op.create_check_constraint(op.f(f"ck_planned_session_{name}"), "planned_session", condition)


def downgrade() -> None:
    for name in reversed(CHECKS):
        op.drop_constraint(op.f(f"ck_planned_session_{name}"), "planned_session", type_="check")
    for column in reversed(_columns()):
        op.drop_column("planned_session", column.name)
