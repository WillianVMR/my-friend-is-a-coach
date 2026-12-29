"""The hours and the load of each week by sport (spec 4.3). Every value here is made up."""

from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.db.models import Athlete
from tests.api import test_calendar
from tests.api.made_up_plans import Made, edited, ftp_step, store_plan
from tests.api.test_calendar import CALENDAR, NOW, add

pytestmark = pytest.mark.db

# The application on a real database at noon on Tuesday 1 December 2026, with nobody and
# with the athlete logged in, as the Calendar's tests have it.
anonymous = test_calendar.anonymous
api = test_calendar.api
athlete = test_calendar.athlete

VOLUME = "/api/v1/stats/volume"

# The week that holds today, and the two before it.
THIS_MONDAY = date(2026, 11, 30)
MONDAY = date(2026, 11, 23)
EARLIER_MONDAY = date(2026, 11, 16)

MADE_AT = datetime(2026, 11, 18, 15, 0, tzinfo=UTC)

ZEROS = {"seconds": 0, "load": 0.0}

# With no workout marked hot or at altitude (`tests/api/test_stats_conditions.py`).
NONE_MARKED = {"hot": 0, "at_altitude": 0}


def easy(day: date, seconds: int, load: float) -> Made:
    """A made-up easy ride at 06:30."""
    return Made(
        day, time(6, 30), "Easy ride", load, ftp_step("work", seconds, (0.56, 0.75), (140, 188))
    )


def volume(api: TestClient, weeks: int | None = None) -> dict[str, Any]:
    response = api.get(VOLUME, params={} if weeks is None else {"weeks": weeks})
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


# --- asking -----------------------------------------------------------------------------------


def test_nobody_logged_in_is_refused(anonymous: TestClient) -> None:
    assert anonymous.get(VOLUME).status_code == 401


def test_no_athlete_answers_no_weeks(api: TestClient) -> None:
    assert volume(api) == {"today": None, "sports": [], "weeks": []}


@pytest.mark.parametrize("weeks", [0, 53])
def test_weeks_out_of_range_is_refused(api: TestClient, athlete: Athlete, weeks: int) -> None:
    assert api.get(VOLUME, params={"weeks": weeks}).status_code == 422


def test_twelve_weeks_are_answered_unless_asked_otherwise(
    api: TestClient, athlete: Athlete
) -> None:
    assert len(volume(api)["weeks"]) == 12


def test_volume_answers_the_weeks_ending_with_this_week(api: TestClient, athlete: Athlete) -> None:
    body = volume(api, 3)

    assert body["today"] == "2026-12-01"
    assert [(week["first_day"], week["last_day"], week["under_way"]) for week in body["weeks"]] == [
        ("2026-11-16", "2026-11-22", False),
        ("2026-11-23", "2026-11-29", False),
        ("2026-11-30", "2026-12-06", True),
    ]


def test_today_is_the_athletes_own_day(api: TestClient, athlete: Athlete) -> None:
    # Two in the morning of Monday 7 December in UTC is still Sunday where she lives.
    api.app.state.clock = lambda: datetime(2026, 12, 7, 2, 0, tzinfo=UTC)  # type: ignore[attr-defined]

    body = volume(api, 1)

    assert body["today"] == "2026-12-06"
    assert body["weeks"][0]["first_day"] == "2026-11-30"


# --- a week -----------------------------------------------------------------------------------


def test_a_week_is_the_calendars_week(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    # Three loads of ours whose sum depends on how they are added.
    add(engine, athlete, MONDAY, ours=0.1, moving_seconds=3600)
    add(engine, athlete, MONDAY, at="18:00", ours=0.2, moving_seconds=1800)
    add(engine, athlete, date(2026, 11, 29), ours=0.3, moving_seconds=None, elapsed_seconds=2725)
    # A load of ours not on the athlete's own CSS is not brought: Intervals.icu's is.
    add(
        engine,
        athlete,
        date(2026, 11, 25),
        sport="swim",
        type="Swim",
        ours=44.5,
        load_pace=100.0,
        load_pace_source="intervals",
        intervals_load=38,
        moving_seconds=2400,
    )
    # Neither a time nor a load.
    add(engine, athlete, EARLIER_MONDAY, sport="other", type="WeightTraining")
    # The first day of the four weeks, and today, a run with no time.
    add(engine, athlete, date(2026, 11, 9), intervals_load=61, moving_seconds=5400)
    add(engine, athlete, date(2026, 12, 1), sport="run", type="Run", intervals_load=25)
    _, _, skipped = store_plan(
        engine,
        athlete.id,
        MONDAY,
        [
            easy(MONDAY, 3600, 40.1),
            easy(date(2026, 11, 24), 2700, 30.2),
            easy(date(2026, 11, 26), 1800, 20.0),
        ],
        made_at=MADE_AT,
    )
    edited(engine, skipped, status="skipped", origin="manual")
    # This week was generated and then removed by hand.
    (removed,) = store_plan(
        engine, athlete.id, THIS_MONDAY, [easy(THIS_MONDAY, 3600, 40.0)], made_at=MADE_AT
    )
    edited(engine, removed, status="deleted", origin="manual")

    mine = volume(api, 4)["weeks"]

    calendar = api.get(CALENDAR, params={"from": "2026-11-09", "to": "2026-12-01"}).json()["weeks"]
    assert [week["first_day"] for week in mine] == [week["first_day"] for week in calendar]
    for week, theirs in zip(mine, calendar, strict=True):
        for name in ("activities", "seconds", "load"):
            assert week[name] == theirs["summary"][name], (week["first_day"], name)
        assert week["planned"] == (
            None
            if theirs["planned"] is None
            else {name: theirs["planned"][name] for name in ("sessions", "seconds", "load")}
        )
    # And the week worked out by hand.
    assert [week["activities"] for week in mine] == [1, 1, 4, 1]
    assert mine[2]["seconds"] == 3600 + 1800 + 2725 + 2400
    assert mine[2]["load"] == pytest.approx(38.6)
    assert mine[2]["planned"]["sessions"] == 2
    assert mine[2]["planned"]["seconds"] == 6300
    assert mine[3]["planned"] == {"sessions": 0, "seconds": 0, "load": 0.0}
    assert [week["planned"] is None for week in mine] == [True, True, False, False]


def test_a_copy_set_aside_and_a_deleted_activity_are_in_no_sum(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    kept = add(engine, athlete, MONDAY, intervals_load=50, moving_seconds=3600)
    add(
        engine,
        athlete,
        MONDAY,
        intervals_load=49,
        moving_seconds=3590,
        dedup_group_id=kept.id,
        is_canonical=False,
    )
    add(
        engine,
        athlete,
        MONDAY,
        sport="run",
        type="Run",
        intervals_load=30,
        moving_seconds=1800,
        deleted_at=NOW,
    )

    body = volume(api, 2)

    assert body["sports"] == ["bike"]
    week = body["weeks"][0]
    assert (week["activities"], week["seconds"], week["load"]) == (1, 3600, 50.0)
    assert week["four_weeks"]["seconds"] == 900


def test_by_sport_lists_the_sports_of_the_answer_in_order(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    add(engine, athlete, MONDAY, sport="swim", type="Swim", intervals_load=20, moving_seconds=2400)
    add(engine, athlete, THIS_MONDAY, intervals_load=50, moving_seconds=3600)

    body = volume(api, 2)

    assert body["sports"] == ["bike", "swim"]
    assert [week["by_sport"] for week in body["weeks"]] == [
        [
            {"sport": "bike", "activities": 0, "seconds": 0, "load": 0.0},
            {"sport": "swim", "activities": 1, "seconds": 2400, "load": 20.0},
        ],
        [
            {"sport": "bike", "activities": 1, "seconds": 3600, "load": 50.0},
            {"sport": "swim", "activities": 0, "seconds": 0, "load": 0.0},
        ],
    ]
    assert body["weeks"][1]["four_weeks"] == {
        "seconds": 1500,
        "load": 17.5,
        "by_sport": [
            {"sport": "bike", "seconds": 900, "load": 12.5},
            {"sport": "swim", "seconds": 600, "load": 5.0},
        ],
        "marked": NONE_MARKED,
    }


def test_strength_is_a_part_of_its_own_before_the_other_sports(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    other: dict[str, Any] = {"sport": "other", "intervals_load": 20, "moving_seconds": 2700}
    add(engine, athlete, MONDAY, **{**other, "type": "WeightTraining"})
    pilates = {**other, "type": "Pilates", "intervals_load": 11, "moving_seconds": 1800}
    add(engine, athlete, MONDAY, at="18:00", **pilates)
    add(engine, athlete, MONDAY, sport="swim", type="Swim", intervals_load=30, moving_seconds=2400)

    body = volume(api, 2)

    # Bike and run have no activity, so neither is listed.
    assert body["sports"] == ["swim", "strength", "other"]
    held, after = body["weeks"]
    assert (held["activities"], held["seconds"], held["load"]) == (3, 6900, 61.0)
    assert held["by_sport"] == [
        {"sport": "swim", "activities": 1, "seconds": 2400, "load": 30.0},
        {"sport": "strength", "activities": 1, "seconds": 2700, "load": 20.0},
        {"sport": "other", "activities": 1, "seconds": 1800, "load": 11.0},
    ]
    # A week with none of it lists it with zeros, as any sport of the answer.
    assert after["by_sport"][1] == {"sport": "strength", "activities": 0, **ZEROS}
    assert after["four_weeks"] == {
        "seconds": 1725,
        "load": 15.25,
        "by_sport": [
            {"sport": "swim", "seconds": 600, "load": 7.5},
            {"sport": "strength", "seconds": 675, "load": 5.0},
            {"sport": "other", "seconds": 450, "load": 2.75},
        ],
        "marked": NONE_MARKED,
    }


def test_strength_is_not_listed_where_there_is_none(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    add(engine, athlete, MONDAY, sport="other", type="Pilates", moving_seconds=1800)

    assert volume(api, 2)["sports"] == ["other"]


# --- the weeks before those answered ----------------------------------------------------------


def test_four_weeks_reach_before_the_first_week_answered(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # Two weeks answered, from Monday the 23rd: the 22nd is the day before them.
    add(
        engine,
        athlete,
        date(2026, 11, 22),
        sport="run",
        type="Run",
        intervals_load=40,
        moving_seconds=3600,
    )
    # Three weeks before the first one answered, the farthest read, and one day more.
    add(engine, athlete, date(2026, 11, 2), intervals_load=20, moving_seconds=1800)
    add(engine, athlete, date(2026, 11, 1), intervals_load=99, moving_seconds=9000)

    body = volume(api, 2)

    # A sport of the weeks before is a sport of the answer: its average is not zero.
    assert body["sports"] == ["bike", "run"]
    assert [week["activities"] for week in body["weeks"]] == [0, 0]
    assert [week["four_weeks"]["seconds"] for week in body["weeks"]] == [1350, 900]
    assert [week["four_weeks"]["load"] for week in body["weeks"]] == [15.0, 10.0]
    assert body["weeks"][1]["four_weeks"]["by_sport"] == [
        {"sport": "bike", **ZEROS},
        {"sport": "run", "seconds": 900, "load": 10.0},
    ]


def test_a_year_on_a_short_history(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    add(engine, athlete, MONDAY, intervals_load=50, moving_seconds=3600)
    add(engine, athlete, THIS_MONDAY, intervals_load=30, moving_seconds=1800)

    weeks = volume(api, 52)["weeks"]

    assert len(weeks) == 52
    assert [week["first_day"] for week in weeks] == [
        (THIS_MONDAY - timedelta(weeks=back)).isoformat() for back in range(51, -1, -1)
    ]
    for week in weeks[:50]:
        assert (week["activities"], week["seconds"], week["load"]) == (0, 0, 0.0)
        assert week["by_sport"] == [{"sport": "bike", "activities": 0, **ZEROS}]
        assert week["planned"] is None
        assert week["four_weeks"] == {
            **ZEROS,
            "by_sport": [{"sport": "bike", **ZEROS}],
            "marked": NONE_MARKED,
        }
    assert [week["seconds"] for week in weeks[50:]] == [3600, 1800]
