"""plan_change says why a drafted change was made, and the engine may draft one.

Step 8 of stage 4 (spec 6, 12.4, 13.2): the rules that adapt the week under way draft a
change the athlete confirms, so `plan_change.drafted_by` takes `engine` beside `coach`,
its actor still the athlete. The new column `why` (text, null) keeps the reason of a
drafted change: the coach's reason for its draft, or the engine's rule's fixed
sentence. A change of the athlete's own has none, and one the engine drafted always
has one. No row changes: every change stored before was the athlete's own or the
coach's, and keeps no reason.

The downgrade puts the old schema back. While a change the engine drafted is stored,
it is refused and nothing is changed: a stored change is never altered to make room
for the old schema. The reasons of the coach's changes are dropped with the column.

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0036"
down_revision: str | Sequence[str] | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Written out as they stand on 2026-12-18: a migration does not follow the models.
_OLD_DRAFTED_BY = "drafted_by is null or drafted_by = 'coach'"
_NEW_DRAFTED_BY = "drafted_by is null or drafted_by = 'coach' or drafted_by = 'engine'"
_WHY = "(why is null or drafted_by is not null) and (drafted_by <> 'engine' or why is not null)"


def upgrade() -> None:
    op.add_column("plan_change", sa.Column("why", sa.Text(), nullable=True))
    op.drop_constraint(op.f("ck_plan_change_drafted_by"), "plan_change", type_="check")
    op.create_check_constraint(op.f("ck_plan_change_drafted_by"), "plan_change", _NEW_DRAFTED_BY)
    op.create_check_constraint(op.f("ck_plan_change_why"), "plan_change", _WHY)


def downgrade() -> None:
    held = op.get_bind().execute(
        sa.text("select count(*) from plan_change where drafted_by = 'engine'")
    )
    if held.scalar_one():
        raise RuntimeError(
            "changes the engine drafted are stored; the old schema cannot hold them, and "
            "they are not removed by a migration"
        )
    op.drop_constraint(op.f("ck_plan_change_why"), "plan_change", type_="check")
    op.drop_constraint(op.f("ck_plan_change_drafted_by"), "plan_change", type_="check")
    op.create_check_constraint(op.f("ck_plan_change_drafted_by"), "plan_change", _OLD_DRAFTED_BY)
    op.drop_column("plan_change", "why")
