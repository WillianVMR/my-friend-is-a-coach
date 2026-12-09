"""planned_session_drift and publish_check keep what the check for outside edits found.

Two tables (spec 14.4; step 21 of stage 3). `planned_session_drift`: one row a
published session at most, while its event on the athlete's calendar is not
as sent: what was found (`differs` with the fields that differ and the hash of
the event as found, or `missing`), when it was first found as it is, and the
athlete's answer (`acknowledged` or `overwrite`) with when. `publish_check`:
one row an athlete at most, when the calendar was last read for the check.
Both start empty.

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0029"
down_revision: str | Sequence[str] | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Written out as they stood on 2026-12-09: a migration does not follow the models.
_DRIFT_CHECKS = {
    "kind": "kind in ('differs', 'missing')",
    "fields": "jsonb_typeof(fields) = 'array' and (kind = 'missing') = (fields = '[]'::jsonb)",
    "remote_hash": "(kind = 'missing') = (remote_hash is null)",
    "answer": "answer in ('acknowledged', 'overwrite')",
    "answered_at": "(answer is null) = (answered_at is null)",
}


def upgrade() -> None:
    op.create_table(
        "planned_session_drift",
        sa.Column("planned_session_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("fields", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("remote_hash", sa.Text(), nullable=True),
        sa.Column("found_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("answer", sa.Text(), nullable=True),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
        *(
            sa.CheckConstraint(condition, name=op.f(f"ck_planned_session_drift_{name}"))
            for name, condition in _DRIFT_CHECKS.items()
        ),
        sa.ForeignKeyConstraint(
            ["planned_session_id"],
            ["planned_session.id"],
            name=op.f("fk_planned_session_drift_planned_session_id_planned_session"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("planned_session_id", name=op.f("pk_planned_session_drift")),
    )
    op.create_table(
        "publish_check",
        sa.Column("athlete_id", sa.Uuid(), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["athlete_id"],
            ["athlete.id"],
            name=op.f("fk_publish_check_athlete_id_athlete"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("athlete_id", name=op.f("pk_publish_check")),
    )


def downgrade() -> None:
    op.drop_table("publish_check")
    op.drop_table("planned_session_drift")
