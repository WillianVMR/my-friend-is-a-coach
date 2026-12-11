"""What the plan's routes answer of a marker goal read beside an A event (step 17 of stage
3, part 2, rulings 2, 4 and 5).

On the made-up weeks of `tests.editing.test_store_marker_event`: the week of Monday 18 to
Sunday 24 January 2027 of the bike alone with the shipped Polarized file, whose plan's copy
holds an A event and the FTP goal it read beside it, the week stored with the phase each
test names. Every value expected is worked out by hand beside its test.
"""

from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.main import create_app
from app.methodology.loader import Installed
from app.planner import focus
from tests.api.test_plan_marker import APPLY, LEFT_OUT, PREVIEW, Clock, the_week
from tests.conftest import TEST_PASSWORD, make_settings
from tests.editing.stored_week import NOW, polarized
from tests.editing.test_store_marker_event import LATER_GOAL, TEST_WEEK_GOAL, stored_week


@pytest.fixture
def api(migrated_database: str) -> Iterator[TestClient]:
    app = create_app(make_settings(database_url=migrated_database))
    app.state.clock = Clock(NOW)
    app.state.methodologies = Installed([polarized()])
    with TestClient(app) as client:
        assert client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
        yield client


LAST_WEEKS = "The test was left out: its week is in the last weeks before your event."


@pytest.mark.db
def test_a_week_of_the_block_in_the_build_says_its_focus(api: TestClient, engine: Engine) -> None:
    stored_week(
        engine, phase="build", event_day=date(2027, 2, 28), goal_day=LATER_GOAL, with_test=False
    )

    week = the_week(api)

    assert (week["focus"], week["test"]) == ("bike", None)


@pytest.mark.db
def test_a_week_of_the_block_in_the_taper_says_no_focus(api: TestClient, engine: Engine) -> None:
    stored_week(
        engine, phase="taper", event_day=date(2027, 2, 28), goal_day=LATER_GOAL, with_test=False
    )

    assert the_week(api)["focus"] is None


@pytest.mark.db
def test_a_test_week_in_the_build_says_its_test_planned_or_left_out(
    api: TestClient, engine: Engine
) -> None:
    stored_week(
        engine, phase="build", event_day=date(2027, 2, 28), goal_day=TEST_WEEK_GOAL, with_test=True
    )

    week = the_week(api)

    assert (week["focus"], week["test"]) == (
        "bike",
        {"marker": "ftp", "planned": True, "sentence": None},
    )


@pytest.mark.db
def test_a_test_week_in_the_build_without_its_test_says_it_left_out(
    api: TestClient, engine: Engine
) -> None:
    stored_week(
        engine,
        phase="build",
        event_day=date(2027, 2, 28),
        goal_day=TEST_WEEK_GOAL,
        with_test=False,
    )

    assert the_week(api)["test"] == {"marker": "ftp", "planned": False, "sentence": LEFT_OUT}


@pytest.mark.db
@pytest.mark.parametrize(
    ("phase", "event_day"),
    [
        # A taper week, the event on Sunday 7 February.
        pytest.param("taper", date(2027, 2, 7), id="taper"),
        # The event's own week, the event on Sunday the 24th, whatever the phase stored.
        pytest.param("build", date(2027, 1, 24), id="the event's week"),
    ],
)
def test_a_test_week_in_the_last_weeks_says_so(
    api: TestClient, engine: Engine, phase: str, event_day: date
) -> None:
    stored_week(engine, phase=phase, event_day=event_day, goal_day=TEST_WEEK_GOAL, with_test=False)

    week = the_week(api)

    assert (week["focus"], week["test"]) == (
        None,
        {"marker": "ftp", "planned": False, "sentence": LAST_WEEKS},
    )
    assert focus.TEST_IN_LAST_WEEKS == LAST_WEEKS


@pytest.mark.db
def test_an_edited_test_week_in_the_last_weeks_still_says_so(
    api: TestClient, engine: Engine
) -> None:
    week = stored_week(
        engine, phase="taper", event_day=date(2027, 2, 7), goal_day=TEST_WEEK_GOAL, with_test=False
    )
    body = {
        "week_start": "2027-01-18",
        "commands": [{"type": "delete_session", "session": str(week.short_intervals)}],
    }
    preview = api.post(PREVIEW, json=body)
    assert preview.status_code == 200, preview.text
    applied = api.post(APPLY, json={**body, "token": preview.json()["token"]})
    assert applied.status_code == 200, applied.text

    answer = the_week(api)

    assert answer["edited"] is True
    assert answer["test"] == {"marker": "ftp", "planned": False, "sentence": LAST_WEEKS}
    assert applied.json()["week"]["test"] == answer["test"]
