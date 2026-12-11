"""A session the coach wrote, stored and read back (step C4 of the coach, migration 0033).

Every number is made up: an FTP of 250 W, an LTHR of 160 bpm, a threshold pace of
300 s/km and a CSS of 100 s/100 m.
"""

from datetime import date, time

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.athlete.week import week_of
from app.db.models import Plan
from app.db.models import PlannedSession as PlannedSessionRow
from app.planner.model import Snapshot
from app.planner.plan import title_of
from app.planner.store import levels_last_planned, row_values, session_values
from app.planner.written import build, parse_session
from tests.db.test_plan import NEXT_MONDAY, a_session, a_stored_week
from tests.planner.week_inputs import polarized

pytestmark = pytest.mark.db

SNAPSHOT = Snapshot(ftp=250.0, lthr=160.0, threshold_pace=300.0, css=100.0)

# A swim the coach wrote: 4 x (100 m at CSS - 2 to + 2 s, 20 s easy), on a Wednesday.
WRITTEN = build(
    parse_session(
        {
            "day": date(2027, 2, 3).isoformat(),
            "start": "06:30",
            "sport": "swim",
            "environment": "pool",
            "title": "Hundreds at CSS",
            "purpose": "Pace work the athlete asked for.",
            "steps": [
                {
                    "repeat": 4,
                    "steps": [
                        {"kind": "work", "metres": 100, "anchor": "css", "range": [-2, 2]},
                        {"kind": "recovery", "seconds": 20, "anchor": "css", "range": [10, 20]},
                    ],
                }
            ],
        }
    ),
    snapshot=SNAPSHOT,
)


def test_the_title_of_a_written_session_is_its_own() -> None:
    # The file's templates are not looked at: a written session has none.
    assert title_of(polarized(), WRITTEN) == "Hundreds at CSS"


def test_a_written_session_is_stored_and_read_back_equal(engine: Engine) -> None:
    values = row_values(WRITTEN, title_of(polarized(), WRITTEN))
    assert (values["template_id"], values["level"], values["title"], values["purpose"]) == (
        None,
        None,
        "Hundreds at CSS",
        "Pace work the athlete asked for.",
    )
    with Session(engine) as session, session.begin():
        week = a_stored_week(session)
        session.add(PlannedSessionRow(plan_week_id=week.id, origin="coach", **values))

    with Session(engine) as session:
        row = session.scalars(select(PlannedSessionRow)).one()
        (read,) = session_values([row])

    assert read == WRITTEN
    assert (row.origin, row.start_time, row.seconds) == ("coach", time(6, 30), WRITTEN.seconds)
    # Each 100 m at CSS + 0 s takes 100 s, and 20 s easy after it: 4 x 120 s.
    assert row.seconds == 480


def test_the_levels_last_planned_pass_a_written_key_session_over(engine: Engine) -> None:
    # A written key session has no template and no level to climb from: the levels read
    # the template's key session beside it, at its level 2, and nothing of the coach's.
    key = {"is_key": True, "reason": "key", "category": "moderate"}
    with Session(engine) as session, session.begin():
        week = a_stored_week(session)
        session.add(a_session(week, template_id="made_up_threshold", level=2, **key))
        session.add(
            a_session(
                week,
                local_date=date(2027, 2, 5),
                template_id=None,
                origin="coach",
                title="Coach's threshold",
                purpose="Threshold work the athlete asked for.",
                **key,
            )
        )
        athlete_id = session.get_one(Plan, week.plan_id).athlete_id

    with Session(engine) as session:
        levels = levels_last_planned(session, athlete_id, week_of(NEXT_MONDAY), polarized())

    assert levels == {"made_up_threshold": 2}
