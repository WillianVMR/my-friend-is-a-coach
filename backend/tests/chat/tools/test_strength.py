"""The coach is told nothing of what tells strength apart in a week's volume (spec 4.3 and
15). Every row and number here is made up."""

import typing

import pytest
from sqlalchemy import Engine

from app.api.stats_weeks import Volume
from app.chat.tools import TOOLS
from app.methodology.loader import Installed
from tests.chat.tools.test_every_tool import every_field, models_below
from tests.chat.tools.world import RIDE_DAY, Rows, add, call, keys_and_values


def test_no_tool_has_a_field_of_strength_or_of_the_volume() -> None:
    """No tool returns the hours by sport of `GET /stats/volume`, nor a part of it named
    `strength`: naming either in a tool is the athlete's decision."""
    theirs = set(models_below(Volume))

    for name, tool in TOOLS.items():
        assert not theirs & set(models_below(typing.get_type_hints(tool.run)["return"])), name
    assert not {path for path in every_field() if path.endswith(".strength")}


@pytest.mark.db
def test_the_week_gives_a_strength_session_as_it_did(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    lifted = add(
        engine,
        rows.athlete_id,
        RIDE_DAY,
        "22:30",
        intervals_id="i7770001",
        sport="other",
        type="WeightTraining",
        name="Made-up session",
        moving_seconds=2400,
        intervals_load=14,
    )

    week = call(
        engine, installed, rows.athlete_id, TOOLS["get_week"], {"day": RIDE_DAY.isoformat()}
    )

    (given,) = [one for day in week["days"] for one in day["done"] if one["id"] == str(lifted)]
    assert (given["sport"], given["type"]) == ("other", "WeightTraining")
    # Its type is sent as before; no key and no value names a part `strength`.
    assert "strength" not in {
        one for pair in keys_and_values(week) for one in pair if isinstance(one, str)
    }
