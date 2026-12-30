"""No tool of the coach returns anything of an activity's route (the activity's page, part
4)."""

import typing

from app.api.route import ActivityRoute, RouteClimb
from app.chat.tools import TOOLS
from tests.chat.tools.test_every_tool import every_field, models_below


def test_no_tool_has_a_field_of_the_route() -> None:
    """The page of an activity asks for its route by itself (`GET /activities/{id}/route`), and
    a shape can be recognised by who knows the area. None of it leaves the machine for the
    provider, no position least of all, nor whether there is a route to ask for."""
    theirs = set(models_below(ActivityRoute))
    assert theirs == {ActivityRoute, RouteClimb}

    for name, tool in TOOLS.items():
        assert not theirs & set(models_below(typing.get_type_hints(tool.run)["return"])), name
    named = {path.rsplit(".", 1)[-1] for path in every_field()}
    # The rest of its fields are names any answer may have.
    own = {
        *("east_m", "north_m", "latitude_deg", "longitude_deg"),
        *("width_m", "height_m", "first_point", "last_point"),
    }
    assert own < set(ActivityRoute.model_fields)
    assert not named & {*own, "shares_the_points", "route_offered"}
