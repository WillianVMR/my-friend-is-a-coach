"""The coach is told nothing of the log of the marked workouts, nor of the athlete's two
numbers (spec 4.3 and 15). Every row and number here is made up."""

import typing

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.api.athlete import Profile
from app.api.marked import MarkedSessions
from app.api.stats_conditions import ConditionsLog, LoggedMark, MarkedCount, MarkedSession
from app.api.stats_weeks import (
    Compliance,
    ComplianceWeek,
    Distribution,
    DistributionWeek,
    Volume,
    VolumeWeek,
)
from app.chat.tools import TOOLS
from app.db.models import Athlete
from app.methodology.loader import Installed
from tests.chat.tools.test_every_tool import every_field, models_below
from tests.chat.tools.world import RIDE_DAY, Rows, add, call, keys_and_values


def test_no_tool_has_a_model_or_a_field_of_the_log() -> None:
    theirs = set(models_below(ConditionsLog))
    assert theirs == {ConditionsLog, LoggedMark, MarkedCount, MarkedSession}
    theirs |= {MarkedSessions, Volume, VolumeWeek, Compliance, ComplianceWeek}
    # The profile is read by `get_athlete_state`, which names its own fields.
    theirs |= {Distribution, DistributionWeek, Profile}

    for name, tool in TOOLS.items():
        assert not theirs & set(models_below(typing.get_type_hints(tool.run)["return"])), name
    named = {path.rsplit(".", 1)[-1] for path in every_field()}
    assert not named & {
        "hot_from_c",
        "altitude_from_m",
        "days_14",
        "days_28",
        "marked",
        "hot",
        "at_altitude",
        "after_altitude",
        "heart_rate_note",
    }


@pytest.mark.db
def test_the_athletes_numbers_and_what_they_mark_change_nothing_the_coach_is_told(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    ride = add(
        engine,
        rows.athlete_id,
        RIDE_DAY,
        "22:30",
        intervals_id="i7770004",
        sport="bike",
        type="Ride",
        average_temp=33.625,
        average_altitude=2345.625,
    )

    def told() -> list[object]:
        return [
            call(engine, installed, rows.athlete_id, TOOLS[name], arguments)
            for name, arguments in (
                ("get_athlete_state", {}),
                ("get_activity", {"activity_id": str(ride)}),
                ("get_week", {"day": RIDE_DAY.isoformat()}),
            )
        ]

    before = told()
    with Session(engine) as session, session.begin():
        athlete = session.get_one(Athlete, rows.athlete_id)
        athlete.hot_from_c, athlete.altitude_from_m = 27, 1777

    assert told() == before
    values = [value for one in before for _, value in keys_and_values(one)]
    assert 1777 not in values
