"""The weekly template and the limits on the week (spec 3 and 16).

Every time and number here is made up.
"""

import json
from collections.abc import Iterator
from datetime import UTC, datetime, time
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.db.base import Base
from app.db.models import Athlete, AvailabilityWindow, PlanningSetting
from app.main import create_app
from tests.conftest import TEST_PASSWORD, make_settings

pytestmark = pytest.mark.db

AVAILABILITY = "/api/v1/availability"
PREFERENCES = "/api/v1/preferences"

NOW = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]

BOUNDS = {
    "weekly_hours_max": {"min": 1, "max": 40},
    "window_minutes_min": 15,
    "windows_per_day_max": 4,
}

EMPTY_WEEK = [{"day": day, "windows": []} for day in DAYS]

# A made-up week: a day with two windows, one for the swim only, one for any
# sport, and empty days.
MONDAY: list[dict[str, Any]] = [
    {"start": "06:00", "end": "07:15", "sports": None},
    {"start": "18:30", "end": "19:30", "sports": ["bike"]},
]
TUESDAY: list[dict[str, Any]] = [{"start": "12:00", "end": "13:00", "sports": ["swim"]}]
SATURDAY: list[dict[str, Any]] = [{"start": "08:00", "end": "12:00", "sports": None}]
# 06:00 to 07:15 is 4,500 s; 18:30 to 19:30, 3,600 s; 12:00 to 13:00, 3,600 s;
# 08:00 to 12:00, 14,400 s: 4,500 + 3,600 + 3,600 + 14,400 = 26,100.
FULL_SECONDS = 26_100


def win(start: str, end: str, sports: list[str] | None = None) -> dict[str, Any]:
    return {"start": start, "end": end, "sports": sports}


def week(**days: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Seven days, Monday first, with the windows given for the days named."""
    return [{"day": day, "windows": days.get(day, [])} for day in DAYS]


def body(
    the_week: list[dict[str, Any]] | None = None,
    max_sessions_per_day: int = 2,
    weekly_hours_max: float | None = None,
) -> dict[str, Any]:
    return {
        "week": the_week if the_week is not None else week(),
        "max_sessions_per_day": max_sessions_per_day,
        "weekly_hours_max": weekly_hours_max,
    }


def full() -> list[dict[str, Any]]:
    return week(mon=MONDAY, tue=TUESDAY, sat=SATURDAY)


@pytest.fixture
def anonymous(migrated_database: str) -> Iterator[TestClient]:
    """The application on a real database, with nobody logged in."""
    app = create_app(make_settings(database_url=migrated_database))
    app.state.clock = lambda: NOW
    with TestClient(app) as client:
        yield client


@pytest.fixture
def api(anonymous: TestClient) -> TestClient:
    assert anonymous.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
    return anonymous


@pytest.fixture
def athlete(engine: Engine) -> Athlete:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        athlete = Athlete(name="Test Athlete", intervals_athlete_id="i0001")
        session.add(athlete)
    return athlete


def put(api: TestClient, sent: dict[str, Any]) -> dict[str, Any]:
    response = api.put(AVAILABILITY, json=sent)
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def refusal(response: Any) -> tuple[int, Any]:
    return response.status_code, response.json()["detail"]


def windows(engine: Engine) -> list[tuple[Any, ...]]:
    """Every window row, every column, in a fixed order."""
    with Session(engine) as session:
        return [
            tuple(row)
            for row in session.execute(
                select(AvailabilityWindow.__table__).order_by(AvailabilityWindow.id)
            )
        ]


def settings_rows(engine: Engine) -> list[tuple[Any, ...]]:
    """Every planning row, every column."""
    with Session(engine) as session:
        return [tuple(row) for row in session.execute(select(PlanningSetting.__table__))]


def every_table(engine: Engine) -> dict[str, list[tuple[Any, ...]]]:
    """Every row of every table, in a fixed order: what a read or a refusal must leave as it was."""
    with Session(engine) as session:
        return {
            table.name: sorted((tuple(row) for row in session.execute(select(table))), key=repr)
            for table in Base.metadata.sorted_tables
        }


def by_key(engine: Engine) -> dict[tuple[str, time], AvailabilityWindow]:
    with Session(engine, expire_on_commit=False) as session:
        return {
            (row.weekday, row.start_time): row
            for row in session.scalars(select(AvailabilityWindow))
        }


# --- the login ---------------------------------------------------------------------------------


def test_every_route_needs_a_login(anonymous: TestClient, athlete: Athlete, engine: Engine) -> None:
    assert anonymous.get(AVAILABILITY).status_code == 401
    assert anonymous.put(AVAILABILITY, json=body(full())).status_code == 401
    assert windows(engine) == []
    assert settings_rows(engine) == []


def test_every_answer_is_not_to_be_stored(api: TestClient, athlete: Athlete) -> None:
    for response in (
        api.get(AVAILABILITY),
        api.put(AVAILABILITY, json=body(full())),
        api.put(AVAILABILITY, json=body(week(mon=[win("07:00", "06:00")]))),
        api.put(AVAILABILITY, json=body(week()[:6])),
    ):
        assert response.headers["cache-control"] == "no-store"


# --- reading -----------------------------------------------------------------------------------


def test_before_there_is_an_athlete_the_week_is_empty_and_has_no_zone(api: TestClient) -> None:
    response = api.get(AVAILABILITY)

    assert response.status_code == 200
    assert response.json() == {
        "timezone": None,
        "week": EMPTY_WEEK,
        "max_sessions_per_day": 2,
        "weekly_hours_max": None,
        "windows_seconds": 0,
        "bounds": BOUNDS,
    }


def test_before_anything_is_saved_the_defaults_hold(api: TestClient, athlete: Athlete) -> None:
    assert api.get(AVAILABILITY).json() == {
        "timezone": "America/Sao_Paulo",
        "week": EMPTY_WEEK,
        "max_sessions_per_day": 2,
        "weekly_hours_max": None,
        "windows_seconds": 0,
        "bounds": BOUNDS,
    }


def test_a_read_writes_nothing(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    put(api, body(full(), max_sessions_per_day=1, weekly_hours_max=7.5))
    before = every_table(engine)

    assert api.get(AVAILABILITY).status_code == 200
    assert every_table(engine) == before


# --- saving ------------------------------------------------------------------------------------


def test_a_full_week_goes_round(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    after = put(api, body(full(), max_sessions_per_day=1, weekly_hours_max=7.5))

    assert after == {
        "timezone": "America/Sao_Paulo",
        "week": full(),
        "max_sessions_per_day": 1,
        "weekly_hours_max": 7.5,
        "windows_seconds": FULL_SECONDS,
        "bounds": BOUNDS,
    }
    assert api.get(AVAILABILITY).json() == after
    stored = by_key(engine)
    assert sorted(stored) == [
        ("mon", time(6, 0)),
        ("mon", time(18, 30)),
        ("sat", time(8, 0)),
        ("tue", time(12, 0)),
    ]
    monday = stored[("mon", time(6, 0))]
    assert (monday.athlete_id, monday.end_time, monday.sports) == (athlete.id, time(7, 15), None)
    assert stored[("tue", time(12, 0))].sports == ["swim"]
    with Session(engine) as session:
        row = session.scalars(select(PlanningSetting)).one()
        # 7.5 hours is 450 minutes.
        assert (row.athlete_id, row.max_sessions_per_day, row.weekly_minutes_max) == (
            athlete.id,
            1,
            450,
        )


def test_the_week_is_answered_monday_first_and_each_day_by_start(
    api: TestClient, athlete: Athlete
) -> None:
    sent = list(reversed(week(mon=list(reversed(MONDAY)), tue=TUESDAY, sat=SATURDAY)))

    assert put(api, body(sent))["week"] == full()


def test_sports_are_kept_and_answered_bike_run_swim(api: TestClient, athlete: Athlete) -> None:
    after = put(
        api,
        body(
            week(
                thu=[win("06:00", "07:00", ["swim", "bike"])],
                fri=[win("06:00", "07:00", ["swim", "run", "bike"])],
            )
        ),
    )

    assert [day["windows"] for day in after["week"] if day["day"] in ("thu", "fri")] == [
        [win("06:00", "07:00", ["bike", "swim"])],
        # All three named stay named: not turned into any sport.
        [win("06:00", "07:00", ["bike", "run", "swim"])],
    ]


def test_the_bounds_themselves_are_allowed(api: TestClient, athlete: Athlete) -> None:
    four = [win("00:00", "00:15"), win("06:00", "06:15"), win("12:00", "12:15")]
    four.append(win("23:44", "23:59"))

    after = put(api, body(week(wed=four), weekly_hours_max=40))

    assert after["week"][2]["windows"] == four
    assert after["weekly_hours_max"] == 40
    # 15 + 15 + 15 + 15 = 60 minutes: 3,600 s.
    assert after["windows_seconds"] == 3_600
    assert put(api, body(week(), weekly_hours_max=1))["weekly_hours_max"] == 1


def test_windows_that_touch_are_allowed(api: TestClient, athlete: Athlete) -> None:
    touching = [win("06:00", "07:00"), win("07:00", "08:00", ["run"])]

    after = put(api, body(week(fri=touching)))

    assert after["week"][4]["windows"] == touching
    # 3,600 + 3,600 = 7,200.
    assert after["windows_seconds"] == 7_200


def test_no_weekly_limit_clears_the_one_stored(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    put(api, body(weekly_hours_max=12))

    after = put(api, body(weekly_hours_max=None))

    assert after["weekly_hours_max"] is None
    with Session(engine) as session:
        assert session.scalars(select(PlanningSetting.weekly_minutes_max)).one() is None


# --- writing only what differs -----------------------------------------------------------------


def test_the_same_week_twice_writes_nothing(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    sent = body(full(), max_sessions_per_day=1, weekly_hours_max=7.5)
    first = put(api, sent)
    before = every_table(engine)

    # The same once ordered: the days and windows sent in another order, the
    # sports too.
    again = body(
        list(reversed(week(mon=list(reversed(MONDAY)), tue=TUESDAY, sat=SATURDAY))),
        max_sessions_per_day=1,
        weekly_hours_max=7.5,
    )
    assert put(api, again) == first
    assert put(api, sent) == first
    # Every column of every row, `updated_at` among them, is as it was.
    assert every_table(engine) == before


def test_the_defaults_sent_make_no_planning_row(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    put(api, body(full()))

    assert settings_rows(engine) == []


def test_a_window_whose_end_changes_is_changed_in_place(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    put(api, body(full()))
    before = by_key(engine)

    put(
        api,
        body(
            week(
                mon=[win("06:00", "07:30"), MONDAY[1]],
                tue=[win("12:00", "13:00", ["run", "swim"])],
                sat=SATURDAY,
            )
        ),
    )

    after = by_key(engine)
    assert sorted(after) == sorted(before)
    changed = [("mon", time(6, 0)), ("tue", time(12, 0))]
    for key in changed:
        assert after[key].id == before[key].id
        assert after[key].updated_at > before[key].updated_at
    assert after[("mon", time(6, 0))].end_time == time(7, 30)
    assert after[("tue", time(12, 0))].sports == ["run", "swim"]
    # The others are untouched.
    for key in set(before) - set(changed):
        assert (after[key].id, after[key].updated_at) == (before[key].id, before[key].updated_at)


def test_a_day_replaced_whole_loses_its_windows_and_gains_the_new_ones(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    put(api, body(full()))
    before = by_key(engine)

    put(
        api,
        body(week(mon=[win("05:00", "05:45"), win("20:00", "21:00")], tue=TUESDAY, sat=SATURDAY)),
    )

    after = by_key(engine)
    assert sorted(after) == [
        ("mon", time(5, 0)),
        ("mon", time(20, 0)),
        ("sat", time(8, 0)),
        ("tue", time(12, 0)),
    ]
    assert {row.id for row in after.values()} & {
        before[("mon", time(6, 0))].id,
        before[("mon", time(18, 30))].id,
    } == set()
    for key in (("sat", time(8, 0)), ("tue", time(12, 0))):
        assert (after[key].id, after[key].updated_at) == (before[key].id, before[key].updated_at)


def test_a_window_moved_to_another_day_is_removed_from_one_and_added_to_the_other(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    put(api, body(full()))
    before = by_key(engine)

    after = put(api, body(week(mon=MONDAY, wed=TUESDAY, sat=SATURDAY)))

    assert after["week"][1]["windows"] == []
    assert after["week"][2]["windows"] == TUESDAY
    stored = by_key(engine)
    assert ("tue", time(12, 0)) not in stored
    assert stored[("wed", time(12, 0))].id != before[("tue", time(12, 0))].id
    assert len(stored) == 4


def test_a_new_window_may_take_the_start_of_one_removed_the_same_day(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    put(api, body(week(mon=[win("06:00", "07:00"), win("08:00", "09:00")])))

    # 06:00 is kept with a new end; 08:00 goes; 07:30 comes.
    after = put(api, body(week(mon=[win("06:00", "07:30"), win("07:30", "10:00", ["bike"])])))

    assert after["week"][0]["windows"] == [win("06:00", "07:30"), win("07:30", "10:00", ["bike"])]
    assert sorted(by_key(engine)) == [("mon", time(6, 0)), ("mon", time(7, 30))]


def test_an_empty_week_removes_every_window_and_keeps_the_limits(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    put(api, body(full(), max_sessions_per_day=1, weekly_hours_max=7.5))

    after = put(api, body(week(), max_sessions_per_day=1, weekly_hours_max=7.5))

    assert after["week"] == EMPTY_WEEK
    assert after["windows_seconds"] == 0
    assert (after["max_sessions_per_day"], after["weekly_hours_max"]) == (1, 7.5)
    assert windows(engine) == []


def test_another_athletes_windows_are_left_alone(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    with Session(engine) as session, session.begin():
        other = Athlete(name="Other Test Athlete", intervals_athlete_id="i0002")
        session.add(other)
        session.flush()
        session.add(
            AvailabilityWindow(
                athlete_id=other.id,
                weekday="mon",
                start_time=time(6, 0),
                end_time=time(7, 0),
                sports=None,
            )
        )
    theirs = windows(engine)

    after = put(api, body(week()))

    assert after["week"] == EMPTY_WEEK
    assert windows(engine) == theirs


# --- the planning row, shared with the preferences ---------------------------------------------


def test_the_limits_leave_the_preferences_as_they_were(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    preferences = {
        "long_ride_day": "sat",
        "rest_day": "mon",
        "easy_rides": "outdoor",
        "long_run_day": "wed",
        "bricks": {"sat": "bike_run"},
        "split": {"bike": 100},
        "doubles": ["tue"],
    }
    assert api.put(PREFERENCES, json=preferences).status_code == 200

    put(api, body(max_sessions_per_day=1, weekly_hours_max=10.5))

    with Session(engine) as session:
        row = session.scalars(select(PlanningSetting)).one()
        assert (row.long_ride_day, row.rest_day, row.easy_rides) == ("sat", "mon", "outdoor")
        # 10.5 hours is 630 minutes.
        assert (row.max_sessions_per_day, row.weekly_minutes_max) == (1, 630)
    # The split too, which the athlete of the bike alone has read.
    assert api.get(PREFERENCES).json() == {
        "athlete": True,
        **preferences,
        "split": [{"sport": "bike", "percent": 100}],
        "split_read": True,
        "split_rules": {"step": 5, "least": 10},
        "split_start": [{"sport": "bike", "percent": 100}],
        # The shipped files, which the application starts with, and none chosen.
        "doubles_offered": False,
    }


def test_a_planning_row_made_by_the_limits_holds_the_default_preferences(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    put(api, body(max_sessions_per_day=1))

    with Session(engine) as session:
        row = session.scalars(select(PlanningSetting)).one()
        assert (row.max_sessions_per_day, row.weekly_minutes_max) == (1, None)
        assert (row.long_ride_day, row.rest_day, row.easy_rides) == (None, None, "trainer")


def test_going_back_to_the_defaults_keeps_the_row(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    put(api, body(weekly_hours_max=3))

    put(api, body())

    with Session(engine) as session:
        row = session.scalars(select(PlanningSetting)).one()
        assert (row.max_sessions_per_day, row.weekly_minutes_max) == (2, None)


# --- refusals ----------------------------------------------------------------------------------


def test_without_an_athlete_nothing_can_be_saved(api: TestClient, engine: Engine) -> None:
    assert refusal(api.put(AVAILABILITY, json=body(full()))) == (409, NO_ATHLETE)
    # Before the windows are looked at.
    faulty = body(week(tue=[win("07:00", "06:00")]), weekly_hours_max=0.5)
    assert refusal(api.put(AVAILABILITY, json=faulty)) == (409, NO_ATHLETE)
    assert windows(engine) == []


FIVE = [win(f"0{hour}:00", f"0{hour}:30") for hour in range(1, 6)]


@pytest.mark.parametrize(
    ("sent", "sentence"),
    [
        (body(week(tue=FIVE)), "On Tuesday, a day can have at most 4 windows"),
        (
            body(week(wed=[win("07:00", "07:00")])),
            "On Wednesday, a window has to end after it starts",
        ),
        (
            body(week(thu=[win("22:00", "01:00")])),
            "On Thursday, a window has to end after it starts",
        ),
        (
            # 06:00 to 06:14 is 14 minutes.
            body(week(fri=[win("06:00", "06:14")])),
            "On Friday, a window has to be at least 15 minutes long",
        ),
        (
            body(week(sat=[win("06:00", "07:00", [])])),
            "On Saturday, a window that names sports has to name at least one",
        ),
        (
            # One minute of overlap: 06:00 to 07:01, then 07:00.
            body(week(sun=[win("07:00", "08:00"), win("06:00", "07:01")])),
            "On Sunday, two windows overlap",
        ),
        (
            body(week(mon=[win("06:00", "07:00"), win("06:00", "06:30")])),
            "On Monday, two windows overlap",
        ),
        (body(weekly_hours_max=0.5), "The weekly hours have to be between 1 and 40, in half hours"),
        (body(weekly_hours_max=0), "The weekly hours have to be between 1 and 40, in half hours"),
        (
            body(weekly_hours_max=40.5),
            "The weekly hours have to be between 1 and 40, in half hours",
        ),
        (
            body(weekly_hours_max=7.25),
            "The weekly hours have to be between 1 and 40, in half hours",
        ),
        # The first fault is said: Monday before Friday, whatever the order sent.
        (
            body(
                list(reversed(week(mon=[win("06:00", "06:10")], fri=[win("07:00", "06:00")]))),
                weekly_hours_max=0.5,
            ),
            "On Monday, a window has to be at least 15 minutes long",
        ),
        # Within a day: too many windows, before any window's own fault.
        (
            body(week(tue=[win("07:00", "06:00")] * 5)),
            "On Tuesday, a day can have at most 4 windows",
        ),
        # Within a day: each window in the order sent, before the overlap.
        (
            body(
                week(
                    wed=[
                        win("06:00", "08:00"),
                        win("07:00", "09:00"),
                        win("18:00", "19:00", []),
                        win("20:00", "20:05"),
                    ]
                )
            ),
            "On Wednesday, a window that names sports has to name at least one",
        ),
        # The days before the weekly hours.
        (
            body(week(sun=[win("06:00", "06:10")]), weekly_hours_max=0.5),
            "On Sunday, a window has to be at least 15 minutes long",
        ),
    ],
)
def test_what_cannot_be_a_week_is_refused_with_its_sentence(
    api: TestClient,
    athlete: Athlete,
    engine: Engine,
    sent: dict[str, Any],
    sentence: str,
) -> None:
    assert refusal(api.put(AVAILABILITY, json=sent)) == (422, sentence)
    assert windows(engine) == []
    assert settings_rows(engine) == []


def test_a_refused_week_writes_nothing(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    put(api, body(full(), max_sessions_per_day=1, weekly_hours_max=7.5))
    before = every_table(engine)

    # The days are good and would change much; the weekly hours are not.
    response = api.put(AVAILABILITY, json=body(week(sun=SATURDAY), weekly_hours_max=41))

    assert response.status_code == 422
    assert every_table(engine) == before


@pytest.mark.parametrize(
    "sent",
    [
        body(week()[:6]),
        body([*week()[:6], {"day": "mon", "windows": []}]),
        body([*week(), {"day": "mon", "windows": []}]),
        body([*week()[:6], {"day": "someday", "windows": []}]),
        body(week(mon=[win("06:00", "24:00")])),
        body(week(mon=[win("6:00", "07:00")])),
        body(week(mon=[win("06:00", "07:0")])),
        body(week(mon=[win("06:00", "07:60")])),
        body(week(mon=[win("06:00:00", "07:00")])),
        body(week(mon=[win("06:00", "07:00", ["ski"])])),
        body(week(mon=[win("06:00", "07:00", ["bike", "bike"])])),
        body(max_sessions_per_day=3),
        body(max_sessions_per_day=0),
        {"week": week(), "max_sessions_per_day": 2},
    ],
)
def test_what_the_framework_refuses_is_its_own_list(
    api: TestClient, athlete: Athlete, engine: Engine, sent: dict[str, Any]
) -> None:
    response = api.put(AVAILABILITY, json=sent)

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)
    assert windows(engine) == []


@pytest.mark.parametrize("number", ["NaN", "Infinity", "-Infinity"])
def test_what_is_not_a_number_is_refused_with_the_weekly_hours_sentence(
    api: TestClient, athlete: Athlete, engine: Engine, number: str
) -> None:
    # JSON has no such numbers and the screen cannot send one, but Python's
    # reader takes them. They reach the rule, which refuses them with its
    # sentence; the framework's own answer would have to repeat them.
    put(api, body(full(), max_sessions_per_day=1, weekly_hours_max=7.5))
    before = every_table(engine)
    sent = json.dumps(body(full())).replace(
        '"weekly_hours_max": null', f'"weekly_hours_max": {number}'
    )
    assert number in sent

    response = api.put(AVAILABILITY, content=sent, headers={"content-type": "application/json"})

    assert refusal(response) == (
        422,
        "The weekly hours have to be between 1 and 40, in half hours",
    )
    assert every_table(engine) == before


def test_digits_of_other_scripts_are_not_a_time(api: TestClient, athlete: Athlete) -> None:
    # Arabic-Indic digits: Python's \d would take them.
    response = api.put(AVAILABILITY, json=body(week(mon=[win("٠٦:00", "07:00")])))

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)
