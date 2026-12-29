"""The time done in the three zones, by week (spec 4.3 and 11.4). Every value is made up."""

import re
from collections.abc import Sequence
from datetime import UTC, date, datetime, time, timedelta
from itertools import product
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, and_, event, or_, select
from sqlalchemy.orm import Session

from app.api.stats_weeks import laps_to_fetch, why_unread
from app.athlete.compute import MODEL_VERSION, to_compute
from app.db.base import Base
from app.db.models import Activity, ActivityLap, Athlete, Threshold
from app.ingestion.encoding import encode_hr_time, encode_samples
from app.ingestion.laps import to_fetch as laps_still_to_fetch
from app.ingestion.streams import to_fetch
from app.methodology.loader import Installed
from app.planner.model import PlannedStep
from tests.api import test_calendar
from tests.api.made_up_plans import ANOTHER_HASH, Made, edited, ftp_step, store_plan
from tests.api.test_calendar import CALENDAR, add
from tests.api.test_stats_volume import NONE_MARKED, volume

pytestmark = pytest.mark.db

# The application on a real database at noon on Tuesday 1 December 2026, with nobody and
# with the athlete logged in, as the Calendar's tests have it.
anonymous = test_calendar.anonymous
api = test_calendar.api
athlete = test_calendar.athlete

DISTRIBUTION = "/api/v1/stats/distribution"

# The week that holds today, and the one before it.
THIS_MONDAY = date(2026, 11, 30)
MONDAY = date(2026, 11, 23)

MADE_AT = datetime(2026, 11, 18, 15, 0, tzinfo=UTC)

NO_PLAN = {
    "case": "no_plan",
    "sentence": "No plan was generated for this week, so it has no aim.",
}
NOT_ONE = {"case": "not_one_aim", "sentence": "These four weeks do not share one aim."}

# The aims of the shipped Polarized file, a build week's and a taper week's.
BUILD_AIM = {
    "zones": [
        {"zone": "low", "target": 0.93, "min": 0.85, "max": 0.97},
        {"zone": "moderate", "target": 0.0, "min": 0.0, "max": 0.05},
        {"zone": "high", "target": 0.07, "min": 0.03, "max": 0.15},
    ],
    "marks": [0.93, 0.93],
}


def seconds_at(times: dict[int, float]) -> list[float]:
    """A stored time: the seconds at each value named, nothing at the others."""
    return [times.get(value, 0.0) for value in range(max(times, default=-1) + 1)]


def packed(times: dict[int, float]) -> bytes:
    return encode_samples(seconds_at(times))


def beats(times: dict[int, float]) -> bytes:
    return encode_hr_time(seconds_at(times))


def ride(engine: Engine, athlete: Athlete, day: date, seconds: int = 3600, **values: Any) -> None:
    add(engine, athlete, day, moving_seconds=seconds, **{"model_version": MODEL_VERSION} | values)


def run(engine: Engine, athlete: Athlete, day: date, seconds: int = 1800, **values: Any) -> None:
    ride(engine, athlete, day, seconds, sport="run", type="Run", **values)


def swim(
    engine: Engine,
    athlete: Athlete,
    day: date,
    seconds: int,
    laps: Sequence[tuple[str, float | None, float | None]],
    **values: Any,
) -> None:
    """A swim with its laps: the kind, the metres and the moving seconds of each. In a pool,
    and never looked at by the pass, unless told."""
    pool: dict[str, Any] = {"sport": "swim", "type": "Swim", "pool_length_m": 25.0}
    stored = add(
        engine,
        athlete,
        day,
        moving_seconds=seconds,
        **pool | values,
    )
    with Session(engine) as session, session.begin():
        session.add_all(
            ActivityLap(
                activity_id=stored.id,
                position=at,
                kind=kind,
                distance_m=metres,
                moving_seconds=moving,
            )
            for at, (kind, metres, moving) in enumerate(laps)
        )


def confirm(
    engine: Engine, athlete: Athlete, sport: str, kind: str, value: float, valid_from: date
) -> None:
    """A threshold as confirmed, with nothing rebuilt after it."""
    with Session(engine) as session, session.begin():
        session.add(
            Threshold(
                athlete_id=athlete.id,
                sport=sport,
                kind=kind,
                value=value,
                source="manual",
                valid_from=valid_from,
                # The same moment for each: of two, the one stored last was confirmed last.
                confirmed_at=MADE_AT,
            )
        )


def distribution(api: TestClient, weeks: int | None = None) -> dict[str, Any]:
    response = api.get(DISTRIBUTION, params={} if weeks is None else {"weeks": weeks})
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


def before_this_one(api: TestClient) -> dict[str, Any]:
    """The week of MONDAY."""
    week: dict[str, Any] = distribution(api, 2)["weeks"][0]
    assert week["first_day"] == MONDAY.isoformat()
    return week


def scope(view: dict[str, Any], name: str = "all") -> dict[str, Any]:
    (found,) = [one for one in view["scopes"] if one["scope"] == name]
    one: dict[str, Any] = found
    return one


def zones(one: dict[str, Any]) -> tuple[int, int, int]:
    return one["low"], one["moderate"], one["high"]


def reasons(one: dict[str, Any]) -> list[tuple[str, int, int]]:
    return [(left["reason"], left["activities"], left["seconds"]) for left in one["left_out"]]


def easy(day: date, seconds: int, *more: PlannedStep, sport: str = "bike") -> Made:
    """A planned session of `seconds` low, then whatever steps are given."""
    return Made(
        day,
        time(6, 30),
        "Made up",
        40.0,
        ftp_step("work", seconds, (0.56, 0.75), (140, 188)),
        *more,
        sport=sport,
        environment="trainer" if sport == "bike" else "outdoor",
    )


def hard(seconds: int) -> PlannedStep:
    return ftp_step("work", seconds, (1.06, 1.15), (265, 288))


# --- asking -----------------------------------------------------------------------------------


def test_nobody_logged_in_is_refused(anonymous: TestClient) -> None:
    assert anonymous.get(DISTRIBUTION).status_code == 401


def test_no_athlete_answers_no_weeks(api: TestClient) -> None:
    body = distribution(api)

    assert (body["today"], body["sports"], body["weeks"]) == (None, [], [])
    # What the screen says whatever the training: the boundaries of spec 8.1.
    assert body["boundaries"] == {
        "ftp_low_up_to": 0.75,
        "ftp_moderate_up_to": 1.0,
        "pace_low_up_to": 0.88,
        "pace_moderate_up_to": 1.0,
        "lthr_low_under": 0.9,
        "lthr_moderate_under": 1.0,
        "css_low_above_seconds": 6.0,
        "css_high_under_seconds": 0.0,
    }
    assert body["heart_rate_no_aim"].startswith("A plan counts time by the targets of its steps")


@pytest.mark.parametrize("weeks", [0, 53])
def test_weeks_out_of_range_is_refused(api: TestClient, athlete: Athlete, weeks: int) -> None:
    assert api.get(DISTRIBUTION, params={"weeks": weeks}).status_code == 422


def test_twelve_weeks_are_answered_unless_asked_otherwise(
    api: TestClient, athlete: Athlete
) -> None:
    assert len(distribution(api)["weeks"]) == 12


def test_the_weeks_answered_end_with_this_week(api: TestClient, athlete: Athlete) -> None:
    body = distribution(api, 3)

    assert body["today"] == "2026-12-01"
    assert [(week["first_day"], week["last_day"], week["under_way"]) for week in body["weeks"]] == [
        ("2026-11-16", "2026-11-22", False),
        ("2026-11-23", "2026-11-29", False),
        ("2026-11-30", "2026-12-06", True),
    ]


def test_an_empty_week_is_zeros_and_has_no_shares(api: TestClient, athlete: Athlete) -> None:
    body = distribution(api, 1)

    nothing = {
        "scopes": [
            {
                "scope": "all",
                "low": 0,
                "moderate": 0,
                "high": 0,
                "counted_seconds": 0,
                "of_seconds": 0,
                "shares": None,
                "activities": 0,
                "on_intervals": 0,
                "left_out": [],
                "thin": False,
            }
        ]
    }
    assert body["sports"] == []
    assert body["weeks"] == [
        {
            "first_day": "2026-11-30",
            "last_day": "2026-12-06",
            "under_way": True,
            "other": {"activities": 0, "seconds": 0},
            "power_pace": nothing,
            "heart_rate": nothing,
            "planned": [],
            "aim": None,
            "no_aim": NO_PLAN,
            "marked": NONE_MARKED,
            "heart_rate_note": None,
            "four_weeks": {
                "power_pace": nothing,
                "heart_rate": nothing,
                "planned": [],
                "aim": None,
                "no_aim": NOT_ONE,
                "marked": NONE_MARKED,
                "heart_rate_note": None,
            },
        }
    ]


# --- the two views ----------------------------------------------------------------------------


def test_a_week_is_counted_by_power_and_pace_and_by_heart_rate(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    confirm(engine, athlete, "bike", "ftp", 200.0, date(2026, 1, 1))
    # At 200 W, 150 W is low, 200 W moderate and 201 W high; at 160 bpm, 143 is low, 144
    # moderate and 160 high.
    ride(
        engine,
        athlete,
        MONDAY,
        power_time=packed({150: 3000.25, 200: 200.5, 201: 100.0}),
        hr_time=beats({143: 3300.0, 144: 100.0, 160: 50.0}),
        intervals_lthr=160.0,
    )
    # A threshold speed of 4 m/s: 3.52 is low and 4.01 high. No heart rate.
    run(
        engine,
        athlete,
        date(2026, 11, 29),
        speed_time=packed({352: 1500.0, 401: 200.0}),
        intervals_threshold_pace=4.0,
    )

    body = distribution(api, 2)
    week = body["weeks"][0]

    assert body["sports"] == ["bike", "run"]
    assert [one["scope"] for one in week["power_pace"]["scopes"]] == ["all", "bike", "run"]
    assert scope(week["power_pace"]) == {
        "scope": "all",
        "low": 4500,
        # 200.5 s, a half going up.
        "moderate": 201,
        "high": 300,
        "counted_seconds": 5001,
        "of_seconds": 5400,
        # Of the seconds before they were rounded: 4500.25, 200.5 and 300 of 5000.75.
        "shares": {"low": 0.899915, "moderate": 0.040094, "high": 0.059991},
        "activities": 2,
        "on_intervals": 1,
        "left_out": [],
        "thin": False,
    }
    assert zones(scope(week["power_pace"], "bike")) == (3000, 201, 100)
    assert zones(scope(week["power_pace"], "run")) == (1500, 0, 200)
    assert zones(scope(week["heart_rate"])) == (3300, 100, 50)
    assert scope(week["heart_rate"])["on_intervals"] == 1
    assert reasons(scope(week["heart_rate"])) == [("no_heart_rate", 1, 1800)]
    # 3,450 of 5,400 is under four fifths.
    assert scope(week["heart_rate"])["thin"] is True
    # The week after holds none of it, and its four weeks all of it.
    this = body["weeks"][1]
    assert zones(scope(this["power_pace"])) == (0, 0, 0)
    assert scope(this["four_weeks"]["power_pace"]) == scope(week["power_pace"])
    assert scope(this["four_weeks"]["heart_rate"]) == scope(week["heart_rate"])


def test_each_reason_an_activity_is_left_out(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # No threshold is confirmed, and Intervals.icu recorded only what is named.
    ride(engine, athlete, MONDAY, 100, intervals_ftp=200)
    ride(engine, athlete, MONDAY, 200, power_time=packed({100: 200.0}), hr_time=beats({120: 200.0}))
    ride(
        engine,
        athlete,
        MONDAY,
        300,
        power_time=packed({}),
        hr_time=beats({}),
        intervals_ftp=200,
        intervals_lthr=160.0,
    )
    run(engine, athlete, MONDAY, 400, intervals_threshold_pace=4.0)
    run(engine, athlete, MONDAY, 500, speed_time=packed({300: 500.0}))
    # A pool swim whose laps are still to fetch.
    ride(engine, athlete, MONDAY, 600, sport="swim", type="Swim")
    # Older formulas: whatever is stored is not read.
    old = MODEL_VERSION - 1
    ride(
        engine,
        athlete,
        MONDAY,
        700,
        model_version=old,
        power_time=packed({100: 700.0}),
        hr_time=beats({120: 700.0}),
        intervals_ftp=200,
        intervals_lthr=160.0,
    )
    ride(engine, athlete, MONDAY, 800, model_version=None, sport="swim", type="OpenWaterSwim")
    # Its streams read and still to be worked through, and refused with nothing to wait for.
    ride(engine, athlete, MONDAY, 900, model_version=None, streams_fetched_at=MADE_AT)
    refused = {"model_version": None, "streams_error": "422"}
    ride(engine, athlete, MONDAY, 1000, **refused)
    ride(engine, athlete, MONDAY, 1100, **refused, sport="swim", type="OpenWaterSwim")

    week = before_this_one(api)

    assert reasons(scope(week["power_pace"])) == [
        ("no_recording", 1, 1000),
        ("no_power", 1, 100),
        ("no_pace", 1, 400),
        ("no_laps", 2, 1900),
        ("no_threshold", 2, 700),
        ("not_worked_out", 3, 2200),
        ("nothing_counted", 1, 300),
    ]
    assert reasons(scope(week["power_pace"], "run")) == [
        ("no_pace", 1, 400),
        ("no_threshold", 1, 500),
    ]
    assert reasons(scope(week["heart_rate"])) == [
        ("no_recording", 2, 2100),
        ("no_heart_rate", 4, 1600),
        ("no_threshold", 1, 200),
        ("not_worked_out", 3, 2400),
        ("nothing_counted", 1, 300),
    ]
    for view in (week["power_pace"], week["heart_rate"]):
        assert (scope(view)["activities"], scope(view)["of_seconds"]) == (0, 6600)
        assert scope(view)["shares"] is None


def test_waiting_is_what_the_sync_would_still_get_to(engine: Engine, athlete: Athlete) -> None:
    """The reading in Python is the sync's two conditions, on every mix of what they read."""
    stored = [
        add(
            engine,
            athlete,
            MONDAY,
            origin=origin,
            intervals_id=f"i{at}" if origin == "intervals" else None,
            origin_id=None if origin == "intervals" else f"{at}:1",
            streams_fetched_at=fetched,
            streams_error=error,
            model_version=version,
        )
        for at, (origin, fetched, error, version) in enumerate(
            product(
                ("intervals", "file", "garmin"),
                (None, MADE_AT),
                (None, "422"),
                (None, MODEL_VERSION - 1, MODEL_VERSION),
            )
        )
    ]
    with Session(engine) as session:
        waiting = set(
            session.scalars(select(Activity.id).where(or_(and_(*to_fetch()), and_(*to_compute()))))
        )

    says = {
        one.id: why_unread(
            origin=one.origin,
            streams_fetched_at=one.streams_fetched_at,
            streams_error=one.streams_error,
            model_version=one.model_version,
        )
        for one in stored
    }
    # One of the current formulas is read, even while its streams wait to be fetched again.
    current = {one.id for one in stored if one.model_version == MODEL_VERSION}
    assert {one for one, why in says.items() if why is None} == current
    assert {one for one, why in says.items() if why == "not_worked_out"} == waiting - current
    assert set(says.values()) == {None, "not_worked_out", "no_recording"}


def test_laps_to_fetch_are_those_the_fetch_would_still_ask_for(
    engine: Engine, athlete: Athlete
) -> None:
    """The reading in Python is the fetch's condition, on every mix of what it reads."""
    stored = [
        add(
            engine,
            athlete,
            MONDAY,
            sport="swim",
            type=kind,
            origin=origin,
            intervals_id=f"i{at}" if origin == "intervals" else None,
            origin_id=None if origin == "intervals" else f"{at}:1",
            laps_fetched_at=fetched,
            laps_error=error,
        )
        for at, (kind, origin, fetched, error) in enumerate(
            product(
                ("Swim", "OpenWaterSwim"),
                ("intervals", "file", "garmin"),
                (None, MADE_AT),
                (None, "HTTP 422"),
            )
        )
    ]
    with Session(engine) as session:
        waiting = set(session.scalars(select(Activity.id).where(*laps_still_to_fetch())))

    assert len(waiting) == 1
    assert {
        one.id
        for one in stored
        if laps_to_fetch(
            activity_type=one.type,
            origin=one.origin,
            laps_fetched_at=one.laps_fetched_at,
            laps_error=one.laps_error,
        )
    } == waiting


def test_the_athletes_own_threshold_of_the_day_wins_and_a_later_one_moves_the_zones(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    ride(
        engine,
        athlete,
        MONDAY,
        power_time=packed({180: 3600.0}),
        hr_time=beats({150: 3600.0}),
        intervals_ftp=170,
        intervals_lthr=150.0,
    )

    def says() -> tuple[Any, ...]:
        week = before_this_one(api)
        one, other = scope(week["power_pace"]), scope(week["heart_rate"])
        return zones(one), one["on_intervals"], zones(other), other["on_intervals"]

    # Above Intervals.icu's 170 W, and at its 150 bpm.
    assert says() == ((0, 0, 3600), 1, (0, 0, 3600), 1)
    # One that holds from the day after the ride is not of its day.
    confirm(engine, athlete, "bike", "ftp", 300.0, date(2026, 11, 24))
    confirm(engine, athlete, "bike", "lthr", 200.0, date(2026, 11, 24))
    assert says() == ((0, 0, 3600), 1, (0, 0, 3600), 1)
    # 180 W of 200 is moderate, 150 bpm of 160 too. No recording is read and no pass runs.
    confirm(engine, athlete, "bike", "ftp", 200.0, MONDAY)
    confirm(engine, athlete, "bike", "lthr", 160.0, MONDAY)
    assert says() == ((0, 3600, 0), 0, (0, 3600, 0), 0)
    # Confirmed later for the same day: 180 of 240 is 75%, and 150 of 170 is under 90%.
    confirm(engine, athlete, "bike", "ftp", 240.0, MONDAY)
    confirm(engine, athlete, "bike", "lthr", 170.0, MONDAY)
    assert says() == ((3600, 0, 0), 0, (3600, 0, 0), 0)


def test_a_sport_is_read_against_its_own_thresholds(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    since = date(2026, 1, 1)
    for sport, lthr in (("bike", 160.0), ("run", 200.0), ("swim", 140.0)):
        confirm(engine, athlete, sport, "lthr", lthr, since)
    # 4:10 per km is 4 m/s.
    confirm(engine, athlete, "run", "threshold_pace", 250.0, since)
    at = beats({150: 1000.0})
    ride(engine, athlete, MONDAY, 1000, hr_time=at)
    run(engine, athlete, MONDAY, 1000, hr_time=at, speed_time=packed({400: 1000.0}))
    ride(engine, athlete, MONDAY, 1000, hr_time=at, sport="swim", type="OpenWaterSwim")

    week = before_this_one(api)

    # 150 bpm is 94% of the bike's, 75% of the run's and above the swim's.
    assert zones(scope(week["heart_rate"], "bike")) == (0, 1000, 0)
    assert zones(scope(week["heart_rate"], "run")) == (1000, 0, 0)
    assert zones(scope(week["heart_rate"], "swim")) == (0, 0, 1000)
    assert zones(scope(week["power_pace"], "run")) == (0, 1000, 0)


def test_a_pool_swim_is_counted_by_its_laps(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # At 1 m/s, 1:40 per 100 m: 1:50 is low, 1:45 moderate and 1:35 high.
    swim(
        engine,
        athlete,
        MONDAY,
        1500,
        [
            ("work", 400.0, 440.0),
            ("recovery", None, 30.0),
            ("work", 200.0, 210.0),
            ("work", 100.0, 95.0),
            ("work", None, 60.0),
        ],
        intervals_threshold_pace=1.0,
    )

    week = before_this_one(api)

    one = scope(week["power_pace"], "swim")
    assert (zones(one), one["activities"], one["on_intervals"]) == ((440, 210, 95), 1, 1)
    assert (one["counted_seconds"], one["of_seconds"], one["thin"]) == (745, 1500, True)
    # The pass has not looked at it, which its laps do not ask and its heart rate does.
    assert reasons(scope(week["heart_rate"], "swim")) == [("not_worked_out", 1, 1500)]

    # The athlete's own CSS of the day is used instead: 1:51, under which each lap is.
    confirm(engine, athlete, "swim", "css", 111.0, MONDAY)
    one = scope(before_this_one(api)["power_pace"], "swim")
    assert (zones(one), one["on_intervals"]) == ((0, 0, 745), 0)


def test_a_swim_its_laps_do_not_count_says_why(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    lap = [("work", 400.0, 440.0)]
    swim(engine, athlete, MONDAY, 100, lap)
    # Its laps read and there were none, refused, and still to fetch.
    at_one = {"intervals_threshold_pace": 1.0}
    swim(engine, athlete, MONDAY, 200, [], laps_fetched_at=MADE_AT, **at_one)
    swim(engine, athlete, MONDAY, 3200, [], laps_error="HTTP 422", **at_one)
    swim(engine, athlete, MONDAY, 6400, [], **at_one)
    swim(engine, athlete, MONDAY, 400, lap, type="OpenWaterSwim", intervals_threshold_pace=1.0)
    swim(engine, athlete, MONDAY, 800, [("recovery", 25.0, 40.0)], intervals_threshold_pace=1.0)
    # A swim read from a file: how its laps are timed is not settled (R457).
    swim(
        engine,
        athlete,
        MONDAY,
        1600,
        lap,
        origin="file",
        intervals_id=None,
        origin_id="0" * 64 + ":1",
        intervals_threshold_pace=1.0,
    )

    assert reasons(scope(before_this_one(api)["power_pace"], "swim")) == [
        ("no_laps", 4, 5400),
        ("no_threshold", 1, 100),
        ("not_worked_out", 1, 6400),
        ("nothing_counted", 1, 800),
    ]


def test_the_weeks_time_is_the_volumes(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    ride(engine, athlete, MONDAY, 3600, power_time=packed({100: 3000.0}), intervals_ftp=200)
    run(engine, athlete, MONDAY, 1800)
    add(engine, athlete, MONDAY, moving_seconds=None, elapsed_seconds=725)
    add(engine, athlete, MONDAY, sport="other", type="WeightTraining", moving_seconds=2700)
    add(engine, athlete, MONDAY, sport="other", type="Yoga")
    add(engine, athlete, THIS_MONDAY, sport="swim", type="Swim", moving_seconds=2400)
    # A copy set aside and an activity gone are in neither.
    add(engine, athlete, MONDAY, moving_seconds=99, is_canonical=False)
    add(engine, athlete, MONDAY, moving_seconds=99, deleted_at=MADE_AT)

    mine, theirs = distribution(api, 4), volume(api, 4)

    assert mine["weeks"][2]["other"] == {"activities": 2, "seconds": 2700}
    for week, same in zip(mine["weeks"], theirs["weeks"], strict=True):
        assert week["first_day"] == same["first_day"]
        for view in (week["power_pace"], week["heart_rate"]):
            assert scope(view)["of_seconds"] + week["other"]["seconds"] == same["seconds"]
            for sport in mine["sports"]:
                (alone,) = [one for one in same["by_sport"] if one["sport"] == sport]
                assert scope(view, sport)["of_seconds"] == alone["seconds"]


# --- the plan and its aim ---------------------------------------------------------------------


def test_a_planned_week_is_the_calendars_beside_its_aim(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    ids = store_plan(
        engine,
        athlete.id,
        MONDAY,
        [
            easy(MONDAY, 5400, hard(600)),
            easy(date(2026, 11, 25), 3000, sport="run"),
            easy(date(2026, 11, 26), 7000),
        ],
        made_at=MADE_AT,
    )
    edited(engine, ids[2], status="skipped", origin="manual")

    body = distribution(api, 2)
    week, this = body["weeks"]

    # Planned by sport, whatever was trained: nothing here.
    assert body["sports"] == []
    assert week["planned"] == [
        {
            "scope": "all",
            "low": 8400,
            "moderate": 0,
            "high": 600,
            "seconds": 9000,
            "shares": {"low": 0.933333, "moderate": 0.0, "high": 0.066667},
        },
        {
            "scope": "bike",
            "low": 5400,
            "moderate": 0,
            "high": 600,
            "seconds": 6000,
            "shares": {"low": 0.9, "moderate": 0.0, "high": 0.1},
        },
        {
            "scope": "run",
            "low": 3000,
            "moderate": 0,
            "high": 0,
            "seconds": 3000,
            "shares": {"low": 1.0, "moderate": 0.0, "high": 0.0},
        },
    ]
    assert (week["aim"], week["no_aim"]) == (BUILD_AIM, None)
    calendar = api.get(CALENDAR, params={"from": "2026-11-23", "to": "2026-11-23"}).json()
    theirs = calendar["weeks"][0]["planned"]["intensity"]["zones"]
    assert list(zones(week["planned"][0])) == [one["seconds"] for one in theirs]
    assert week["aim"]["zones"] == [
        {name: one[name] for name in ("zone", "target", "min", "max")} for one in theirs
    ]
    # The week after was not generated, and its four weeks hold the plan and no one aim.
    assert (this["planned"], this["aim"], this["no_aim"]) == ([], None, NO_PLAN)
    assert this["four_weeks"]["planned"] == week["planned"]
    assert (this["four_weeks"]["aim"], this["four_weeks"]["no_aim"]) == (None, NOT_ONE)


def test_the_aim_is_the_weeks_phases(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    store_plan(engine, athlete.id, MONDAY, [], made_at=MADE_AT, phase="taper")

    week = before_this_one(api)

    # A week whose every session is gone has its aim and nothing planned.
    assert week["planned"] == []
    assert week["aim"] == {
        "zones": [
            {"zone": "low", "target": 0.9, "min": 0.8, "max": 0.97},
            {"zone": "moderate", "target": 0.0, "min": 0.0, "max": 0.05},
            {"zone": "high", "target": 0.1, "min": 0.03, "max": 0.2},
        ],
        "marks": [0.9, 0.9],
    }


def test_a_file_changed_or_gone_leaves_the_plan_and_no_aim(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    store_plan(engine, athlete.id, MONDAY, [easy(MONDAY, 3600)], made_at=MADE_AT)
    store_plan(
        engine,
        athlete.id,
        THIS_MONDAY,
        [easy(THIS_MONDAY, 1800)],
        made_at=MADE_AT,
        methodology_hash=ANOTHER_HASH,
    )

    def says() -> list[Any]:
        return [
            (week["planned"][0]["seconds"], week["aim"] is None, week["no_aim"])
            for week in distribution(api, 2)["weeks"]
        ]

    changed = {"case": "changed", "sentence": test_calendar.CHANGED}
    gone = {"case": "gone", "sentence": test_calendar.GONE}
    assert says() == [(3600, False, None), (1800, True, changed)]
    api.app.state.methodologies = Installed([])  # type: ignore[attr-defined]
    assert says() == [(3600, True, gone), (1800, True, gone)]


def test_four_weeks_have_an_aim_only_when_they_share_it(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # Five weeks: the first two in another phase, whose aim is another.
    mondays = [THIS_MONDAY - timedelta(weeks=back) for back in range(4, -1, -1)]
    for monday, phase in zip(mondays, ["base", "build", "build", "build", "build"], strict=True):
        store_plan(engine, athlete.id, monday, [easy(monday, 3600)], made_at=MADE_AT, phase=phase)

    before, this = distribution(api, 2)["weeks"]

    assert (before["four_weeks"]["aim"], before["four_weeks"]["no_aim"]) == (None, NOT_ONE)
    assert (this["four_weeks"]["aim"], this["four_weeks"]["no_aim"]) == (BUILD_AIM, None)
    assert this["four_weeks"]["planned"][0]["low"] == 4 * 3600


def test_the_aim_is_not_judged(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    """Pick 2: a week far from its aim says so nowhere."""
    store_plan(engine, athlete.id, MONDAY, [easy(MONDAY, 3600)], made_at=MADE_AT)
    ride(engine, athlete, MONDAY, power_time=packed({300: 3600.0}), intervals_ftp=200)

    said = str(before_this_one(api))

    assert "'high': 3600" in said
    assert not [word for word in ("verdict", "within", "below_min", "above_max") if word in said]


# --- how it reads -----------------------------------------------------------------------------


def test_the_sentences_are_worded_in_the_language_asked_for(
    api: TestClient, athlete: Athlete
) -> None:
    body = api.get(DISTRIBUTION, params={"weeks": 1}, headers={"Accept-Language": "pt"}).json()

    assert body["heart_rate_no_aim"].startswith("Um plano conta o tempo")
    week = body["weeks"][0]
    assert week["no_aim"]["sentence"].startswith("Nenhum plano foi gerado")
    assert week["four_weeks"]["no_aim"]["sentence"].startswith("Estas quatro semanas")


def test_a_year_takes_as_many_queries_as_a_week_and_writes_nothing(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    confirm(engine, athlete, "bike", "ftp", 200.0, date(2025, 1, 1))
    for back in range(54):
        monday = THIS_MONDAY - timedelta(weeks=back)
        ride(engine, athlete, monday, power_time=packed({150: 3600.0}))
        store_plan(engine, athlete.id, monday, [easy(monday, 3600)], made_at=MADE_AT)

    def rows() -> dict[str, list[Any]]:
        with Session(engine) as session:
            return {
                table.name: sorted(str(tuple(row)) for row in session.execute(select(table)))
                for table in Base.metadata.sorted_tables
            }

    # The first request after a start brings the accounts in.
    distribution(api, 1)
    before = rows()
    asked: list[str] = []

    def counted(_connection: Any, _cursor: Any, statement: str, *_rest: Any) -> None:
        asked.append(statement)

    event.listen(Engine, "before_cursor_execute", counted)
    try:
        distribution(api, 1)
        a_week = list(asked)
        asked.clear()
        year = distribution(api, 52)
    finally:
        event.remove(Engine, "before_cursor_execute", counted)

    assert len(year["weeks"]) == 52
    assert year["weeks"][0]["four_weeks"]["planned"][0]["seconds"] == 3 * 3600
    # The same questions; only the plans named in one of them are more.
    assert [one[:60] for one in asked] == [one[:60] for one in a_week]
    # Besides the session's: a sport's thresholds each, the laps, the activities, the
    # plans, and their weeks with the sessions; then, for the marks, the activities again
    # with what was said of their conditions and their check-ins.
    read = [found.group(1) for one in asked if (found := re.search(r"FROM (\w+)", one))]
    assert [one for one in read if one not in ("account", "athlete")] == [
        "threshold",
        "threshold",
        "threshold",
        "activity_lap",
        "activity",
        "plan",
        "plan_week",
        "activity",
        "activity_conditions",
        "activity_check_in",
    ]
    assert all(one.startswith("SELECT") for one in asked)
    assert rows() == before
