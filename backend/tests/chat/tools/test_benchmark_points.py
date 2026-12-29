"""No tool of the coach says anything of the benchmark rides done, as Statistics compares them
(step B3). A file of its own beside `test_benchmark.py`, which holds the same of the ride and
of its series.
"""

import typing

from pydantic import BaseModel

from app.adaptation import benchmarks
from app.api.benchmarks import BenchmarkNamed
from app.api.stats_benchmarks import BenchmarkPoint, BenchmarkPoints, BenchmarkSeriesPoints
from app.chat.tools import TOOLS
from tests.chat.tools.test_every_tool import every_field, models_below

THEIRS: set[type[BaseModel]] = {
    BenchmarkPoints,
    BenchmarkSeriesPoints,
    BenchmarkPoint,
    BenchmarkNamed,
}
# The fields whose names say nothing of a benchmark done. Two tools give a `series` of loads.
OF_ANYTHING = {"id", "activity_id", "session_id", "started_on", "temperature_c", "series"}
FIELDS = {name for model in THEIRS - {BenchmarkNamed} for name in model.model_fields} - OF_ANYTHING


def test_no_tool_has_a_model_or_a_field_of_the_benchmarks_done() -> None:
    assert set(models_below(BenchmarkPoints)) == THEIRS
    assert {
        "steady_heart_rate_bpm",
        "steady_decoupling_percent",
        "held_w",
        "held_within_percent",
        "on_the_line",
        "left_off",
        "ridden_on",
        "effort_given",
        "no_series",
    } <= FIELDS

    for name, tool in TOOLS.items():
        assert not THEIRS & set(models_below(typing.get_type_hints(tool.run)["return"])), name
    named = {path.rsplit(".", 1)[-1] for path in every_field()}
    assert not named & FIELDS


def test_no_tool_tells_the_coach_why_one_is_off_the_line() -> None:
    said = (
        benchmarks.NOT_ON_THE_TRAINER,
        benchmarks.CUT_SHORT,
        benchmarks.OTHER_WATTS,
        benchmarks.NO_SERIES,
    )
    for spec in TOOLS.specs:
        assert not [one for one in said if one in str(spec)], spec.name
