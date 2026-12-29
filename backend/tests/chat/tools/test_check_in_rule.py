"""What the coach learns of a check-in (the weekly rule on an effort, spec 13.2 and 15.3): from
a stored weekly report, that a key session was rated 9 or 10 and does not count, and nothing
else. Every ride and answer here is made up.
"""

from datetime import UTC, datetime

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.adaptation.store import Written
from app.chat.tools.adaptation_report import GET_ADAPTATION_REPORT
from app.db.models import ActivityCheckIn, Athlete
from app.methodology.loader import Installed
from tests.adaptation.test_report_store import MONDAY, TUESDAY, an_athlete, run
from tests.adaptation.test_weekly_reads import SHORT, a_week, key, ridden
from tests.chat.tools.world import call, keys_and_values

pytestmark = pytest.mark.db


def a_report_of_a_ride_rated(engine: Engine, athlete: Athlete, effort: int) -> None:
    """The week judged with Tuesday's intervals ridden as planned and rated, and its report."""
    a_week(engine, athlete, MONDAY, (key(TUESDAY, level=1), SHORT))
    ride = ridden(engine, athlete, TUESDAY)
    with Session(engine) as session, session.begin():
        session.add(
            ActivityCheckIn(
                activity_id=ride,
                effort=effort,
                feel="weak",
                reasons=["slept_badly", "ill"],
                answered_at=datetime(2027, 1, 13, 12, 0, tzinfo=UTC),
            )
        )
    assert isinstance(run(engine), Written)


@pytest.mark.parametrize("effort", [9, 10])
def test_the_report_says_a_session_was_rated_hard_and_no_value_of_the_answer(
    engine: Engine, installed: Installed, effort: int
) -> None:
    athlete = an_athlete(engine)
    a_report_of_a_ride_rated(engine, athlete, effort)

    told = call(engine, installed, athlete.id, GET_ADAPTATION_REPORT, {"week": None})

    (template,) = [one for one in told["changes"] if one["part"] == "template"]
    (one,) = template["run"]
    # A 9 and a 10 are told alike: the outcome's code, and no field beside it.
    assert set(one) == {"session_id", "day", "outcome"}
    assert (one["outcome"], template["counted"], template["rule"]) == ("rated_hard", 0, "holds")
    found = list(keys_and_values(told))
    assert not {key for key, _ in found} & {"check_in", "effort", "feel", "reasons"}
    assert not {value for _, value in found if isinstance(value, str)} & {
        "weak",
        "slept_badly",
        "ill",
    }
    assert effort not in [value for _, value in found if not isinstance(value, dict | list)]
