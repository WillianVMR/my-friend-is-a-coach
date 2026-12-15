"""conversation_message keeps the workouts a message to the coach points at.

Attach a workout (the plan the athlete approved on 2026-12-15): a message of the
athlete may point at up to three workouts, planned sessions or activities. Each is
stored beside the message as it was when the message was sent, its kind, id, day and
title, in the new nullable JSON column `about`. It is set only on a user message that
points at something: a check keeps it null on the other roles, and another makes it an
array when it is set. No row changes: no message stored before points at anything.

The downgrade puts the old schema back. While a message that points at a workout is
stored, it is refused and nothing is changed: a conversation is a record, and it is
not altered to make room for the old schema.

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0034"
down_revision: str | Sequence[str] | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Written out as they stand on 2026-12-15: a migration does not follow the models.
_CHECKS = {
    "about_user_only": "role = 'user' or about is null",
    "about": "jsonb_typeof(about) = 'array'",
}


def upgrade() -> None:
    op.add_column(
        "conversation_message",
        sa.Column(
            "about",
            postgresql.JSONB(none_as_null=True, astext_type=sa.Text()),
            nullable=True,
        ),
    )
    for name, condition in _CHECKS.items():
        op.create_check_constraint(
            op.f(f"ck_conversation_message_{name}"), "conversation_message", condition
        )


def downgrade() -> None:
    held = op.get_bind().execute(
        sa.text("select count(*) from conversation_message where about is not null")
    )
    if held.scalar_one():
        raise RuntimeError(
            "messages that point at workouts are stored; the old schema cannot hold them, "
            "and they are not removed by a migration"
        )
    for name in _CHECKS:
        op.drop_constraint(
            op.f(f"ck_conversation_message_{name}"), "conversation_message", type_="check"
        )
    op.drop_column("conversation_message", "about")
