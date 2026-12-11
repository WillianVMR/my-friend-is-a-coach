"""plan_phase keeps a marker goal's focus on a build phase too.

Beside an A event (spec 6, 10.2; step 17 of stage 3, part 2, ruling 6) a plan
reads a marker goal, and the event's outline is split where the goal's focus
begins and ends, so a build phase may hold the focus as a base phase may; a peak
or a taper phase never does. The check that only a `base` phase has a focus
(`ck_plan_phase_focus_base`) gives way to one that only a `base` or a `build`
phase has one (`ck_plan_phase_focus_phase`). No row changes: every focus stored
before is on a base phase, which the new check takes.

The downgrade puts the old check back. While a focus is stored on a build phase
it is refused, since the old check does not hold on that row, and nothing is
changed: a plan stored is never altered to make room for the old schema. A
person who wants the old schema sets those plans' build phases' focus to null
first, knowing those plans then say less than they were made with.

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-11
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0032"
down_revision: str | Sequence[str] | None = "0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Written out as they stand on 2026-12-11: a migration does not follow the models.
_OLD = ("focus_base", "focus is null or name = 'base'")
_NEW = ("focus_phase", "focus is null or name in ('base', 'build')")


def upgrade() -> None:
    op.drop_constraint(op.f(f"ck_plan_phase_{_OLD[0]}"), "plan_phase", type_="check")
    op.create_check_constraint(op.f(f"ck_plan_phase_{_NEW[0]}"), "plan_phase", _NEW[1])


def downgrade() -> None:
    op.drop_constraint(op.f(f"ck_plan_phase_{_NEW[0]}"), "plan_phase", type_="check")
    op.create_check_constraint(op.f(f"ck_plan_phase_{_OLD[0]}"), "plan_phase", _OLD[1])
