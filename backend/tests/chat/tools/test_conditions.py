"""The coach is told nothing of a workout's conditions (spec 4.1 and 15). Every row and number
here is made up."""

import typing
from datetime import UTC, datetime

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.api.activities import (
    ActivityConditions,
    ConditionMark,
    SaidConditions,
    read_activity,
)
from app.chat.tools import TOOLS
from app.db.models import ActivityCheckIn, Athlete
from app.db.models import ActivityConditions as Said
from app.methodology.loader import Installed
from tests.chat.tools.test_every_tool import every_field, models_below
from tests.chat.tools.world import RIDE_DAY, Rows, add, call, keys_and_values


def test_no_tool_has_a_field_of_a_workouts_conditions() -> None:
    """The page of an activity answers its temperature, its altitude and the athlete's marks
    (`conditions` of `GET /activities/{id}`): naming any in a tool is the athlete's decision."""
    theirs = set(models_below(ActivityConditions))
    assert theirs == {ActivityConditions, ConditionMark, SaidConditions}

    for name, tool in TOOLS.items():
        assert not theirs & set(models_below(typing.get_type_hints(tool.run)["return"])), name
    # A mark's `removed` is left out of the names: a draft of sessions has one of its own.
    named = {path.rsplit(".", 1)[-1] for path in every_field()}
    assert not named & {
        "conditions",
        "average_temp",
        "average_weather_temp",
        "average_altitude",
        "temperature_c",
        "temperature_source",
        "altitude_m",
        "hot",
        "at_altitude",
        "marked",
    }


@pytest.mark.db
def test_a_marked_ride_is_given_as_it_was_before_it_was_marked(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    ride = add(
        engine,
        rows.athlete_id,
        RIDE_DAY,
        "22:30",
        intervals_id="i7770002",
        sport="bike",
        type="Ride",
        average_temp=33.625,
        average_weather_temp=31.375,
        average_altitude=2345.625,
    )

    def told() -> list[object]:
        return [
            call(engine, installed, rows.athlete_id, TOOLS[name], arguments)
            for name, arguments in (
                ("get_activity", {"activity_id": str(ride)}),
                ("get_week", {"day": RIDE_DAY.isoformat()}),
            )
        ]

    before = told()
    with Session(engine) as session, session.begin():
        session.add(
            Said(
                activity_id=ride,
                hot=True,
                at_altitude=True,
                temperature_c=37,
                said_at=datetime(2027, 1, 13, 12, 0, tzinfo=UTC),
            )
        )

    assert told() == before
    values = [value for one in before for _, value in keys_and_values(one)]
    for stored in (33.625, 34, 31.375, 31, 2345.625, 2346):
        assert stored not in [one for one in values if isinstance(one, int | float)]


@pytest.mark.db
def test_a_ride_marked_hot_by_its_check_in_is_given_as_it_was_before(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    """Heat among a check-in's reasons marks the ride hot on its page. No tool gives that mark:
    `get_activity` gives the reasons themselves (`check_in`), and nothing else is told
    otherwise (spec 15.3)."""
    ride = add(
        engine,
        rows.athlete_id,
        RIDE_DAY,
        "22:30",
        intervals_id="i7770003",
        sport="bike",
        type="Ride",
        average_temp=33.625,
    )

    def told() -> list[dict[str, object]]:
        return [
            call(engine, installed, rows.athlete_id, TOOLS[name], arguments)
            for name, arguments in (
                ("get_activity", {"activity_id": str(ride)}),
                ("get_week", {"day": RIDE_DAY.isoformat()}),
            )
        ]

    before = told()
    with Session(engine) as session, session.begin():
        session.add(
            ActivityCheckIn(
                activity_id=ride,
                effort=None,
                feel="poor",
                reasons=["heat"],
                answered_at=datetime(2027, 1, 13, 12, 0, tzinfo=UTC),
            )
        )
    with Session(engine) as session:
        athlete = session.get(Athlete, rows.athlete_id)
        assert athlete is not None
        shown = read_activity(session, athlete, ride)
    assert shown is not None
    assert (shown.conditions.hot.marked, shown.conditions.hot.by) == (True, "check_in")

    (activity, week), (activity_before, week_before) = told(), before
    assert activity.pop("check_in") == {
        "effort": None,
        "effort_min": 1,
        "effort_max": 10,
        "feel": "poor",
        "reasons": ["heat"],
    }
    assert activity_before.pop("check_in") is None
    assert (activity, week) == (activity_before, week_before)
