"""The log of the workouts marked hot or at altitude, and the marks on the sections of
Statistics (spec 4.3 and 16). Every activity and value here is made up. It is noon on Tuesday
1 December 2026 where the athlete lives.
"""

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.athlete.conditions_log import (
    AFTER_ALTITUDE,
    CONDITIONS_NOTE,
    HEART_RATE_IN_CONDITIONS,
)
from app.db.base import Base
from app.db.models import Activity, ActivityCheckIn, ActivityConditions, Athlete
from tests.accounts import TwoAccounts
from tests.api import test_calendar
from tests.api.made_up_plans import store_plan
from tests.api.test_calendar import NOW, add
from tests.api.test_readiness import every_statement, red_today, store
from tests.api.test_stats_distribution import beats, confirm, packed
from tests.api.test_stats_volume import easy

pytestmark = pytest.mark.db

anonymous = test_calendar.anonymous
api = test_calendar.api
athlete = test_calendar.athlete

STATS = "/api/v1/stats"
LOG = f"{STATS}/conditions"

TODAY = date(2026, 12, 1)
# The week that holds today, and the one before it.
THIS_MONDAY = date(2026, 11, 30)
MONDAY = date(2026, 11, 23)

NOT_MARKED = {"marked": False, "by": None}
NONE_MARKED = {"hot": 0, "at_altitude": 0}


def by(what: str) -> dict[str, Any]:
    return {"marked": True, "by": what}


def log(api: TestClient, weeks: int | None = None) -> dict[str, Any]:
    response = api.get(LOG, params={} if weeks is None else {"weeks": weeks})
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def say(
    engine: Engine, activity: Activity, hot: bool | None = None, at_altitude: bool | None = None
) -> None:
    with Session(engine) as session, session.begin():
        session.add(
            ActivityConditions(
                activity_id=activity.id, hot=hot, at_altitude=at_altitude, said_at=NOW
            )
        )


def heat(engine: Engine, activity: Activity) -> None:
    with Session(engine) as session, session.begin():
        session.add(
            ActivityCheckIn(activity_id=activity.id, feel="poor", reasons=["heat"], answered_at=NOW)
        )


def set_lines(engine: Engine, athlete: Athlete, hot: int | None, altitude: int | None) -> None:
    with Session(engine) as session, session.begin():
        row = session.get_one(Athlete, athlete.id)
        row.hot_from_c, row.altitude_from_m = hot, altitude


def outdoors(engine: Engine, athlete: Athlete, day: date, **values: Any) -> Activity:
    return add(engine, athlete, day, **{"type": "Ride", "moving_seconds": 3600, **values})


# --- asking -----------------------------------------------------------------------------------


def test_nobody_logged_in_is_refused(anonymous: TestClient) -> None:
    assert anonymous.get(LOG).status_code == 401


def test_no_athlete_answers_an_empty_log_and_its_note(api: TestClient) -> None:
    none = {"days_14": 0, "days_28": 0}

    assert log(api) == {
        "today": None,
        "hot_from_c": None,
        "altitude_from_m": None,
        "note": CONDITIONS_NOTE,
        "hot": none,
        "at_altitude": none,
        "sessions": [],
    }


@pytest.mark.parametrize("weeks", [0, 53])
def test_weeks_out_of_range_is_refused(api: TestClient, athlete: Athlete, weeks: int) -> None:
    assert api.get(LOG, params={"weeks": weeks}).status_code == 422


def test_the_note_is_in_the_language_asked_for(api: TestClient) -> None:
    said = api.get(LOG, headers={"Accept-Language": "pt"}).json()["note"]

    assert said == (
        "Um registro das condições em que você treinou."
        " Não é um conselho sobre treinar no calor ou em altitude."
    )


# --- the log ----------------------------------------------------------------------------------


def test_the_log_says_each_marked_workout_newest_first_with_what_marked_it(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    set_lines(engine, athlete, 28, 1800)
    warm = outdoors(engine, athlete, MONDAY, name="Warm ride", average_temp=30.6)
    high = outdoors(
        engine,
        athlete,
        TODAY,
        sport="run",
        type="Run",
        average_weather_temp=12.0,
        average_temp=33.0,
        average_altitude=2100.4,
    )
    heat(engine, high)
    swim = outdoors(engine, athlete, MONDAY, at="18:00", sport="swim", type="Swim")
    say(engine, swim, hot=True)
    # Marked by nothing: a swim, whatever its temperature, and a mark taken away by hand.
    outdoors(engine, athlete, MONDAY, sport="swim", type="Swim", average_temp=31.0)
    taken = outdoors(engine, athlete, MONDAY, average_temp=35.0)
    say(engine, taken, hot=False)

    body = log(api)

    assert (body["today"], body["hot_from_c"], body["altitude_from_m"]) == ("2026-12-01", 28, 1800)
    assert body["sessions"] == [
        {
            "activity_id": str(high.id),
            "day": "2026-12-01",
            "start": "2026-12-01T10:00:00Z",
            "sport": "run",
            "type": "Run",
            "name": None,
            "hot": by("check_in"),
            "at_altitude": by("number"),
            "temperature_c": 12,
            "temperature_source": "weather",
            "altitude_m": 2100,
        },
        {
            "activity_id": str(swim.id),
            "day": "2026-11-23",
            "start": "2026-11-23T18:00:00Z",
            "sport": "swim",
            "type": "Swim",
            "name": None,
            "hot": by("hand"),
            "at_altitude": NOT_MARKED,
            "temperature_c": None,
            "temperature_source": None,
            "altitude_m": None,
        },
        {
            "activity_id": str(warm.id),
            "day": "2026-11-23",
            "start": "2026-11-23T10:00:00Z",
            "sport": "bike",
            "type": "Ride",
            "name": "Warm ride",
            "hot": by("number"),
            "at_altitude": NOT_MARKED,
            "temperature_c": 31,
            "temperature_source": "device",
            "altitude_m": None,
        },
    ]
    assert body["hot"] == {"days_14": 3, "days_28": 3}
    assert body["at_altitude"] == {"days_14": 1, "days_28": 1}
    # Each as the workout's own page says it.
    for one in body["sessions"]:
        page = api.get(f"/api/v1/activities/{one['activity_id']}").json()["conditions"]
        for mark in ("hot", "at_altitude"):
            assert page[mark] == {**one[mark], "removed": False}
        for name in ("temperature_c", "temperature_source", "altitude_m"):
            assert page[name] == one[name]


def test_the_counts_are_of_28_days_whatever_the_weeks_and_the_list_of_the_weeks(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    for back in (0, 13, 14, 27, 28):
        say(engine, outdoors(engine, athlete, TODAY - timedelta(days=back)), hot=True)

    def listed(weeks: int) -> list[str]:
        body = log(api, weeks)
        assert body["hot"] == {"days_14": 2, "days_28": 4}
        assert body["at_altitude"] == {"days_14": 0, "days_28": 0}
        return [one["day"] for one in body["sessions"]]

    # This week began yesterday; the one before it holds none.
    assert listed(1) == listed(2) == ["2026-12-01"]
    assert listed(3) == ["2026-12-01", "2026-11-18", "2026-11-17"]
    assert len(listed(52)) == 5


def test_only_workouts_that_count_are_logged_and_a_copys_word_is_the_workouts(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    kept = outdoors(engine, athlete, MONDAY)
    with Session(engine) as session, session.begin():
        session.get_one(Activity, kept.id).dedup_group_id = kept.id
    copy = outdoors(engine, athlete, MONDAY, dedup_group_id=kept.id, is_canonical=False)
    say(engine, copy, at_altitude=True)
    say(engine, outdoors(engine, athlete, MONDAY, deleted_at=NOW), hot=True)

    body = log(api)

    assert [one["activity_id"] for one in body["sessions"]] == [str(kept.id)]
    assert (body["hot"]["days_14"], body["at_altitude"]["days_14"]) == (0, 1)


def test_each_account_reads_its_own_log(two: TwoAccounts) -> None:
    two.app.state.clock = lambda: NOW
    with Session(two.engine) as session:
        owner, second = (session.get_one(Athlete, id) for id in (two.owner_id, two.second_id))
    mine = outdoors(two.engine, owner, MONDAY)
    say(two.engine, mine, hot=True)
    set_lines(two.engine, second, 25, None)

    assert [one["activity_id"] for one in log(two.owner)["sessions"]] == [str(mine.id)]
    assert log(two.owner)["hot_from_c"] is None
    theirs = log(two.second)
    assert (theirs["sessions"], theirs["hot_from_c"], theirs["hot"]["days_28"]) == ([], 25, 0)


def test_the_log_writes_nothing_and_asks_the_same_whatever_the_weeks(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    for back in range(0, 300, 9):
        say(engine, outdoors(engine, athlete, TODAY - timedelta(days=back)), hot=True)

    def rows() -> dict[str, list[str]]:
        with Session(engine) as session:
            return {
                table.name: sorted(str(tuple(row)) for row in session.execute(select(table)))
                for table in Base.metadata.sorted_tables
            }

    # The first request after a start brings the accounts in.
    log(api, 1)
    before = rows()
    with every_statement() as a_week:
        log(api, 1)
    with every_statement() as a_year:
        log(api, 52)

    assert len(a_year) == len(a_week)
    for table in ("activity_conditions", "activity_check_in"):
        assert len([one for one in a_year if f"FROM {table}" in one]) == 1
    assert all(one.lstrip().upper().startswith("SELECT") for one in a_year)
    assert rows() == before


# --- the marks on the other sections ----------------------------------------------------------

BY_WEEK = ("volume", "distribution", "compliance")


@pytest.fixture
def history(engine: Engine, athlete: Athlete) -> list[Activity]:
    """A made-up history every section has something to say of: a plan, thresholds, times in
    the zones, nights, and a workout of each kind. A ride of Tuesday the 24th, a run of
    Monday the 30th, and a swim of Wednesday the 4th, three weeks before."""
    confirm(engine, athlete, "bike", "ftp", 250, date(2026, 1, 1))
    confirm(engine, athlete, "bike", "lthr", 160, date(2026, 1, 1))
    confirm(engine, athlete, "run", "lthr", 170, date(2026, 1, 1))
    store(engine, athlete, red_today())
    store_plan(
        engine,
        athlete.id,
        MONDAY,
        [easy(date(2026, 11, 24), 3600, 50.0), easy(date(2026, 11, 26), 1800, 20.0)],
        made_at=datetime(2026, 11, 18, 15, 0, tzinfo=UTC),
    )
    return [
        outdoors(
            engine,
            athlete,
            date(2026, 11, 24),
            ours=55.0,
            average_temp=33.0,
            average_altitude=2300.0,
            power_time=packed({150: 2400.0, 230: 1200.0}),
            hr_time=beats({130: 2000.0, 165: 1600.0}),
        ),
        outdoors(
            engine,
            athlete,
            THIS_MONDAY,
            sport="run",
            type="Run",
            ours=40.0,
            average_temp=33.0,
            average_altitude=2300.0,
            hr_time=beats({140: 3600.0}),
        ),
        outdoors(engine, athlete, date(2026, 11, 4), sport="swim", type="Swim", intervals_load=30),
    ]


def read(api: TestClient, name: str) -> dict[str, Any]:
    params = {"days": 10} if name == "wellness" else {"weeks": 3}
    response = api.get(f"{STATS}/{name}", params=params)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def without_marks(name: str, body: dict[str, Any]) -> dict[str, Any]:
    """The answer with what the marks added taken out."""
    added = {"marked", "heart_rate_note", "after_altitude"}

    def bare(held: dict[str, Any]) -> dict[str, Any]:
        return {name: value for name, value in held.items() if name not in added}

    if name == "wellness":
        return {**bare(body), "days": [bare(one) for one in body["days"]]}
    return {
        **body,
        "weeks": [{**bare(week), "four_weeks": bare(week["four_weeks"])} for week in body["weeks"]],
    }


def by_hand(engine: Engine, athlete: Athlete, history: list[Activity]) -> None:
    for one in history:
        say(engine, one, hot=True, at_altitude=True)


def by_check_in(engine: Engine, athlete: Athlete, history: list[Activity]) -> None:
    for one in history:
        heat(engine, one)


def by_number(engine: Engine, athlete: Athlete, history: list[Activity]) -> None:
    set_lines(engine, athlete, 20, 1000)


@pytest.mark.parametrize("mark", [by_hand, by_check_in, by_number])
@pytest.mark.parametrize("name", [*BY_WEEK, "wellness"])
def test_a_mark_changes_nothing_a_section_answered_before(
    api: TestClient,
    engine: Engine,
    athlete: Athlete,
    history: list[Activity],
    name: str,
    mark: Callable[[Engine, Athlete, list[Activity]], None],
) -> None:
    before = read(api, name)

    # With nothing marked, what the marks added says nothing.
    if name == "wellness":
        assert before["after_altitude"] == AFTER_ALTITUDE
        assert not any(one["after_altitude"] for one in before["days"])
        assert any(one["hrv"]["state"] == "flagged" for one in before["days"])
    else:
        for week in before["weeks"]:
            for held in (week, week["four_weeks"]):
                assert held["marked"] == NONE_MARKED
                assert held.get("heart_rate_note") is None

    mark(engine, athlete, history)
    after = read(api, name)

    assert without_marks(name, after) == without_marks(name, before)
    # And the mark did reach the answer, but for heat, which no night speaks of.
    assert (after != before) == (name != "wellness" or mark is not by_check_in)


@pytest.mark.parametrize("name", BY_WEEK)
def test_a_week_and_its_four_say_how_many_are_marked(
    api: TestClient, engine: Engine, history: list[Activity], name: str
) -> None:
    ride, run, swim = history
    say(engine, ride, hot=True, at_altitude=True)
    heat(engine, run)
    say(engine, swim, at_altitude=True)

    weeks = read(api, name)["weeks"]

    assert [(week["marked"]["hot"], week["marked"]["at_altitude"]) for week in weeks] == [
        (0, 0),
        (1, 1),
        (1, 0),
    ]
    # The swim's week, that of 2 November, is among the four of the first two alone.
    fours = [week["four_weeks"]["marked"] for week in weeks]
    assert [(four["hot"], four["at_altitude"]) for four in fours] == [(0, 1), (1, 2), (2, 1)]


def test_the_view_by_heart_rate_has_its_note_where_a_workout_is_marked(
    api: TestClient, engine: Engine, history: list[Activity]
) -> None:
    ride, _, _ = history
    say(engine, ride, at_altitude=True)

    weeks = read(api, "distribution")["weeks"]

    assert [week["heart_rate_note"] for week in weeks] == [None, HEART_RATE_IN_CONDITIONS, None]
    assert [week["four_weeks"]["heart_rate_note"] for week in weeks] == [
        None,
        HEART_RATE_IN_CONDITIONS,
        HEART_RATE_IN_CONDITIONS,
    ]
    worded = api.get(
        f"{STATS}/distribution", params={"weeks": 2}, headers={"Accept-Language": "es"}
    ).json()
    assert worded["weeks"][0]["heart_rate_note"].startswith("La frecuencia cardíaca sale más alta")


def test_a_night_after_a_day_at_altitude_is_the_next_days(
    api: TestClient, engine: Engine, athlete: Athlete, history: list[Activity]
) -> None:
    ride, run, _ = history
    say(engine, ride, at_altitude=True)
    # Heat says nothing of a night, and today's altitude is the next night's.
    say(engine, run, hot=True)
    say(engine, outdoors(engine, athlete, TODAY), at_altitude=True)
    # The day before the first one answered, 22 November.
    say(engine, outdoors(engine, athlete, date(2026, 11, 21)), at_altitude=True)

    days = read(api, "wellness")["days"]

    assert [one["day"] for one in days if one["after_altitude"]] == ["2026-11-22", "2026-11-25"]


def test_the_calendars_readiness_is_as_it_was(
    api: TestClient, engine: Engine, athlete: Athlete, history: list[Activity]
) -> None:
    def week() -> Any:
        return api.get("/api/v1/calendar", params={"from": "2026-11-23", "to": "2026-12-01"}).json()

    before = week()
    by_hand(engine, athlete, history)
    by_number(engine, athlete, history)

    assert week() == before
