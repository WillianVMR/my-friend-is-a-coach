"""The coach is told nothing of what the athlete took during a workout, nor of how their gut
felt (spec 10.7 and 15.3). Every row and number here is made up."""

import typing
from datetime import UTC, datetime, time

import pytest
from pydantic import BaseModel
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.api.check_in import CheckInSent, FuelAnswer, FuelGroup, FuelSent
from app.chat.tools import TOOLS
from app.db.models import ActivityCheckIn
from app.methodology.loader import Installed
from tests.api.made_up_plans import Made, ftp_step, store_plan
from tests.chat.tools.test_every_tool import every_field, models_below
from tests.chat.tools.world import LAST_MONDAY, RIDE_DAY, Rows, call, keys_and_values

NAMED = {
    "carbs_g",
    "gut",
    "taken_g_per_hour",
    "carbs_min",
    "carbs_max",
    "gut_min",
    "gut_max",
}
# The ride moved for an hour, so what was taken an hour is the grams themselves.
CARBS_G, GUT = 1777, 7


def test_no_tool_has_a_field_of_what_was_taken() -> None:
    """The page of an activity keeps it with the check-in (`/activities/{id}/check-in`).
    Naming any of it in a tool is the athlete's decision."""
    theirs: set[type[BaseModel]] = {FuelGroup, FuelAnswer, FuelSent, CheckInSent}
    assert {FuelGroup, FuelAnswer} <= set(models_below(FuelGroup))
    named_there = {name for model in (FuelGroup, FuelAnswer) for name in model.model_fields}
    assert named_there - {"answer", "target"} == NAMED

    for name, tool in TOOLS.items():
        assert not theirs & set(models_below(typing.get_type_hints(tool.run)["return"])), name
    assert not {path.rsplit(".", 1)[-1] for path in every_field()} & NAMED


@pytest.mark.db
def test_a_paired_workout_with_a_log_is_read_with_none_of_it(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    step = ftp_step("work", 3600, (0.56, 0.75), (140, 188))
    (planned,) = store_plan(
        engine,
        rows.athlete_id,
        LAST_MONDAY,
        [Made(RIDE_DAY, time(7, 0), "A made-up ride", 60.0, step)],
        made_at=datetime(2027, 1, 10, 12, 0, tzinfo=UTC),
    )

    def told() -> list[object]:
        return [
            call(engine, installed, rows.athlete_id, TOOLS[tool], arguments)
            for tool, arguments in (
                ("get_planned_session", {"session_id": str(planned)}),
                ("get_activity", {"activity_id": str(rows.ride_id)}),
            )
        ]

    before = told()
    with Session(engine) as session, session.begin():
        session.add(
            ActivityCheckIn(
                activity_id=rows.ride_id,
                carbs_g=CARBS_G,
                gut=GUT,
                answered_at=datetime(2027, 1, 12, 12, 0, tzinfo=UTC),
            )
        )
    after = told()

    # The two are paired, and each answers exactly what it did with no log.
    session_told, activity_told = after
    assert str(rows.ride_id) in [value for _, value in keys_and_values(session_told)]
    assert str(planned) in [value for _, value in keys_and_values(activity_told)]
    assert after == before
    found = [pair for one in after for pair in keys_and_values(one)]
    assert not {key for key, _ in found} & NAMED
    assert CARBS_G not in [value for _, value in found if not isinstance(value, dict | list)]
