"""The made-up answers the frontend is tested against are answers this API can give.

Nothing generates the frontend's types from the OpenAPI document (spec 16): they
are written by hand. What keeps the two sides together is a handful of made-up
answers in `frontend/src/test/examples`. The frontend's tests and its type check
run against them, and this test says each one is exactly what its route's
response model would send: no field missing, none added, every value of the
right kind.
"""

import json
import os
from pathlib import Path
from types import ModuleType

import pytest
from pydantic import BaseModel

from app.api import activities, athlete, calendar, stats, sync

EXAMPLES = Path(__file__).resolve().parents[3] / "frontend" / "src" / "test" / "examples"

MODELS: dict[str, type[BaseModel]] = {
    "stats-load.json": stats.LoadSeries,
    "stats-power-curve.json": stats.PowerCurve,
    "stats-data-check.json": stats.DataCheck,
    "stats-data-check-power-curve.json": stats.PowerCurveCheck,
    # The sync routes the frontend calls. The history import is not one of them yet.
    "sync-status.json": sync.SyncStatus,
    "sync-run.json": sync.SyncRun,
    "sync-streams.json": sync.StreamsBatch,
    "calendar.json": calendar.Calendar,
    "activity.json": activities.ActivityDetail,
    "athlete-thresholds.json": athlete.Thresholds,
    "athlete-thresholds-intervals.json": athlete.IntervalsThresholds,
}


def _examples() -> Path:
    if not EXAMPLES.is_dir():
        # A container that mounts only the backend has no frontend to read.
        # CI checks out the whole repository, so there it is an error.
        if os.environ.get("CI"):
            pytest.fail(f"The frontend's examples are missing: {EXAMPLES}")
        pytest.skip("the frontend sources are not here")
    return EXAMPLES


@pytest.mark.parametrize("name", sorted(MODELS))
def test_an_example_is_what_the_route_would_send(name: str) -> None:
    text = (_examples() / name).read_text()

    sent = MODELS[name].model_validate_json(text, strict=True).model_dump(mode="json")

    assert sent == json.loads(text)


def test_every_example_has_a_model() -> None:
    assert sorted(path.name for path in _examples().glob("*.json")) == sorted(MODELS)


@pytest.mark.parametrize("screen", [stats, calendar, activities, athlete])
def test_every_route_the_screens_read_has_an_example(
    screen: ModuleType,
) -> None:
    answered = {route.response_model for route in screen.router.routes}

    assert answered <= set(MODELS.values())
