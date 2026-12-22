"""Add account, the logins declared in the host's environment.

Step D1 of stage 5, phase 1 (spec 5.6, 6): one row for each account, its name
(unique, the rule of `app.settings.ACCOUNT_NAME`), its Argon2id hash as declared,
whether it is the owner's (one at most), and its athlete, none until one is bound
(unique; unbound if the athlete goes). The table starts empty: the application
brings the declared accounts in, a migration does not read the environment. No
existing table changes. The downgrade drops the table; no athlete's data goes
with it.

Revision ID: 0040
Revises: 0039
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0040"
down_revision: str | Sequence[str] | None = "0039"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Written out as it stands on 2026-12-18: a migration does not follow the models.
_NAME = "name ~ '^[a-z][a-z0-9_-]{1,31}$'"


def upgrade() -> None:
    op.create_table(
        "account",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("owner", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("athlete_id", sa.Uuid(), nullable=True),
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
        sa.CheckConstraint(_NAME, name=op.f("ck_account_name")),
        sa.ForeignKeyConstraint(
            ["athlete_id"],
            ["athlete.id"],
            name=op.f("fk_account_athlete_id_athlete"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_account")),
        sa.UniqueConstraint("athlete_id", name=op.f("uq_account_athlete_id")),
        sa.UniqueConstraint("name", name=op.f("uq_account_name")),
    )
    op.create_index(
        "uq_account_owner",
        "account",
        ["owner"],
        unique=True,
        postgresql_where=sa.text("owner"),
    )


def downgrade() -> None:
    op.drop_index("uq_account_owner", table_name="account", postgresql_where=sa.text("owner"))
    op.drop_table("account")
