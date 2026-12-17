"""Add adaptation_report, the weekly adaptation reports.

Step 6 of stage 4 (spec 13.3, 6): one row for each report a run of the weekly
adaptation stores, for the week judged (`week_start`, a Monday), when it was made, the
methodology file the rules were read with (its id and hash, as `plan` holds them) and
the report itself as JSON. Rows are only ever added. The table starts empty and no
existing table changes. The downgrade drops it, and the reports with it.

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0035"
down_revision: str | Sequence[str] | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Written out as they stand on 2026-12-17: a migration does not follow the models.
_CHECKS = {
    "week_start": "extract(isodow from week_start) = 1",
    "methodology_hash": "methodology_hash ~ '^[0-9a-f]{64}$'",
}


def upgrade() -> None:
    op.create_table(
        "adaptation_report",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("athlete_id", sa.Uuid(), nullable=False),
        sa.Column("week_start", sa.Date(), nullable=False),
        sa.Column("made_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("methodology_id", sa.Text(), nullable=False),
        sa.Column("methodology_hash", sa.Text(), nullable=False),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        *(
            sa.CheckConstraint(condition, name=op.f(f"ck_adaptation_report_{name}"))
            for name, condition in _CHECKS.items()
        ),
        sa.ForeignKeyConstraint(
            ["athlete_id"],
            ["athlete.id"],
            name=op.f("fk_adaptation_report_athlete_id_athlete"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_adaptation_report")),
    )
    op.create_index(
        "ix_adaptation_report_athlete_id_week_start_made_at",
        "adaptation_report",
        ["athlete_id", "week_start", "made_at", "id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_adaptation_report_athlete_id_week_start_made_at", table_name="adaptation_report"
    )
    op.drop_table("adaptation_report")
