"""planning_setting keeps the methodology the athlete chose.

One nullable column, `methodology_id`: the id of an installed methodology file
(spec 9.1). No foreign key, as the files are not in the database. No row
changes: a row saved before holds no choice.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | Sequence[str] | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("planning_setting", sa.Column("methodology_id", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("planning_setting", "methodology_id")
