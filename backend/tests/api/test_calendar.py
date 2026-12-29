"""What the Calendar reads (spec 4.1 and 16). Every activity and every number here is made up."""

import itertools
from collections.abc import Iterator
from datetime import UTC, date, datetime, time
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.athlete.compute import MODEL_VERSION
from app.athlete.daily import rebuild_daily_load
from app.db.base import Base
from app.db.models import Activity, ActivityFlag, Athlete, DailyLoad
from app.main import create_app
from app.methodology.loader import Installed
from app.planner.model import PlannedStep, Snapshot
from tests.accounts import whose
from tests.api.made_up_plans import ANOTHER_HASH, Made, edited, ftp_step, repeat, store_plan
from tests.conftest import TEST_PASSWORD, make_settings

pytestmark = pytest.mark.db

CALENDAR = "/api/v1/calendar"

# Noon on Tuesday 1 December 2026 where the athlete lives (America/Sao_Paulo,
# three hours behind UTC).
NOW = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)

# The week most tests look at, asked for by its Wednesday.
MONDAY = date(2026, 11, 23)
WEDNESDAY = date(2026, 11, 25)
SUNDAY = date(2026, 11, 29)
THE_WEEK = {"from": "2026-11-25", "to": "2026-11-25"}

NOVEMBER = {"from": "2026-11-01", "to": "2026-11-30"}

_numbers = itertools.count(100001)


@pytest.fixture
def anonymous(migrated_database: str) -> Iterator[TestClient]:
    """The application on a real database, with nobody logged in. It is noon on 1 December."""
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


def add(
    engine: Engine,
    athlete: Athlete,
    day: date,
    *,
    at: str = "10:00",
    ours: float | None = None,
    **values: Any,
) -> Activity:
    """An activity that started on `day` at `at`, in UTC: seven in the morning for the athlete."""
    values.setdefault("intervals_id", f"i{next(_numbers)}")
    values.setdefault("sport", "bike")
    values.setdefault("type", "VirtualRide")
    values.setdefault("local_date", day)
    values.setdefault("load", ours)
    # A load of ours counts only when the current formulas made it.
    values.setdefault("model_version", MODEL_VERSION if ours is not None else None)
    with Session(engine, expire_on_commit=False) as session, session.begin():
        activity = Activity(
            athlete_id=athlete.id,
            start_time=datetime.combine(day, time.fromisoformat(at), tzinfo=UTC),
            raw={},
            **values,
        )
        session.add(activity)
    return activity


def add_standing(
    engine: Engine,
    athlete: Athlete,
    day: date,
    *,
    sport: str = "all",
    fitness: float = 40.0,
    fatigue: float = 50.0,
    load: float = 0.0,
) -> None:
    """One stored day of the daily series."""
    with Session(engine) as session, session.begin():
        session.add(
            DailyLoad(
                athlete_id=athlete.id,
                local_date=day,
                sport=sport,
                load=load,
                fitness_load=load,
                fitness=fitness,
                fatigue=fatigue,
                form=fitness - fatigue,
            )
        )


def the_week(api: TestClient) -> dict[str, Any]:
    weeks = api.get(CALENDAR, params=THE_WEEK).json()["weeks"]
    assert len(weeks) == 1
    week: dict[str, Any] = weeks[0]
    return week


def on(week: dict[str, Any], day: date) -> list[dict[str, Any]]:
    """The activities the week shows on one of its days."""
    (found,) = [one for one in week["days"] if one["day"] == day.isoformat()]
    activities: list[dict[str, Any]] = found["activities"]
    return activities


# --- asking -----------------------------------------------------------------------------------


def test_the_calendar_needs_a_login(anonymous: TestClient) -> None:
    assert anonymous.get(CALENDAR, params=THE_WEEK).status_code == 401


def test_before_the_first_sync_there_is_nothing_to_show(api: TestClient) -> None:
    response = api.get(CALENDAR, params=THE_WEEK)

    assert response.status_code == 200
    assert response.json() == {
        "timezone": None,
        "today": None,
        "series_last_day": None,
        "weeks": [],
        "matches": [],
        "missed": [],
        "unplanned": [],
        "readiness": None,
    }


@pytest.mark.parametrize("params", [{}, {"from": "2026-11-01"}, {"to": "2026-11-30"}])
def test_the_period_has_to_be_named(api: TestClient, params: dict[str, str]) -> None:
    assert api.get(CALENDAR, params=params).status_code == 422


def test_a_period_that_ends_before_it_starts_is_refused(api: TestClient) -> None:
    response = api.get(CALENDAR, params={"from": "2026-11-30", "to": "2026-11-01"})

    assert response.status_code == 422
    assert response.json() == {"detail": "The period ends before it starts"}


def test_a_period_of_up_to_92_days_is_answered(api: TestClient, athlete: Athlete) -> None:
    response = api.get(CALENDAR, params={"from": "2026-01-01", "to": "2026-04-02"})

    assert response.status_code == 200


def test_a_longer_period_is_refused(api: TestClient, athlete: Athlete) -> None:
    response = api.get(CALENDAR, params={"from": "2026-01-01", "to": "2026-04-03"})

    assert response.status_code == 422
    assert response.json() == {"detail": "The period is longer than 92 days"}


# --- weeks and days ---------------------------------------------------------------------------


def test_a_day_is_answered_with_its_whole_week_from_monday_to_sunday(
    api: TestClient, athlete: Athlete
) -> None:
    week = the_week(api)

    assert week["first_day"] == "2026-11-23"
    assert week["last_day"] == "2026-11-29"
    assert [day["day"] for day in week["days"]] == [f"2026-11-{number}" for number in range(23, 30)]


def test_a_month_is_answered_with_every_week_that_shares_a_day_with_it(
    api: TestClient, athlete: Athlete
) -> None:
    weeks = api.get(CALENDAR, params=NOVEMBER).json()["weeks"]

    # 1 November 2026 is a Sunday and the 30th a Monday.
    assert [week["first_day"] for week in weeks] == [
        "2026-10-26",
        "2026-11-02",
        "2026-11-09",
        "2026-11-16",
        "2026-11-23",
        "2026-11-30",
    ]
    assert weeks[-1]["last_day"] == "2026-12-06"


def test_a_week_with_nothing_in_it_still_has_its_days_and_adds_up_to_nothing(
    api: TestClient, athlete: Athlete
) -> None:
    week = the_week(api)

    assert [day["activities"] for day in week["days"]] == [[]] * 7
    # Nothing generated: nothing planned on any day, and no planned figures.
    assert [day["planned"] for day in week["days"]] == [[]] * 7
    assert week["planned"] is None
    assert week["summary"] == {
        "activities": 0,
        "seconds": 0,
        "load": 0.0,
        "load_sources": {"ours": 0, "total": 0},
        "fitness": None,
        "fatigue": None,
        "form": None,
        "as_of": None,
    }


def test_the_answer_says_which_day_it_is_for_the_athlete_and_in_which_time_zone(
    anonymous: TestClient, api: TestClient, athlete: Athlete
) -> None:
    # Half past one at night in UTC is still the evening before in São Paulo.
    anonymous.app.state.clock = lambda: datetime(2026, 12, 1, 1, 30, tzinfo=UTC)  # type: ignore[attr-defined]

    body = api.get(CALENDAR, params=THE_WEEK).json()

    assert body["today"] == "2026-11-30"
    assert body["timezone"] == "America/Sao_Paulo"


def whens(api: TestClient, day: str) -> list[str]:
    """When each day of the week of `day` is, Monday first."""
    body = api.get(CALENDAR, params={"from": day, "to": day}).json()
    return [one["when"] for one in body["weeks"][0]["days"]]


def test_a_day_says_whether_it_is_past_today_or_to_come(api: TestClient, athlete: Athlete) -> None:
    # Today is Tuesday 1 December.
    assert whens(api, "2026-12-03") == ["past", "today"] + ["to_come"] * 5


def test_a_week_without_today_is_wholly_past_or_wholly_to_come(
    api: TestClient, athlete: Athlete
) -> None:
    assert whens(api, "2026-11-25") == ["past"] * 7
    assert whens(api, "2026-12-09") == ["to_come"] * 7


def test_when_a_day_is_goes_by_the_athletes_time_zone(
    anonymous: TestClient, api: TestClient, athlete: Athlete
) -> None:
    # Half past one on Tuesday in UTC, still Monday evening in São Paulo.
    anonymous.app.state.clock = lambda: datetime(2026, 12, 1, 1, 30, tzinfo=UTC)  # type: ignore[attr-defined]

    assert whens(api, "2026-12-01") == ["today"] + ["to_come"] * 6


# --- an activity ------------------------------------------------------------------------------


def test_an_activity_carries_what_a_card_shows(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    ride = add(
        engine,
        athlete,
        WEDNESDAY,
        at="10:05:12",
        intervals_id="i100001",
        name="Morning trainer ride",
        moving_seconds=3600,
        elapsed_seconds=3725,
        distance_m=31250.5,
        ours=61.5,
        intervals_load=64,
    )

    assert on(the_week(api), WEDNESDAY) == [
        {
            "id": str(ride.id),
            "intervals_id": "i100001",
            "start_time": "2026-11-25T10:05:12Z",
            "sport": "bike",
            "type": "VirtualRide",
            "strength": False,
            "name": "Morning trainer ride",
            "seconds": 3600,
            "distance_m": 31250.5,
            "load": 61.5,
            "load_source": "ours",
            "counts": True,
            "duplicate_group": None,
            "flags": [],
        }
    ]


def test_an_activity_says_whether_it_is_strength(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    add(engine, athlete, WEDNESDAY, at="08:00", sport="other", type="WeightTraining")
    add(engine, athlete, WEDNESDAY, at="10:00", sport="other", type="Pilates")
    add(engine, athlete, WEDNESDAY, at="12:00")

    shown = [(one["sport"], one["strength"]) for one in on(the_week(api), WEDNESDAY)]

    # Filed under the other sports all the same.
    assert shown == [("other", True), ("other", False), ("bike", False)]


def flag(engine: Engine, activity: Activity, kind: str, start: float, end: float) -> None:
    """Say that a stream check flagged a stretch of an activity's recording (spec 7.4)."""
    with Session(engine) as session, session.begin():
        session.add(
            ActivityFlag(activity_id=activity.id, kind=kind, start_seconds=start, end_seconds=end)
        )


def test_an_activity_says_which_kinds_of_flag_its_recording_carries_each_once(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    clean = add(engine, athlete, WEDNESDAY, at="08:00")
    flagged = add(engine, athlete, WEDNESDAY, at="10:00")
    flag(engine, flagged, "gap", 600.0, 720.0)
    flag(engine, flagged, "hr_dropout", 100.0, 130.0)
    flag(engine, flagged, "hr_dropout", 900.0, 915.0)
    flag(engine, flagged, "power_spike", 1867.0, 1867.0)

    shown = {one["id"]: one["flags"] for one in on(the_week(api), WEDNESDAY)}

    # The card needs to know that there is something, not where: always in this order.
    assert shown == {
        str(clean.id): [],
        str(flagged.id): ["power_spike", "hr_dropout", "gap"],
    }


def test_an_activity_sits_on_its_day_on_the_athletes_calendar(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # Half past ten in the evening of Tuesday in São Paulo is already Wednesday in UTC.
    late = add(engine, athlete, WEDNESDAY, at="01:30", local_date=date(2026, 11, 24))

    week = the_week(api)

    assert [activity["id"] for activity in on(week, date(2026, 11, 24))] == [str(late.id)]
    assert on(week, WEDNESDAY) == []


def test_the_activities_of_a_day_come_in_the_order_they_started(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    evening = add(engine, athlete, WEDNESDAY, at="21:00", sport="run", type="Run")
    morning = add(engine, athlete, WEDNESDAY, at="09:00", sport="swim", type="Swim")

    assert [activity["id"] for activity in on(the_week(api), WEDNESDAY)] == [
        str(morning.id),
        str(evening.id),
    ]


def test_without_a_moving_time_an_activity_took_the_time_from_start_to_finish(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    add(engine, athlete, WEDNESDAY, sport="other", type="Pilates", elapsed_seconds=2700)

    (pilates,) = on(the_week(api), WEDNESDAY)

    assert pilates["seconds"] == 2700


def test_an_activity_gone_from_intervals_icu_is_not_shown(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    add(engine, athlete, WEDNESDAY, moving_seconds=3600, intervals_load=50, deleted_at=NOW)

    week = the_week(api)

    assert on(week, WEDNESDAY) == []
    assert week["summary"]["activities"] == 0


# --- whose load -------------------------------------------------------------------------------


def test_the_load_is_intervals_icus_where_we_have_none_and_says_so(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    add(engine, athlete, WEDNESDAY, sport="swim", type="Swim", intervals_load=38)

    (swim,) = on(the_week(api), WEDNESDAY)

    assert swim["load"] == 38.0
    assert swim["load_source"] == "intervals"


@pytest.mark.parametrize(
    ("css", "source", "load"),
    [
        # Ours on Intervals.icu's CSS is stored and not counted (the athlete's
        # decision of 2026-12-07): its own 38 is shown and summed.
        (80.0, "intervals", 38.0),
        # On the athlete's own CSS, held on the swim's day, ours is.
        (100.0, "ours", 72.9),
    ],
)
def test_a_swims_load_of_ours_is_shown_and_summed_only_on_the_athletes_own_css(
    api: TestClient, engine: Engine, athlete: Athlete, css: float, source: str, load: float
) -> None:
    add(
        engine,
        athlete,
        WEDNESDAY,
        sport="swim",
        type="Swim",
        intervals_load=38,
        load=72.9,
        load_pace=css,
        load_pace_source=source,
    )

    week = the_week(api)
    (swim,) = on(week, WEDNESDAY)

    assert (swim["load"], swim["load_source"]) == (load, source)
    assert week["summary"]["load"] == load
    assert week["summary"]["load_sources"] == {"ours": int(source == "ours"), "total": 1}


def test_a_load_of_ours_from_older_formulas_is_not_shown_as_ours(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    add(
        engine,
        athlete,
        WEDNESDAY,
        load=61.5,
        model_version=MODEL_VERSION - 1,
        intervals_load=64,
    )

    (ride,) = on(the_week(api), WEDNESDAY)

    assert ride["load"] == 64.0
    assert ride["load_source"] == "intervals"


def test_an_activity_with_no_load_from_either_side_shows_none(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    add(engine, athlete, WEDNESDAY, sport="other", type="Yoga")

    (yoga,) = on(the_week(api), WEDNESDAY)

    assert yoga["load"] is None
    assert yoga["load_source"] is None


# --- copies of one workout --------------------------------------------------------------------


def test_a_copy_set_aside_is_shown_right_after_the_one_that_counts(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # The watch started half a minute before Zwift, whose file is the one that counts.
    swim = add(engine, athlete, WEDNESDAY, at="10:05:50", sport="swim", type="Swim")
    counted = add(engine, athlete, WEDNESDAY, at="10:06:10", ours=61.5, moving_seconds=3600)
    copy = add(
        engine,
        athlete,
        WEDNESDAY,
        at="10:05:40",
        type="Ride",
        intervals_load=58,
        moving_seconds=3590,
        dedup_group_id=counted.id,
        is_canonical=False,
    )
    with Session(engine) as session, session.begin():
        session.get_one(Activity, counted.id).dedup_group_id = counted.id

    shown = on(the_week(api), WEDNESDAY)

    assert [(one["id"], one["counts"]) for one in shown] == [
        (str(swim.id), True),
        (str(counted.id), True),
        (str(copy.id), False),
    ]
    assert shown[0]["duplicate_group"] is None
    assert shown[1]["duplicate_group"] == shown[2]["duplicate_group"] == str(counted.id)
    # The copy still says what it recorded.
    assert (shown[2]["seconds"], shown[2]["load"], shown[2]["load_source"]) == (
        3590,
        58.0,
        "intervals",
    )


def test_a_copy_set_aside_is_left_out_of_what_the_week_adds_up_to(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    counted = add(engine, athlete, WEDNESDAY, ours=61.5, moving_seconds=3600)
    add(
        engine,
        athlete,
        WEDNESDAY,
        type="Ride",
        intervals_load=58,
        moving_seconds=3590,
        dedup_group_id=counted.id,
        is_canonical=False,
    )

    summary = the_week(api)["summary"]

    assert summary["activities"] == 1
    assert summary["seconds"] == 3600
    assert summary["load"] == 61.5
    assert summary["load_sources"] == {"ours": 1, "total": 1}


# --- what a week adds up to -------------------------------------------------------------------


def test_a_week_adds_up_the_time_and_load_of_its_own_activities(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    add(engine, athlete, MONDAY, ours=61.5, moving_seconds=3600)
    add(engine, athlete, SUNDAY, sport="swim", type="Swim", intervals_load=38, moving_seconds=3000)
    add(engine, athlete, SUNDAY, sport="other", type="Yoga", moving_seconds=1200)
    # The Sunday before and the Monday after belong to other weeks.
    add(engine, athlete, date(2026, 11, 22), intervals_load=90, moving_seconds=5400)
    add(engine, athlete, date(2026, 11, 30), intervals_load=70, moving_seconds=4200)

    summary = the_week(api)["summary"]

    assert summary["activities"] == 3
    assert summary["seconds"] == 7800
    assert summary["load"] == 99.5
    assert summary["load_sources"] == {"ours": 1, "total": 2}


def test_a_finished_week_stands_where_all_sports_together_stood_on_its_sunday(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    add_standing(engine, athlete, date(2026, 11, 28), fitness=40.5, fatigue=55.0)
    add_standing(engine, athlete, SUNDAY, fitness=41.0, fatigue=50.5)
    add_standing(engine, athlete, SUNDAY, sport="bike", fitness=30.0, fatigue=33.0)

    summary = the_week(api)["summary"]

    assert (summary["fitness"], summary["fatigue"], summary["form"]) == (41.0, 50.5, -9.5)
    assert summary["as_of"] == "2026-11-29"


def test_the_week_the_series_ends_in_stands_where_the_series_ends(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # The last sync was on Tuesday: the series is not carried forward to Sunday.
    add_standing(engine, athlete, MONDAY, fitness=39.5, fatigue=52.0)
    add_standing(engine, athlete, date(2026, 11, 24), fitness=40.0, fatigue=55.0)

    body = api.get(CALENDAR, params=THE_WEEK).json()

    summary = body["weeks"][0]["summary"]
    assert (summary["fitness"], summary["fatigue"], summary["form"]) == (40.0, 55.0, -15.0)
    assert summary["as_of"] == "2026-11-24"
    assert body["series_last_day"] == "2026-11-24"


def test_a_week_the_series_does_not_reach_stands_nowhere(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    add_standing(engine, athlete, date(2026, 11, 22))

    body = api.get(CALENDAR, params=THE_WEEK).json()

    summary = body["weeks"][0]["summary"]
    assert (summary["fitness"], summary["fatigue"], summary["form"]) == (None, None, None)
    assert summary["as_of"] is None
    assert body["series_last_day"] == "2026-11-22"


def test_a_week_adds_up_to_the_days_behind_its_fitness(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    add(engine, athlete, MONDAY, ours=61.25, intervals_load=64, moving_seconds=3600)
    add(engine, athlete, WEDNESDAY, sport="swim", type="Swim", intervals_load=38)
    add(engine, athlete, WEDNESDAY, sport="other", type="WeightTraining", intervals_load=12)
    add(engine, athlete, SUNDAY, load=80.0, model_version=MODEL_VERSION - 1, intervals_load=77)
    rebuild_daily_load(engine, whose(engine), now=NOW)
    with Session(engine) as session:
        stored = {
            row.local_date: row
            for row in session.scalars(select(DailyLoad).where(DailyLoad.sport == "all"))
        }

    summary = the_week(api)["summary"]

    days = [date(2026, 11, number) for number in range(23, 30)]
    assert summary["load"] == pytest.approx(sum(stored[day].load for day in days))
    assert summary["load"] == pytest.approx(61.25 + 38 + 12 + 77)
    assert summary["fitness"] == stored[SUNDAY].fitness
    assert summary["fatigue"] == stored[SUNDAY].fatigue


# --- what is planned (step 12 of stage 2) -----------------------------------------------------
#
# The plans are stored by hand (`tests.api.made_up_plans`), with the Polarized
# file's hash unless a test says otherwise; the application has the shipped
# files installed. Its intensity distribution, for a week of its build phase
# (the file's own, with no override): low target 0.93, min 0.85, max 0.97;
# moderate 0.00, 0.00, 0.05; high 0.07, 0.03, 0.15. Its base phase overrides
# low to target 0.95, max 0.98 and high to target 0.05, min 0.02. A week under
# 4 h (14,400 s) of planned time may miss a bound by 15 min (900 s).

# Wednesday 18 November 2026, when the plans were made; a later one replaces a week.
MADE_AT = datetime(2026, 11, 18, 15, 0, tzinfo=UTC)
LATER = datetime(2026, 11, 19, 15, 0, tzinfo=UTC)

TUESDAY = date(2026, 11, 24)
THURSDAY = date(2026, 11, 26)
SATURDAY = date(2026, 11, 28)

KEY = {"case": "key", "sentence": "One of the week's key sessions."}
LONG = {"case": "long", "sentence": "The week's long ride."}
FILL = {"case": "fill", "sentence": "Easy riding that brings the week to its load."}

CHANGED = (
    "The methodology file has changed since this week was planned, so its target is not shown."
)
GONE = (
    "The methodology this week was planned with is no longer installed, so its target is not shown."
)

# Short intervals on Tuesday at 17:00: 900 s warm-up, 5 x (180 s at 106-120% of
# FTP, 180 s at 40-55%), 600 s cool-down: 900 + 5 x 360 + 600 = 3,300 s. Low
# 900 + 5 x 180 + 600 = 2,400 s (a middle of 0.655 or 0.475, under 0.75); high
# 5 x 180 = 900 s (a middle of 1.13, above 1.00).
INTERVALS = Made(
    TUESDAY,
    time(17, 0),
    "Short intervals",
    70.0,
    ftp_step("warmup", 900, (0.56, 0.75), (140, 188)),
    repeat(
        5,
        ftp_step("work", 180, (1.06, 1.20), (265, 300)),
        ftp_step("recovery", 180, (0.40, 0.55), (100, 138)),
    ),
    ftp_step("cooldown", 600, (0.40, 0.55), (100, 138)),
    reason="key",
)
# A tempo on Thursday at 18:00: 600 + 2,400 + 600 = 3,600 s. Low 1,200 s;
# moderate 2,400 s (a middle of 0.85, above 0.75 and not above 1.00).
TEMPO = Made(
    THURSDAY,
    time(18, 0),
    "Tempo",
    55.25,
    ftp_step("warmup", 600, (0.56, 0.75), (140, 188)),
    ftp_step("work", 2_400, (0.80, 0.90), (200, 225)),
    ftp_step("cooldown", 600, (0.40, 0.55), (100, 138)),
    reason="key",
)
# An easy ride on Thursday at 06:30: 2,700 s, low.
EASY = Made(
    THURSDAY,
    time(6, 30),
    "Easy ride",
    30.5,
    ftp_step("work", 2_700, (0.56, 0.75), (140, 188)),
)
# The long ride on Saturday at 08:00: 10,800 s, low, outdoors.
LONG_RIDE = Made(
    SATURDAY,
    time(8, 0),
    "Long ride",
    150.0,
    ftp_step("work", 10_800, (0.56, 0.75), (140, 188)),
    reason="long",
    environment="outdoor",
)
# Stored with the tempo before the easy ride, which starts earlier the same day.
BUILD_WEEK = [INTERVALS, TEMPO, EASY, LONG_RIDE]


def store(
    engine: Engine, athlete: Athlete, monday: date, sessions: list[Made], **more: Any
) -> list[str]:
    more.setdefault("made_at", MADE_AT)
    return [str(one) for one in store_plan(engine, athlete.id, monday, sessions, **more)]


def card(
    id: str,
    made: Made,
    *,
    start: str,
    seconds: int,
    reason: dict[str, str],
    environment: str = "trainer",
) -> dict[str, Any]:
    """A planned session as GET /plan/weeks describes it, with the values given by hand."""
    return {
        "id": id,
        "day": made.day.isoformat(),
        "start": start,
        "seconds": seconds,
        "title": made.title,
        "sport": "bike",
        "environment": environment,
        "key": reason == KEY,
        "level": 0,
        "load": made.load,
        "reason": reason,
        "brick": None,
        "double": None,
        "origin": "engine",
        "locked": False,
        "skipped": False,
        # No change is stored with these weeks, so no warning names a session.
        "warned": False,
        "edited_outside": None,
        "written": False,
    }


def planned_on(week: dict[str, Any], day: date) -> list[dict[str, Any]]:
    (found,) = [one for one in week["days"] if one["day"] == day.isoformat()]
    planned: list[dict[str, Any]] = found["planned"]
    return planned


def zone(
    name: str,
    seconds: int,
    share: float,
    bounds: tuple[float, float, float] | None,
    verdict: str | None,
) -> dict[str, Any]:
    target, low, high = bounds if bounds is not None else (None, None, None)
    return {
        "zone": name,
        "seconds": seconds,
        "share": share,
        "target": target,
        "min": low,
        "max": high,
        "verdict": verdict,
    }


def test_the_planned_sessions_sit_on_their_days_in_the_order_they_start(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    intervals, tempo, easy, long_ride = store(engine, athlete, MONDAY, BUILD_WEEK)

    week = the_week(api)

    assert [day["planned"] for day in week["days"]] == [
        [],
        [card(intervals, INTERVALS, start="17:00", seconds=3_300, reason=KEY)],
        [],
        # 06:30 before 18:00, whatever order they were stored in.
        [
            card(easy, EASY, start="06:30", seconds=2_700, reason=FILL),
            card(tempo, TEMPO, start="18:00", seconds=3_600, reason=KEY),
        ],
        [],
        [
            card(
                long_ride,
                LONG_RIDE,
                start="08:00",
                seconds=10_800,
                reason=LONG,
                environment="outdoor",
            )
        ],
        [],
    ]


def test_a_week_adds_up_its_planned_sessions_and_shares_beside_its_phases_target(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    store(engine, athlete, MONDAY, BUILD_WEEK)

    planned = the_week(api)["planned"]

    # 3,300 + 3,600 + 2,700 + 10,800 = 20,400 s; 70.0 + 55.25 + 30.5 + 150.0 = 305.75.
    # Low 2,400 + 1,200 + 2,700 + 10,800 = 17,100 s; moderate 2,400 s; high 900 s.
    # 20,400 s is not under 14,400 s: no tolerance. Low: 0.85 x 20,400 = 17,340 and
    # 17,100 is under it: below_min. Moderate: 0.05 x 20,400 = 1,020 and 2,400 is
    # above it: above_max. High: 0.03 x 20,400 = 612 <= 900 <= 0.15 x 20,400 = 3,060:
    # within.
    assert planned == {
        "sessions": 4,
        "seconds": 20_400,
        "load": 305.75,
        "intensity": {
            "zones": [
                # 17,100 / 20,400 = 0.8382352941...
                zone("low", 17_100, 17_100 / 20_400, (0.93, 0.85, 0.97), "below_min"),
                # 2,400 / 20,400 = 0.1176470588...
                zone("moderate", 2_400, 2_400 / 20_400, (0.0, 0.0, 0.05), "above_max"),
                # 900 / 20,400 = 0.0441176470...
                zone("high", 900, 900 / 20_400, (0.07, 0.03, 0.15), "within"),
            ],
            "no_target": None,
        },
        # Its sessions were stored and never changed by a command: no warning.
        "edited": False,
        "warnings": [],
    }


def test_a_short_week_is_judged_with_the_tolerance_against_its_own_phase(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    store(engine, athlete, MONDAY, [INTERVALS], phase="base")

    intensity = the_week(api)["planned"]["intensity"]

    # 3,300 s is under 14,400 s: a zone may miss a bound by 900 s. Low 2,400 s:
    # 0.85 x 3,300 - 900 = 1,905 <= 2,400 <= 0.98 x 3,300 + 900 = 4,134. Moderate 0 s:
    # 0 - 900 <= 0 <= 0.05 x 3,300 + 900 = 1,065. High 900 s, a share of 0.27, above
    # the max of 0.15: 0.02 x 3,300 - 900 = -834 <= 900 <= 0.15 x 3,300 + 900 = 1,395.
    # The base phase's targets: low 0.95 with max 0.98, high 0.05 with min 0.02.
    # So high, a share of 0.27 over its max of 0.15, is still within by the tolerance.
    assert intensity == {
        "zones": [
            zone("low", 2_400, 2_400 / 3_300, (0.95, 0.85, 0.98), "within"),
            zone("moderate", 0, 0.0, (0.0, 0.0, 0.05), "within"),
            zone("high", 900, 900 / 3_300, (0.05, 0.02, 0.15), "within"),
        ],
        "no_target": None,
    }


def test_a_week_planned_with_a_file_changed_since_has_its_shares_alone(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    store(engine, athlete, MONDAY, BUILD_WEEK, methodology_hash=ANOTHER_HASH)

    planned = the_week(api)["planned"]

    assert (planned["sessions"], planned["seconds"], planned["load"]) == (4, 20_400, 305.75)
    assert planned["intensity"] == {
        "zones": [
            zone("low", 17_100, 17_100 / 20_400, None, None),
            zone("moderate", 2_400, 2_400 / 20_400, None, None),
            zone("high", 900, 900 / 20_400, None, None),
        ],
        "no_target": {"case": "changed", "sentence": CHANGED},
    }


def test_a_week_planned_with_a_file_no_longer_installed_has_its_shares_alone(
    anonymous: TestClient, api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    store(engine, athlete, MONDAY, BUILD_WEEK)
    anonymous.app.state.methodologies = Installed([])  # type: ignore[attr-defined]

    intensity = the_week(api)["planned"]["intensity"]

    assert intensity == {
        "zones": [
            zone("low", 17_100, 17_100 / 20_400, None, None),
            zone("moderate", 2_400, 2_400 / 20_400, None, None),
            zone("high", 900, 900 / 20_400, None, None),
        ],
        "no_target": {"case": "gone", "sentence": GONE},
    }


def test_a_generated_week_with_no_planned_time_has_figures_and_no_shares(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    store(engine, athlete, MONDAY, [])

    week = the_week(api)

    assert week["planned"] == {
        "sessions": 0,
        "seconds": 0,
        "load": 0.0,
        "intensity": None,
        "edited": False,
        "warnings": [],
    }
    assert [day["planned"] for day in week["days"]] == [[]] * 7


def test_a_replaced_week_shows_only_the_newest_plans_sessions(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    old = Made(
        MONDAY,
        time(18, 0),
        "Old easy ride",
        40.0,
        ftp_step("work", 3_600, (0.56, 0.75), (140, 188)),
    )
    store(engine, athlete, MONDAY, [old])
    newest = store(engine, athlete, MONDAY, BUILD_WEEK, made_at=LATER)

    week = the_week(api)

    assert planned_on(week, MONDAY) == []
    assert [one["id"] for day in week["days"] for one in day["planned"]] == [
        newest[0],
        newest[2],
        newest[1],
        newest[3],
    ]
    assert week["planned"]["sessions"] == 4


def test_whole_weeks_bring_their_planned_sessions_even_outside_the_period(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # Wednesday the 25th to Tuesday 1 December: the weeks of the 23rd and the 30th.
    # The week of the 23rd begins before the period, and the plan of the 30th is the
    # period's last week, with a session on Sunday 6 December, after `to`.
    store(engine, athlete, MONDAY, BUILD_WEEK)
    sunday_after = Made(
        date(2026, 12, 6),
        time(9, 0),
        "Sunday ride",
        60.0,
        ftp_step("work", 5_400, (0.56, 0.75), (140, 188)),
    )
    (sunday_id,) = store(engine, athlete, date(2026, 11, 30), [sunday_after])

    weeks = api.get(CALENDAR, params={"from": "2026-11-25", "to": "2026-12-01"}).json()["weeks"]

    assert [week["first_day"] for week in weeks] == ["2026-11-23", "2026-11-30"]
    assert weeks[0]["planned"]["sessions"] == 4
    assert planned_on(weeks[0], TUESDAY)[0]["title"] == "Short intervals"
    assert planned_on(weeks[1], date(2026, 12, 6)) == [
        card(sunday_id, sunday_after, start="09:00", seconds=5_400, reason=FILL)
    ]
    # One session of 5,400 s, all low: a share of 5,400 / 5,400 = 1.0.
    assert (weeks[1]["planned"]["sessions"], weeks[1]["planned"]["seconds"]) == (1, 5_400)
    assert [one["share"] for one in weeks[1]["planned"]["intensity"]["zones"]] == [1.0, 0.0, 0.0]


def test_in_a_month_only_the_generated_week_has_a_plan(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    store(engine, athlete, MONDAY, BUILD_WEEK)

    weeks = api.get(CALENDAR, params=NOVEMBER).json()["weeks"]

    assert [(week["first_day"], week["planned"] is not None) for week in weeks] == [
        ("2026-10-26", False),
        ("2026-11-02", False),
        ("2026-11-09", False),
        ("2026-11-16", False),
        ("2026-11-23", True),
        ("2026-11-30", False),
    ]
    assert [len(day["planned"]) for week in weeks for day in week["days"]] == (
        [0] * 28 + [0, 1, 0, 2, 0, 1, 0] + [0] * 7
    )


def test_what_is_planned_is_left_out_of_what_was_done(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    store(engine, athlete, MONDAY, BUILD_WEEK)
    add(engine, athlete, TUESDAY, ours=61.5, moving_seconds=3600)

    week = the_week(api)

    assert (week["summary"]["activities"], week["summary"]["seconds"], week["summary"]["load"]) == (
        1,
        3600,
        61.5,
    )
    assert len(on(week, TUESDAY)) == 1
    assert len(planned_on(week, TUESDAY)) == 1


def test_the_calendar_writes_nothing_with_a_plan(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    store(engine, athlete, MONDAY, BUILD_WEEK)
    # The first request brings the accounts into their table (spec 5.6); here it has been.
    api.get(CALENDAR, params=NOVEMBER)
    before = every_table(engine)

    api.get(CALENDAR, params=NOVEMBER)

    assert every_table(engine) == before


def every_table(engine: Engine) -> dict[str, list[tuple[Any, ...]]]:
    with Session(engine) as session:
        return {
            table.name: sorted((tuple(row) for row in session.execute(select(table))), key=repr)
            for table in Base.metadata.sorted_tables
        }


def test_the_legs_of_a_brick_say_their_brick_on_their_day(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # Saturday's long ride is the first leg of a ride and then a run, the run
    # starting when the ride ends (the brick step of stage 3).
    ride = Made(
        SATURDAY,
        time(8, 0),
        "Long ride",
        150.0,
        ftp_step("work", 10_800, (0.56, 0.75), (140, 188)),
        reason="long",
        environment="outdoor",
        brick=1,
    )
    run = Made(
        SATURDAY,
        time(11, 0),
        "Endurance run outdoors",
        20.0,
        PlannedStep(
            kind="work",
            seconds=1_200,
            anchor="threshold_pace",
            range=(0.75, 0.85),
            power_equivalent=None,
            resolved=(318, 360),
        ),
        environment="outdoor",
        level=None,
        snapshot=Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0),
        sport="run",
        brick=2,
    )
    store(engine, athlete, MONDAY, [EASY, ride, run])

    week = the_week(api)

    assert [one["brick"] for one in planned_on(week, THURSDAY)] == [None]
    assert [one["brick"] for one in planned_on(week, SATURDAY)] == [
        {"kind": "bike_run", "leg": 1, "legs": 2},
        {"kind": "bike_run", "leg": 2, "legs": 2},
    ]


# --- sessions edited (step 11 of stage 3) ----------------------------------------------------


def test_a_week_shows_a_skipped_session_marked_and_adds_up_only_the_sessions_that_stand(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    intervals, tempo, easy, long_ride = store(engine, athlete, MONDAY, BUILD_WEEK)
    # Set on the rows directly, as the commands will.
    edited(engine, tempo, status="skipped", origin="manual", locked=True)
    edited(engine, easy, status="deleted", origin="manual")

    week = the_week(api)

    # Thursday shows the skipped tempo, marked, and not the deleted easy ride.
    assert planned_on(week, THURSDAY) == [
        {
            **card(tempo, TEMPO, start="18:00", seconds=3_600, reason=KEY),
            "origin": "manual",
            "locked": True,
            "skipped": True,
        }
    ]
    assert [one["id"] for one in planned_on(week, TUESDAY)] == [intervals]
    assert [one["id"] for one in planned_on(week, SATURDAY)] == [long_ride]
    # The intervals and the long ride stand: 3,300 + 10,800 = 14,100 s;
    # 70.0 + 150.0 = 220.0. Low 2,400 + 10,800 = 13,200 s; moderate 0 s; high 900 s.
    # 14,100 s is under 14,400 s: a zone may miss a bound by 900 s. Low:
    # 0.85 x 14,100 - 900 = 11,085 <= 13,200 <= 0.97 x 14,100 + 900 = 14,577.
    # Moderate: 0 <= 0.05 x 14,100 + 900 = 1,605. High: 0.03 x 14,100 - 900 = -477
    # <= 900 <= 0.15 x 14,100 + 900 = 3,015. All within.
    assert week["planned"] == {
        "sessions": 2,
        "seconds": 14_100,
        "load": 220.0,
        "intensity": {
            "zones": [
                zone("low", 13_200, 13_200 / 14_100, (0.93, 0.85, 0.97), "within"),
                zone("moderate", 0, 0.0, (0.0, 0.0, 0.05), "within"),
                zone("high", 900, 900 / 14_100, (0.07, 0.03, 0.15), "within"),
            ],
            "no_target": None,
        },
        # A session skipped or deleted makes the week edited; no change is stored, so no warning.
        "edited": True,
        "warnings": [],
    }
