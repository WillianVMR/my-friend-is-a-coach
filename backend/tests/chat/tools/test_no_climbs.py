"""No tool of the coach returns anything of an activity's climbs or of its gradients (the
activity's page, part 3)."""

import typing

from app.api.recording import ClimbRow, Recording, RecordingClimbs
from app.chat.tools import TOOLS
from tests.chat.tools.test_every_tool import every_field, models_below


def test_no_tool_has_a_field_of_the_climbs() -> None:
    """The page of an activity lists its climbs and its gradients with its recording
    (`GET /activities/{id}/recording`). None of it leaves the machine: no tool gains a field
    (the athlete's pick 8.6)."""
    theirs = set(models_below(Recording))
    assert theirs >= {RecordingClimbs, ClimbRow}

    for name, tool in TOOLS.items():
        assert not theirs & set(models_below(typing.get_type_hints(tool.run)["return"])), name
    named = {path.rsplit(".", 1)[-1] for path in every_field()}
    assert not named & {
        "climbs",
        "gain_m",
        "gradient_percent",
        "climb_rate_m_per_h",
        "from_altitude_m",
        "to_altitude_m",
        "min_length_m",
        "min_gradient_percent",
        "gradient_window_m",
        "start_distance_m",
        "end_distance_m",
    }
