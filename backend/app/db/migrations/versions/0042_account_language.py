"""An account keeps the language chosen for it.

Step 1 of the languages: `language` is one of the three the application speaks, null
until the account chooses. Every account starts with none. The version of the code
before this one ignores the column, so it still runs on the new schema (spec 5.4). The
downgrade drops the choices, which are then made again.

Revision ID: 0042
Revises: 0041
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0042"
down_revision: str | Sequence[str] | None = "0041"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("account", sa.Column("language", sa.Text(), nullable=True))
    op.create_check_constraint(
        op.f("ck_account_language"), "account", "language in ('en', 'pt', 'es')"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_account_language"), "account", type_="check")
    op.drop_column("account", "language")
