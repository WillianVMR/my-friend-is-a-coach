"""Activities keep the FTP their load of ours was worked out with, and whose it was.

Every load of ours stored so far was worked out with the FTP Intervals.icu
recorded on the ride (`app.athlete.compute`), and a load is only produced
where there was one. So each stored load gets that FTP and `intervals` as its
source, and the activities without a load of ours get neither.

Only an FTP above zero is copied. Intervals.icu sends zero for none, and the
pass never produced a load next to an FTP of zero or less, but a row like that
would break the constraint `load_ftp > 0` and with it the upgrade, which runs
each time the service starts. Such a row keeps its load and gets neither
column. No load changes.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | Sequence[str] | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("activity", sa.Column("load_ftp", sa.Integer(), nullable=True))
    op.add_column("activity", sa.Column("load_ftp_source", sa.Text(), nullable=True))
    op.execute(
        "update activity set load_ftp = intervals_ftp, load_ftp_source = 'intervals' "
        "where load is not null and intervals_ftp > 0"
    )
    op.create_check_constraint(
        op.f("ck_activity_load_ftp_source"),
        "activity",
        "load_ftp_source in ('ours', 'intervals')",
    )
    op.create_check_constraint(
        op.f("ck_activity_load_ftp_with_source"),
        "activity",
        "(load_ftp is null) = (load_ftp_source is null)",
    )
    op.create_check_constraint(op.f("ck_activity_load_ftp"), "activity", "load_ftp > 0")


def downgrade() -> None:
    op.drop_constraint(op.f("ck_activity_load_ftp"), "activity", type_="check")
    op.drop_constraint(op.f("ck_activity_load_ftp_with_source"), "activity", type_="check")
    op.drop_constraint(op.f("ck_activity_load_ftp_source"), "activity", type_="check")
    op.drop_column("activity", "load_ftp_source")
    op.drop_column("activity", "load_ftp")
