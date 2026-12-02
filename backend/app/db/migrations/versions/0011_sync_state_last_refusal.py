"""A sync refused over deletions keeps what it found, not only its sentence.

`sync_state.last_refusal` holds how many stored activities were gone out of
how many, the first and the last day asked about, and the days of the first
and the last activity gone. A refusal remembered before this column existed
has only its sentence in `last_error`, so nothing is filled in.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011"
down_revision: str | Sequence[str] | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "sync_state",
        sa.Column("last_refusal", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("sync_state", "last_refusal")
