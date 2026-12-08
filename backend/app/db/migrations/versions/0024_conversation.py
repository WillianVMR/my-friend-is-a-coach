"""conversation and conversation_message keep the athlete's conversations with the coach.

Two tables (spec 6 and 15; step C1 of the coach). `conversation`: one row a
conversation, pinned to the provider and model that started it, with its title
(empty until the first message names it) and, once deleted, when.
`conversation_message`: its messages in the neutral form of
`app.chat.contract`, numbered from 1 and each number taken once in a
conversation, with the columns of an assistant message (stop reason, the
provider's own form, model, the four token counts, the unsupported numbers)
and of a user message (the id its sender gave it, how and when its turn ended),
each null where it does not belong. Both start empty.

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-08
"""

from collections.abc import Sequence
from datetime import datetime

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0024"
down_revision: str | Sequence[str] | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Written out as they stood on 2026-12-08: a migration does not follow the models.
_TOKENS = ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens")
_CONVERSATION_CHECKS = {
    "provider": "provider <> ''",
    "model": "model <> ''",
    "title": "char_length(title) <= 60",
}
_MESSAGE_CHECKS = {
    "seq": "seq >= 1",
    "role": "role in ('user', 'assistant', 'tool')",
    "parts": "jsonb_typeof(parts) = 'array'",
    "stop_reason": "stop_reason in ('end', 'tool_use', 'max_tokens', 'refused', 'stopped')",
    "assistant": (
        "(role = 'assistant') = (stop_reason is not null) "
        "and (role = 'assistant') = (model is not null)"
    ),
    "assistant_only": "role = 'assistant' or (native is null and unsupported_numbers is null)",
    "stopped_native": "stop_reason <> 'stopped' or native is null",
    "usage": (
        "(stop_reason is null or stop_reason = 'stopped') = (input_tokens is null) and "
        + " and ".join(f"(input_tokens is null) = ({column} is null)" for column in _TOKENS[1:])
    ),
    "tokens": " and ".join(f"{column} >= 0" for column in _TOKENS),
    "unsupported_numbers": "jsonb_typeof(unsupported_numbers) = 'array'",
    "user": "(role = 'user') = (client_id is not null)",
    "client_id": "client_id ~ '^[A-Za-z0-9_-]{1,64}$'",
    "user_only": "role = 'user' or turn_end is null",
    "turn_end": (
        "turn_end in ('end', 'rounds', 'time', 'max_tokens', 'refused', 'stopped', 'closed')"
    ),
    "turn_ended_at": "(turn_end is null) = (turn_ended_at is null)",
}


def _created_at() -> sa.Column[datetime]:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def upgrade() -> None:
    op.create_table(
        "conversation",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("athlete_id", sa.Uuid(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        _created_at(),
        *(
            sa.CheckConstraint(condition, name=op.f(f"ck_conversation_{name}"))
            for name, condition in _CONVERSATION_CHECKS.items()
        ),
        sa.ForeignKeyConstraint(
            ["athlete_id"],
            ["athlete.id"],
            name=op.f("fk_conversation_athlete_id_athlete"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversation")),
    )
    op.create_index(
        "ix_conversation_athlete_id_started_at",
        "conversation",
        ["athlete_id", "started_at", "id"],
        unique=False,
    )

    op.create_table(
        "conversation_message",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("parts", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("stop_reason", sa.Text(), nullable=True),
        sa.Column("native", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("model", sa.Text(), nullable=True),
        *(sa.Column(column, sa.Integer(), nullable=True) for column in _TOKENS),
        sa.Column("unsupported_numbers", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("client_id", sa.Text(), nullable=True),
        sa.Column("turn_end", sa.Text(), nullable=True),
        sa.Column("turn_ended_at", sa.DateTime(timezone=True), nullable=True),
        _created_at(),
        *(
            sa.CheckConstraint(condition, name=op.f(f"ck_conversation_message_{name}"))
            for name, condition in _MESSAGE_CHECKS.items()
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversation.id"],
            name=op.f("fk_conversation_message_conversation_id_conversation"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversation_message")),
        sa.UniqueConstraint(
            "conversation_id", "seq", name=op.f("uq_conversation_message_conversation_id_seq")
        ),
        sa.UniqueConstraint(
            "conversation_id",
            "client_id",
            name=op.f("uq_conversation_message_conversation_id_client_id"),
        ),
    )


def downgrade() -> None:
    op.drop_table("conversation_message")
    op.drop_index("ix_conversation_athlete_id_started_at", table_name="conversation")
    op.drop_table("conversation")
