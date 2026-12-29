"""A benchmark ride put in a week, through the routes (step B2).

On the made-up week of `tests.editing.stored_week`: of the bike alone, made on an FTP of
250 W, from Monday 18 to Sunday 24 January 2027, read on Wednesday the 13th. The athlete's
FTP was 230 W when the series was started, so its steady part is ridden at 161 W (70%), and
is 270 W now, which the page never says.
"""

import dataclasses
from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.db.models import Athlete, Threshold
from app.editing.commands import SENTENCES, AddSession
from app.editing.store import CommandsRefused, preview_change
from app.main import create_app
from app.methodology.loader import Installed
from tests.conftest import TEST_PASSWORD, make_settings
from tests.editing.stored_week import NOW, StoredWeek, a_stored_week, polarized
from tests.strategies import shipped_threshold_tests

pytestmark = pytest.mark.db

V1 = "/api/v1"
MONDAY = "2027-01-18"
OFFER = {
    "id": "benchmark_ride",
    "name": "Benchmark ride",
    "sport": "bike",
    "key": False,
    "levels": None,
    "lengths": None,
}
ADD = {
    "type": "add_session",
    "day": "2027-01-22",
    "start": "17:30",
    "template": "benchmark_ride",
    "level": None,
    "seconds": None,
}


@pytest.fixture
def api(migrated_database: str) -> Iterator[TestClient]:
    app = create_app(make_settings(database_url=migrated_database))
    app.state.clock = lambda: NOW
    app.state.methodologies = Installed([polarized()])
    with TestClient(app) as client:
        assert client.post(f"{V1}/auth/login", json={"password": TEST_PASSWORD}).is_success
        yield client


@pytest.fixture
def week(engine: Engine) -> StoredWeek:
    return a_stored_week(engine)


def confirmed(engine: Engine, week: StoredWeek, kind: str, value: int, day: date) -> None:
    with Session(engine) as session, session.begin():
        session.add(
            Threshold(
                athlete_id=week.athlete_id,
                sport="bike",
                kind=kind,
                value=value,
                source="manual",
                valid_from=day,
                confirmed_at=NOW,
            )
        )


@pytest.fixture
def series(api: TestClient, engine: Engine, week: StoredWeek) -> None:
    confirmed(engine, week, "ftp", 230, date(2027, 1, 1))
    confirmed(engine, week, "lthr", 160, date(2027, 1, 1))
    assert api.post(f"{V1}/benchmarks/series").is_success
    confirmed(engine, week, "ftp", 270, date(2027, 1, 13))


def said(response: Any) -> dict[str, Any]:
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def options(api: TestClient) -> dict[str, Any]:
    return said(api.get(f"{V1}/commands/options", params={"week_start": MONDAY}))


def apply(api: TestClient, command: dict[str, Any]) -> dict[str, Any]:
    body = {"week_start": MONDAY, "commands": [command]}
    shown = said(api.post(f"{V1}/commands/preview", json=body))
    return said(api.post(f"{V1}/commands/apply", json={**body, "token": shown["token"]}))


def the_ride(answer: dict[str, Any]) -> dict[str, Any]:
    (found,) = [one for one in answer["week"]["sessions"] if one["title"] == "Benchmark ride"]
    ride: dict[str, Any] = found
    return ride


def page(api: TestClient, session_id: str) -> dict[str, Any]:
    return said(api.get(f"{V1}/plan/sessions/{session_id}"))


def test_with_no_series_none_is_offered_nor_taken(api: TestClient, week: StoredWeek) -> None:
    assert OFFER not in options(api)["templates"]

    refused = api.post(f"{V1}/commands/preview", json={"week_start": MONDAY, "commands": [ADD]})
    assert (refused.status_code, refused.json()["detail"]) == (422, SENTENCES["no_such_template"])


def test_one_is_added_and_its_page_says_its_own_watts(
    api: TestClient, week: StoredWeek, series: None
) -> None:
    assert options(api)["templates"][-1] == OFFER

    ride = the_ride(apply(api, ADD))

    assert (ride["key"], ride["level"], ride["seconds"]) == (False, None, 4_500)
    assert (ride["origin"], ride["locked"], ride["environment"]) == ("manual", True, "trainer")
    shown = page(api, ride["id"])
    assert shown["benchmark"] == {
        "steady_w": 161,
        "ftp_w": 230,
        "about": (
            "A benchmark ride: the same watts each time, so your heart rate at that power"
            " can be compared over months."
        ),
        "why_its_ftp": (
            "Its watts come from the FTP its series was started with, which may not be your"
            " FTP today."
        ),
    }
    # 50 to 60% of 230 W is 115 to 138, 45 to 55% is 103.5 to 126.5, 104 to 127.
    assert shown["text"] == ("Warm-up\n- 10m 115-138w\n\n- 1h 161w\n\nCool-down\n- 5m 104-127w")
    assert shown["snapshot"]["ftp"] == 230.0
    assert [one["percent"] for one in shown["steps"]] == [[50, 60], [70, 70], [45, 55]]


def test_any_other_session_is_none(api: TestClient, week: StoredWeek, series: None) -> None:
    for one in week.ids:
        assert page(api, str(one))["benchmark"] is None


def test_a_stored_one_stands_whatever_becomes_of_the_series_and_the_thresholds(
    api: TestClient, week: StoredWeek, series: None
) -> None:
    ride = the_ride(apply(api, ADD))
    before = page(api, ride["id"])
    assert api.post(f"{V1}/benchmarks/series/end").is_success

    after = apply(api, {"type": "apply_threshold"})

    # The week is on 270 W now, and the benchmark on its series' 230 W still.
    assert page(api, ride["id"]) == before
    others = [one for one in after["week"]["sessions"] if one["id"] != ride["id"]]
    assert {page(api, one["id"])["snapshot"]["ftp"] for one in others} == {270.0}
    assert OFFER not in options(api)["templates"]


def test_a_changed_benchmarks_file_offers_none_and_refuses_no_edit(
    api: TestClient, week: StoredWeek, series: None
) -> None:
    ride = the_ride(apply(api, ADD))
    app: Any = api.app
    loaded = app.state.benchmarks
    # Another session of the same id: ridden outdoors.
    changed = loaded.ride.model_copy(update={"environment": "outdoor"})
    file = loaded.file.model_copy(update={"benchmarks": (changed,)})
    app.state.benchmarks = dataclasses.replace(loaded, file=file)

    found = options(api)

    assert found["refused"] is None
    assert OFFER not in found["templates"]
    moved = apply(
        api,
        {"type": "move_session", "session": ride["id"], "day": "2027-01-18", "start": "17:30"},
    )
    assert the_ride(moved)["day"] == MONDAY
    assert page(api, ride["id"])["benchmark"]["steady_w"] == 161


def test_a_reader_that_gives_no_benchmarks_takes_none(
    api: TestClient, engine: Engine, week: StoredWeek, series: None
) -> None:
    """The coach's tools and the engine's changes read the week so: neither adds one."""
    command = AddSession(
        date(2027, 1, 22), NOW.time().replace(tzinfo=None), "benchmark_ride", None, None
    )
    with Session(engine) as session, pytest.raises(CommandsRefused) as refused:
        preview_change(
            session,
            session.get_one(Athlete, week.athlete_id),
            Installed([polarized()]),
            shipped_threshold_tests(),
            NOW,
            date(2027, 1, 18),
            [command],
        )
    assert refused.value.refusal.case == "no_such_template"
