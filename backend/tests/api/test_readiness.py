"""Readiness on the Calendar (spec 8.7, 4.1 and 16; step 4 of stage 4).

Every wellness day is made up: the history of `tests.athlete.test_recovery`, whose bands
are worked out by hand there, laid on the days before Tuesday 1 December 2026, today
for the athlete (noon in São Paulo). With today's resting heart rate at 52 its recent
mean is 51.25, above the band's top of 51: amber, by resting heart rate alone.
"""

import json
import math
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event
from sqlalchemy.orm import Session

from app.chat.tool import ToolContext
from app.chat.tools.week import GET_WEEK
from app.db.models import Athlete, WellnessDay
from app.main import create_app
from tests.accounts import second_athlete
from tests.athlete.test_recovery import Values, history
from tests.chat.tools.test_week import as_the_tool
from tests.conftest import TEST_PASSWORD, make_settings
from tests.strategies import shipped_threshold_tests

pytestmark = pytest.mark.db

CALENDAR = "/api/v1/calendar"
NOW = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
TODAY = date(2026, 12, 1)
YESTERDAY = date(2026, 11, 30)
TODAYS_WEEK = {"from": "2026-12-01", "to": "2026-12-01"}
DECEMBER = {"from": "2026-12-01", "to": "2026-12-31"}
A_WEEK_BEFORE = {"from": "2026-11-25", "to": "2026-11-25"}


@pytest.fixture
def api(migrated_database: str) -> Iterator[TestClient]:
    app = create_app(make_settings(database_url=migrated_database))
    app.state.clock = lambda: NOW
    with TestClient(app) as client:
        assert client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
        yield client


@pytest.fixture
def athlete(engine: Engine) -> Athlete:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        athlete = Athlete(name="Made-up Athlete", intervals_athlete_id="i0001")
        session.add(athlete)
    return athlete


def store(engine: Engine, athlete: Athlete, days: dict[int, Values]) -> None:
    """The made-up days, by days before today."""
    with Session(engine) as session, session.begin():
        for back, values in days.items():
            session.add(
                WellnessDay(
                    athlete_id=athlete.id,
                    local_date=TODAY - timedelta(days=back),
                    hrv=values.get("hrv"),
                    resting_hr=values.get("resting_hr"),
                    sleep_seconds=values.get("sleep_seconds"),
                )
            )


def amber_today() -> dict[int, Values]:
    days = history()
    days[0]["resting_hr"] = 52
    return days


def readiness_of(api: TestClient, params: dict[str, str]) -> Any:
    answer = api.get(CALENDAR, params=params)
    assert answer.status_code == 200, answer.text
    return answer.json()["readiness"]


def test_the_calendar_gives_readiness_on_today(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    store(engine, athlete, amber_today())
    assert readiness_of(api, TODAYS_WEEK) == {
        "state": "amber",
        "day": "2026-12-01",
        "of_today": True,
        "signals": [
            {"signal": "hrv", "state": "fine"},
            {"signal": "resting_hr", "state": "flagged"},
            {"signal": "sleep", "state": "fine"},
        ],
        "sentence": "Resting heart rate above your usual range.",
        "label": "Decision support, not a medical judgment.",
    }


def test_a_month_that_holds_today_gives_the_same(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    store(engine, athlete, amber_today())
    assert readiness_of(api, DECEMBER) == readiness_of(api, TODAYS_WEEK)


def test_another_athletes_days_are_not_read(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    other_id = second_athlete(engine, athlete.id)
    with Session(engine) as session:
        other = session.get_one(Athlete, other_id)
    store(engine, other, amber_today())
    assert readiness_of(api, TODAYS_WEEK)["state"] == "no_recent_data"


def test_without_todays_data_readiness_is_from_yesterday(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    days = history()
    del days[0]
    store(engine, athlete, days)
    found = readiness_of(api, TODAYS_WEEK)
    assert (found["day"], found["of_today"]) == ("2026-11-30", False)
    # Yesterday's recent means hold three values each, not enough; its night is fine.
    assert found["state"] == "green"
    assert [one["state"] for one in found["signals"]] == [
        "not_enough_data",
        "not_enough_data",
        "fine",
    ]


def test_with_neither_today_nor_yesterday_there_is_no_recent_data(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    days = history()
    del days[0], days[1]
    store(engine, athlete, days)
    assert readiness_of(api, TODAYS_WEEK) == {
        "state": "no_recent_data",
        "day": None,
        "of_today": False,
        "signals": [
            {"signal": "hrv", "state": "not_enough_data"},
            {"signal": "resting_hr", "state": "not_enough_data"},
            {"signal": "sleep", "state": "not_enough_data"},
        ],
        "sentence": "No wellness data for today or yesterday.",
        "label": "Decision support, not a medical judgment.",
    }


def test_weeks_without_today_have_no_readiness(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    store(engine, athlete, amber_today())
    assert readiness_of(api, A_WEEK_BEFORE) is None
    assert readiness_of(api, {"from": "2026-12-07", "to": "2026-12-07"}) is None


def test_before_the_first_sync_there_is_no_readiness(api: TestClient) -> None:
    assert readiness_of(api, TODAYS_WEEK) is None


@contextmanager
def every_statement() -> Iterator[list[str]]:
    """The statements of every engine, the application's own among them."""
    heard: list[str] = []

    def counted(*args: Any) -> None:
        heard.append(args[2])

    event.listen(Engine, "before_cursor_execute", counted)
    try:
        yield heard
    finally:
        event.remove(Engine, "before_cursor_execute", counted)


def test_readiness_costs_one_query_and_only_when_the_weeks_hold_today(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    store(engine, athlete, amber_today())
    # The first request brings the accounts into their table (spec 5.6); here it has been.
    readiness_of(api, TODAYS_WEEK)
    with every_statement() as without_today:
        assert readiness_of(api, {"from": "2026-12-08", "to": "2026-12-08"}) is None
    with every_statement() as with_today:
        assert readiness_of(api, TODAYS_WEEK) is not None
    assert len(with_today) == len(without_today) + 1
    (wellness,) = [one for one in with_today if "wellness_day" in one]
    assert wellness.lstrip().upper().startswith("SELECT")
    assert not [one for one in without_today if "wellness_day" in one]
    assert all(one.lstrip().upper().startswith("SELECT") for one in with_today)


# --- what the coach reads of it (step 10 of stage 4) ----------------------------------------


def as_the_coach(api: TestClient, engine: Engine, athlete: Athlete, day: str) -> Any:
    """`get_week`'s result as the model reads it, at the same clock as the route."""
    validated = GET_WEEK.arguments.model_validate_json(json.dumps({"day": day}), strict=True)
    with Session(engine) as session:
        context = ToolContext(
            session=session,
            athlete_id=athlete.id,
            now=NOW,
            methodologies=api.app.state.methodologies,  # type: ignore[attr-defined]
            threshold_tests=shipped_threshold_tests(),
        )
        return json.loads(GET_WEEK.run(context, validated).model_dump_json())


def red_today() -> dict[int, Values]:
    # Today's HRV below its band and resting heart rate above it (tests.athlete.test_recovery).
    days = history()
    days[0]["hrv"] = math.exp(3.75)
    days[0]["resting_hr"] = 52
    return days


def leaves(value: Any) -> list[Any]:
    if isinstance(value, dict):
        return [leaf for one in value.values() for leaf in leaves(one)]
    if isinstance(value, list):
        return [leaf for one in value for leaf in leaves(one)]
    return [value]


def keys_of(value: Any) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {key for one in value.values() for key in keys_of(one)}
    if isinstance(value, list):
        return {key for one in value for key in keys_of(one)}
    return set()


@pytest.mark.parametrize(
    ("days", "state"),
    [
        (history, "green"),
        (amber_today, "amber"),
        (red_today, "red"),
        # One day alone: no baseline.
        (lambda: {0: history()[0]}, "not_enough_data"),
        (dict, "no_recent_data"),
    ],
)
def test_the_coachs_week_that_holds_today_gives_readiness_as_the_calendar_does(
    api: TestClient,
    engine: Engine,
    athlete: Athlete,
    days: Callable[[], dict[int, Values]],
    state: str,
) -> None:
    """`get_week` copies the Calendar's readiness on today's week: the verdict, the day judged,
    the sentence and label, and each signal's state, never a value (pick 1a, decided by the
    athlete on 2026-12-18)."""
    store(engine, athlete, days())
    calendar = api.get(CALENDAR, params=TODAYS_WEEK).json()

    found = as_the_coach(api, engine, athlete, "2026-12-01")

    assert found == as_the_tool(calendar)
    assert found["readiness"] == calendar["readiness"]
    assert found["readiness"]["state"] == state
    assert set(found["readiness"]) == {"state", "day", "of_today", "signals", "sentence", "label"}
    assert found["readiness"]["label"] == "Decision support, not a medical judgment."
    # No value of a signal: readiness holds no number at all, and no key would hold one.
    numbers = [
        one
        for one in leaves(found["readiness"])
        if isinstance(one, int | float) and not isinstance(one, bool)
    ]
    assert numbers == []
    assert not keys_of(found) & {"hrv", "resting_hr", "sleep_seconds", "value", "values"}


def test_the_coachs_red_week_names_both_flags(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    store(engine, athlete, red_today())

    readiness = as_the_coach(api, engine, athlete, "2026-12-01")["readiness"]

    assert readiness == {
        "state": "red",
        "day": "2026-12-01",
        "of_today": True,
        "signals": [
            {"signal": "hrv", "state": "flagged"},
            {"signal": "resting_hr", "state": "flagged"},
            {"signal": "sleep", "state": "fine"},
        ],
        "sentence": "HRV below your usual range. Resting heart rate above your usual range.",
        "label": "Decision support, not a medical judgment.",
    }


def test_the_coachs_week_that_does_not_hold_today_has_no_readiness(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    store(engine, athlete, amber_today())

    for day in ("2026-11-25", "2026-12-08"):
        assert as_the_coach(api, engine, athlete, day)["readiness"] is None
