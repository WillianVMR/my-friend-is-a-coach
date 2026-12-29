"""The series of the benchmark ride: its FTP and its watts, from start to end.

Step B2. The table starts empty and only the athlete's own start and end fill it
(`app.athlete.benchmark_series`). The version of the code before this one does not name it, so
it still runs on the new schema (spec 5.4).

The downgrade drops the table, and every series with it: the days they were started and ended
cannot be worked out again.

Revision ID: 0049
Revises: 0047
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0049"
down_revision: str | Sequence[str] | None = "0047"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "benchmark_series",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("athlete_id", sa.Uuid(), nullable=False),
        sa.Column("benchmark_id", sa.Text(), nullable=False),
        sa.Column("ftp", sa.Integer(), nullable=False),
        sa.Column("steady_w", sa.Integer(), nullable=False),
        sa.Column("ride_sha256", sa.Text(), nullable=False),
        sa.Column("started_on", sa.Date(), nullable=False),
        sa.Column("ended_on", sa.Date(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("ftp > 0", name=op.f("ck_benchmark_series_ftp")),
        sa.CheckConstraint("steady_w > 0", name=op.f("ck_benchmark_series_steady_w")),
        sa.CheckConstraint(
            "ended_on is null or ended_on >= started_on",
            name=op.f("ck_benchmark_series_ended_on"),
        ),
        sa.ForeignKeyConstraint(
            ["athlete_id"],
            ["athlete.id"],
            name=op.f("fk_benchmark_series_athlete_id_athlete"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_benchmark_series")),
    )
    op.create_index(
        "uq_benchmark_series_open",
        "benchmark_series",
        ["athlete_id", "benchmark_id"],
        unique=True,
        postgresql_where=sa.text("ended_on is null"),
    )


def downgrade() -> None:
    op.drop_table("benchmark_series")
