"""Our own normalized power, load and curve for an activity; the FTP Intervals.icu used.

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "activity_curve",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("activity_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("durations", postgresql.ARRAY(sa.Integer()), nullable=False),
        sa.Column("best_values", postgresql.ARRAY(sa.Double()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["activity_id"],
            ["activity.id"],
            name=op.f("fk_activity_curve_activity_id_activity"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_activity_curve")),
        sa.UniqueConstraint("activity_id", "kind", name="uq_activity_curve_activity_id_kind"),
    )
    op.add_column("activity", sa.Column("intervals_ftp", sa.Integer(), nullable=True))
    op.add_column("activity", sa.Column("normalized_watts", sa.Double(), nullable=True))
    op.add_column("activity", sa.Column("load", sa.Double(), nullable=True))
    op.add_column("activity", sa.Column("model_version", sa.Integer(), nullable=True))
    # The activities already stored hold the FTP in the payload they came from.
    # Taking it from there needs no call to Intervals.icu, and leaves the next
    # sync nothing to change.
    op.execute(
        "update activity set intervals_ftp = (raw->>'icu_ftp')::integer "
        "where raw->>'icu_ftp' ~ '^[0-9]{1,9}$'"
    )


def downgrade() -> None:
    op.drop_column("activity", "model_version")
    op.drop_column("activity", "load")
    op.drop_column("activity", "normalized_watts")
    op.drop_column("activity", "intervals_ftp")
    op.drop_table("activity_curve")
