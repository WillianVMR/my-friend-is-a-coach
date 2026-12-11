"""planned_session keeps a session the coach wrote; plan_change says when the coach drafted it.

Step C4 of the coach (the athlete's decision of 2026-12-11: the coach writes the
sessions, code computes and warns). A session the coach wrote has no template:
`planned_session.template_id` becomes nullable, `origin` takes `coach` beside
`engine` and `manual`, and a check holds the two together: the template is null
exactly when the origin is `coach`. Its purpose, one line the session's page shows,
is the new column `purpose`, null exactly when the template is not. `plan_change`
gains `drafted_by`, null or `coach`: a change the athlete accepted from the coach's
draft says so, its actor still the athlete. No row changes: every session stored
before has a template and is the engine's or the athlete's, and every change was
the athlete's own.

The downgrade puts the old schema back. While a session the coach wrote, or a change
it drafted, is stored, it is refused and nothing is changed: a plan stored is never
altered to make room for the old schema. A person who wants the old schema removes
those plans first, knowing what they lose.

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0033"
down_revision: str | Sequence[str] | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Written out as they stand on 2026-12-11: a migration does not follow the models.
_OLD_ORIGIN = "origin in ('engine', 'manual')"
_NEW_ORIGIN = "origin in ('engine', 'manual', 'coach')"
_SESSION_CHECKS = {
    "template_when_not_coach": "(template_id is null) = (origin = 'coach')",
    "purpose_when_written": "(purpose is null) = (template_id is not null)",
}
_DRAFTED_BY = "drafted_by is null or drafted_by = 'coach'"


def upgrade() -> None:
    op.alter_column("planned_session", "template_id", existing_type=sa.Text(), nullable=True)
    op.add_column("planned_session", sa.Column("purpose", sa.Text(), nullable=True))
    op.drop_constraint(op.f("ck_planned_session_origin"), "planned_session", type_="check")
    op.create_check_constraint(op.f("ck_planned_session_origin"), "planned_session", _NEW_ORIGIN)
    for name, condition in _SESSION_CHECKS.items():
        op.create_check_constraint(op.f(f"ck_planned_session_{name}"), "planned_session", condition)
    op.add_column("plan_change", sa.Column("drafted_by", sa.Text(), nullable=True))
    op.create_check_constraint(op.f("ck_plan_change_drafted_by"), "plan_change", _DRAFTED_BY)


def downgrade() -> None:
    held = op.get_bind().execute(
        sa.text(
            "select (select count(*) from planned_session where origin = 'coach')"
            " + (select count(*) from plan_change where drafted_by is not null)"
        )
    )
    if held.scalar_one():
        raise RuntimeError(
            "sessions the coach wrote or changes it drafted are stored; the old schema "
            "cannot hold them, and they are not removed by a migration"
        )
    op.drop_constraint(op.f("ck_plan_change_drafted_by"), "plan_change", type_="check")
    op.drop_column("plan_change", "drafted_by")
    for name in _SESSION_CHECKS:
        op.drop_constraint(op.f(f"ck_planned_session_{name}"), "planned_session", type_="check")
    op.drop_constraint(op.f("ck_planned_session_origin"), "planned_session", type_="check")
    op.create_check_constraint(op.f("ck_planned_session_origin"), "planned_session", _OLD_ORIGIN)
    op.drop_column("planned_session", "purpose")
    op.alter_column("planned_session", "template_id", existing_type=sa.Text(), nullable=False)
