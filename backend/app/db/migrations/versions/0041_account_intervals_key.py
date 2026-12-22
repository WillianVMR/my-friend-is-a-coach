"""An account keeps the Intervals.icu key typed for it, encrypted.

Step D2 of stage 5 (spec 5.6, 6): `intervals_key_sealed` is the key encrypted by
`app.auth.seal`, `intervals_key_set_at` when it was saved; both or neither. Both
start empty: the key in the server's environment is never copied here. The version
of the code before this one ignores them, so it still runs on the new schema (spec
5.4). The downgrade drops the stored keys, which are then typed again.

Revision ID: 0041
Revises: 0040
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0041"
down_revision: str | Sequence[str] | None = "0040"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("account", sa.Column("intervals_key_sealed", sa.LargeBinary(), nullable=True))
    op.add_column(
        "account", sa.Column("intervals_key_set_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_check_constraint(
        op.f("ck_account_intervals_key_with_time"),
        "account",
        "(intervals_key_sealed is null) = (intervals_key_set_at is null)",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_account_intervals_key_with_time"), "account", type_="check")
    op.drop_column("account", "intervals_key_set_at")
    op.drop_column("account", "intervals_key_sealed")
