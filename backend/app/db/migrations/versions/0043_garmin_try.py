"""garmin_try keeps each try at Garmin's door and what came of it.

Step G2 of the Garmin connection (spec 6, 7.5). One row a try: whose key it was made
with, when, the outcome and the status of the answer. `outcome` is null until the answer
is in, and stays null when the server stopped before it. It holds nothing of the key, the
token or the reply. The table starts empty. The version of the code before this one
ignores it, so it still runs on the new schema (spec 5.4). The downgrade drops the tries.

Revision ID: 0043
Revises: 0042
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0043"
down_revision: str | Sequence[str] | None = "0042"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "garmin_try",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("tried_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=True),
        sa.Column("status_code", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "outcome in ('granted', 'wrong_key', 'refused', 'rate_limited', 'unreachable', "
            "'other')",
            name=op.f("ck_garmin_try_outcome"),
        ),
        sa.CheckConstraint(
            "status_code between 100 and 599", name=op.f("ck_garmin_try_status_code")
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["account.id"],
            name=op.f("fk_garmin_try_account_id_account"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_garmin_try")),
    )
    op.create_index(
        "ix_garmin_try_account_id_tried_at", "garmin_try", ["account_id", "tried_at"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_garmin_try_account_id_tried_at", table_name="garmin_try")
    op.drop_table("garmin_try")
