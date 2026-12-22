"""The athlete's thresholds (spec 3.1, 4.4 and 16). Every value here is made up."""

import itertools
import math
import uuid
from collections.abc import Iterator, Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.athlete import critical_speed, css_laps, thresholds
from app.athlete.activity_load import rebuild_activity_loads
from app.athlete.compute import MODEL_VERSION, POWER_CURVE, RUN_CURVE, RUN_FLAT_CURVE
from app.athlete.daily import rebuild_daily_load
from app.athlete.ftp import (
    MARGIN_SHARE,
    SHORTER_ASSUMES,
    SHORTER_DENOMINATOR,
    SHORTER_NUMERATOR,
    SHORTER_SHARE,
)
from app.athlete.heart import WEIGHTINGS
from app.athlete.power import load
from app.db.base import Base
from app.db.locks import wait_for_lock
from app.db.models import (
    Activity,
    ActivityCurve,
    ActivityLap,
    Athlete,
    DailyLoad,
    Threshold,
    WellnessDay,
)
from app.ingestion.encoding import encode_hr_time
from app.ingestion.intervals import IntervalsClient
from app.main import create_app
from tests.accounts import whose
from tests.conftest import TEST_PASSWORD, make_settings
from tests.ingestion import payloads
from tests.ingestion.fake import API_KEY, FakeIntervals

pytestmark = pytest.mark.db

THRESHOLDS = "/api/v1/athlete/thresholds"
AT_INTERVALS = "/api/v1/athlete/thresholds/intervals"
CSS_FROM_TEST = "/api/v1/athlete/thresholds/css-from-test"
PROPOSALS = "/api/v1/athlete/threshold-proposals"

# Noon on 1 December where the athlete lives (America/Sao_Paulo, three hours behind UTC).
NOW = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
TODAY = "2026-12-01"
# The first of the 90 days that end today.
FIRST_DAY = "2026-09-03"

# Intervals.icu's ids of the made-up rides, unique within an athlete.
NUMBERS = itertools.count(1)


def nothing_held(sport: str, kind: str, lowest: int, highest: int) -> dict[str, Any]:
    return {
        "sport": sport,
        "kind": kind,
        "lowest": lowest,
        "highest": highest,
        "in_force": None,
        "earlier": [],
    }


# The nine, always all nine and in this order: the bike's, the run's, the
# swim's (decided by the athlete on 2026-12-06, step 2 of stage 3; the swim's
# heart rates on 2026-12-07, step 4 of stage 3). A pace's
# bounds are in seconds: 2:30 to 10:00 per kilometre, 0:50 to 5:00 per 100 m.
NOTHING_HOLDS = [
    nothing_held("bike", "ftp", 50, 600),
    nothing_held("bike", "lthr", 80, 220),
    nothing_held("bike", "max_hr", 100, 240),
    nothing_held("run", "threshold_pace", 150, 600),
    nothing_held("run", "lthr", 80, 220),
    nothing_held("run", "max_hr", 100, 240),
    nothing_held("swim", "css", 50, 300),
    nothing_held("swim", "lthr", 80, 220),
    nothing_held("swim", "max_hr", 100, 240),
]


class Clock:
    """The time the application reads. A test moves it forward."""

    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def server() -> FakeIntervals:
    return FakeIntervals()


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def anonymous(migrated_database: str, server: FakeIntervals, clock: Clock) -> Iterator[TestClient]:
    """The application on a real database, with nobody logged in, and a stand-in Intervals.icu."""
    app = create_app(make_settings(database_url=migrated_database, intervals_api_key=API_KEY))
    app.state.clock = clock
    app.state.intervals_client_factory = lambda key: IntervalsClient(
        key.get_secret_value(), transport=httpx2.MockTransport(server.handle), sleep=server.sleep
    )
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


def confirm(api: TestClient, **said: Any) -> dict[str, Any]:
    """Confirm one value, and answer with the thresholds as they are afterwards."""
    said.setdefault("sport", "bike")
    said.setdefault("kind", "ftp")
    said.setdefault("source", "manual")
    response = api.post(THRESHOLDS, json=said)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def refusal(api: TestClient, **said: Any) -> tuple[int, Any]:
    said.setdefault("sport", "bike")
    said.setdefault("kind", "ftp")
    said.setdefault("source", "manual")
    response = api.post(THRESHOLDS, json=said)
    return response.status_code, response.json()["detail"]


def of(thresholds: dict[str, Any], kind: str, sport: str = "bike") -> dict[str, Any]:
    found: dict[str, Any] = next(
        one for one in thresholds["thresholds"] if (one["sport"], one["kind"]) == (sport, kind)
    )
    return found


def rows(engine: Engine) -> int:
    with Session(engine) as session:
        return session.scalars(select(func.count()).select_from(Threshold)).one()


def every_table(engine: Engine) -> dict[str, list[tuple[Any, ...]]]:
    """Every row of every table, in a fixed order: what a read must leave as it was."""
    with Session(engine) as session:
        return {
            table.name: sorted((tuple(row) for row in session.execute(select(table))), key=repr)
            for table in Base.metadata.sorted_tables
        }


# --- reading ----------------------------------------------------------------------------------


def test_the_thresholds_need_a_login(anonymous: TestClient, server: FakeIntervals) -> None:
    assert anonymous.get(THRESHOLDS).status_code == 401
    assert anonymous.post(THRESHOLDS, json={}).status_code == 401
    assert anonymous.get(AT_INTERVALS).status_code == 401
    assert (
        anonymous.post(CSS_FROM_TEST, json={"time_400m": "6:40", "time_200m": "3:10"}).status_code
        == 401
    )
    assert server.requests == []


def test_before_the_first_sync_there_is_no_athlete_to_hold_a_threshold(api: TestClient) -> None:
    response = api.get(THRESHOLDS)

    assert response.status_code == 200
    assert response.json() == {"today": None, "thresholds": NOTHING_HOLDS}


def test_with_nothing_confirmed_the_bikes_thresholds_are_listed_with_what_each_can_be(
    api: TestClient, athlete: Athlete
) -> None:
    response = api.get(THRESHOLDS)

    assert response.status_code == 200
    assert response.json() == {"today": TODAY, "thresholds": NOTHING_HOLDS}


def test_today_is_today_where_the_athlete_lives(
    api: TestClient, athlete: Athlete, clock: Clock
) -> None:
    # Half past one at night in UTC is still the evening before in Sao Paulo.
    clock.now = datetime(2026, 12, 2, 1, 30, tzinfo=UTC)

    assert api.get(THRESHOLDS).json()["today"] == "2026-12-01"


# --- confirming -------------------------------------------------------------------------------


def test_a_confirmed_value_holds_from_today_and_says_where_it_came_from(
    api: TestClient, athlete: Athlete
) -> None:
    after = confirm(api, value=250, source="imported")

    assert after["today"] == TODAY
    assert of(after, "ftp") == {
        "sport": "bike",
        "kind": "ftp",
        "lowest": 50,
        "highest": 600,
        "in_force": {
            "value": 250.0,
            "valid_from": TODAY,
            "source": "imported",
            "confirmed_at": "2026-12-01T15:00:00Z",
        },
        "earlier": [],
    }
    assert of(after, "lthr")["in_force"] is None
    # There are no rides for it to reach.
    assert after["loads_changed"] == 0
    # And it is what the next read says too, which has no count of loads.
    assert api.get(THRESHOLDS).json() == {
        "today": after["today"],
        "thresholds": after["thresholds"],
    }


def test_a_value_can_hold_from_an_earlier_day(api: TestClient, athlete: Athlete) -> None:
    after = confirm(api, value=250, valid_from="2026-11-10")

    assert of(after, "ftp")["in_force"]["valid_from"] == "2026-11-10"


def test_today_for_a_confirmation_is_today_where_the_athlete_lives(
    api: TestClient, athlete: Athlete, clock: Clock
) -> None:
    clock.now = datetime(2026, 12, 2, 1, 30, tzinfo=UTC)

    after = confirm(api, value=250)

    assert of(after, "ftp")["in_force"]["valid_from"] == "2026-12-01"
    # The day after is still to come there, though it has begun in UTC.
    assert refusal(api, value=255, valid_from="2026-12-02") == (
        422,
        "A threshold cannot hold from a day that is still to come",
    )


def test_what_held_before_is_listed_newest_first(
    api: TestClient, athlete: Athlete, clock: Clock
) -> None:
    confirm(api, value=240, valid_from="2026-09-01")
    clock.now += timedelta(minutes=1)
    confirm(api, value=250, valid_from="2026-11-10", source="imported")
    clock.now += timedelta(minutes=1)
    after = confirm(api, value=255)

    ftp = of(after, "ftp")
    assert (ftp["in_force"]["value"], ftp["in_force"]["valid_from"]) == (255.0, TODAY)
    assert [(one["value"], one["valid_from"], one["source"]) for one in ftp["earlier"]] == [
        (250.0, "2026-11-10", "imported"),
        (240.0, "2026-09-01", "manual"),
    ]


def test_a_correction_for_the_same_day_takes_the_place_of_what_it_corrects(
    api: TestClient, engine: Engine, athlete: Athlete, clock: Clock
) -> None:
    confirm(api, value=250)
    clock.now += timedelta(minutes=1)
    after = confirm(api, value=255)

    ftp = of(after, "ftp")
    assert ftp["in_force"]["value"] == 255.0
    assert ftp["earlier"] == []
    # Nothing was edited: both confirmations are on record.
    assert rows(engine) == 2


def test_a_correction_in_the_same_moment_still_holds(api: TestClient, athlete: Athlete) -> None:
    # The clock of the test stands still: the two differ only in their order.
    confirm(api, value=250)
    after = confirm(api, value=255)

    assert of(after, "ftp")["in_force"]["value"] == 255.0


def test_the_same_confirmation_twice_leaves_things_as_they_are(
    api: TestClient, engine: Engine, athlete: Athlete, clock: Clock
) -> None:
    first = confirm(api, value=250, valid_from="2026-11-10")
    clock.now += timedelta(minutes=1)
    second = confirm(api, value=250, valid_from="2026-11-10")

    assert second == first
    assert rows(engine) == 1


def test_a_value_that_already_holds_on_its_day_is_not_added_again(
    api: TestClient, engine: Engine, athlete: Athlete, clock: Clock
) -> None:
    first = confirm(api, value=250, valid_from="2026-11-10")
    clock.now += timedelta(minutes=1)
    # The same value from a later day, and from another source, changes no day.
    second = confirm(api, value=250, source="imported")

    assert second == first
    assert rows(engine) == 1


def test_each_kind_is_confirmed_on_its_own(api: TestClient, athlete: Athlete) -> None:
    confirm(api, kind="ftp", value=250)
    confirm(api, kind="max_hr", value=188)
    after = confirm(api, kind="lthr", value=165)

    assert [
        (one["sport"], one["kind"], one["in_force"] and one["in_force"]["value"])
        for one in after["thresholds"]
    ] == [
        ("bike", "ftp", 250.0),
        ("bike", "lthr", 165.0),
        ("bike", "max_hr", 188.0),
        ("run", "threshold_pace", None),
        ("run", "lthr", None),
        ("run", "max_hr", None),
        ("swim", "css", None),
        ("swim", "lthr", None),
        ("swim", "max_hr", None),
    ]


# --- the run's and the swim's -----------------------------------------------------------------


def test_a_runs_threshold_pace_is_sent_as_text_and_stored_in_seconds_per_kilometre(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    after = confirm(api, sport="run", kind="threshold_pace", pace="4:05")

    # 4 x 60 + 5 = 245 seconds per kilometre.
    assert of(after, "threshold_pace", "run") == {
        "sport": "run",
        "kind": "threshold_pace",
        "lowest": 150,
        "highest": 600,
        "in_force": {
            "value": 245.0,
            "valid_from": TODAY,
            "source": "manual",
            "confirmed_at": "2026-12-01T15:00:00Z",
        },
        "earlier": [],
    }
    assert after["loads_changed"] == 0
    with Session(engine) as session:
        stored = session.scalars(select(Threshold)).one()
        assert (stored.sport, stored.kind, stored.value) == ("run", "threshold_pace", 245.0)
    assert api.get(THRESHOLDS).json()["thresholds"] == after["thresholds"]


def test_a_css_is_sent_as_text_and_may_stand_on_a_half_second(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    after = confirm(api, sport="swim", kind="css", pace="1:40.5", source="imported")

    # 1 x 60 + 40 + 0.5 = 100.5 seconds per 100 m.
    held = of(after, "css", "swim")
    assert (held["in_force"]["value"], held["in_force"]["source"]) == (100.5, "imported")
    with Session(engine) as session:
        stored = session.scalars(select(Threshold)).one()
        assert (stored.sport, stored.kind, stored.value) == ("swim", "css", 100.5)


def test_the_runs_heart_rates_are_its_own(api: TestClient, athlete: Athlete) -> None:
    confirm(api, kind="lthr", value=165)
    confirm(api, sport="run", kind="max_hr", value=192)
    after = confirm(api, sport="run", kind="lthr", value=172)

    assert of(after, "lthr")["in_force"]["value"] == 165.0
    assert of(after, "lthr", "run")["in_force"]["value"] == 172.0
    assert of(after, "max_hr", "run")["in_force"]["value"] == 192.0
    assert of(after, "max_hr")["in_force"] is None


def test_the_swims_heart_rates_are_its_own(api: TestClient, athlete: Athlete) -> None:
    confirm(api, kind="lthr", value=165)
    confirm(api, sport="run", kind="lthr", value=172)
    confirm(api, sport="swim", kind="max_hr", value=180)
    after = confirm(api, sport="swim", kind="lthr", value=150)

    assert of(after, "lthr")["in_force"]["value"] == 165.0
    assert of(after, "lthr", "run")["in_force"]["value"] == 172.0
    assert of(after, "lthr", "swim")["in_force"]["value"] == 150.0
    assert of(after, "max_hr", "swim")["in_force"]["value"] == 180.0
    assert of(after, "max_hr")["in_force"] is None
    assert of(after, "max_hr", "run")["in_force"] is None
    # A heart rate brings no load (step 4 of stage 3 wires them later).
    assert after["loads_changed"] == 0


@pytest.mark.parametrize(
    ("said", "stored"),
    [
        ({"sport": "run", "kind": "threshold_pace", "pace": "2:30"}, 150.0),
        ({"sport": "run", "kind": "threshold_pace", "pace": "10:00"}, 600.0),
        ({"sport": "swim", "kind": "css", "pace": "0:50"}, 50.0),
        ({"sport": "swim", "kind": "css", "pace": "5:00"}, 300.0),
        ({"sport": "run", "kind": "lthr", "value": 80}, 80.0),
        ({"sport": "run", "kind": "lthr", "value": 220}, 220.0),
        ({"sport": "run", "kind": "max_hr", "value": 100}, 100.0),
        ({"sport": "run", "kind": "max_hr", "value": 240}, 240.0),
        ({"sport": "swim", "kind": "lthr", "value": 80}, 80.0),
        ({"sport": "swim", "kind": "lthr", "value": 220}, 220.0),
        ({"sport": "swim", "kind": "max_hr", "value": 100}, 100.0),
        ({"sport": "swim", "kind": "max_hr", "value": 240}, 240.0),
    ],
)
def test_the_run_and_the_swim_take_a_value_on_each_bound(
    api: TestClient, athlete: Athlete, said: dict[str, Any], stored: float
) -> None:
    after = confirm(api, **said)

    assert of(after, said["kind"], said["sport"])["in_force"]["value"] == stored


@pytest.mark.parametrize(
    ("said", "sentence"),
    [
        (
            {"sport": "run", "kind": "threshold_pace", "pace": "2:29"},
            "A threshold pace is between 2:30 and 10:00 per kilometre",
        ),
        (
            {"sport": "run", "kind": "threshold_pace", "pace": "10:01"},
            "A threshold pace is between 2:30 and 10:00 per kilometre",
        ),
        (
            {"sport": "swim", "kind": "css", "pace": "0:49.5"},
            "A CSS is between 0:50 and 5:00 per 100 m",
        ),
        (
            {"sport": "swim", "kind": "css", "pace": "5:00.5"},
            "A CSS is between 0:50 and 5:00 per 100 m",
        ),
        (
            {"sport": "run", "kind": "lthr", "value": 79},
            "An LTHR is between 80 and 220 beats per minute",
        ),
        (
            {"sport": "run", "kind": "lthr", "value": 221},
            "An LTHR is between 80 and 220 beats per minute",
        ),
        (
            {"sport": "run", "kind": "max_hr", "value": 99},
            "A maximum heart rate is between 100 and 240 beats per minute",
        ),
        (
            {"sport": "run", "kind": "max_hr", "value": 241},
            "A maximum heart rate is between 100 and 240 beats per minute",
        ),
        (
            {"sport": "run", "kind": "lthr", "value": 172.5},
            "An LTHR is a whole number of beats per minute",
        ),
        # A pace badly written: the rules' fixed sentences.
        (
            {"sport": "run", "kind": "threshold_pace", "pace": "4.05"},
            "A pace is written as minutes and two digits of seconds, like 4:05",
        ),
        (
            {"sport": "run", "kind": "threshold_pace", "pace": "4:05.5"},
            "A pace is written as minutes and two digits of seconds, like 4:05",
        ),
        (
            {"sport": "run", "kind": "threshold_pace", "pace": ""},
            "A pace is written as minutes and two digits of seconds, like 4:05",
        ),
        (
            {"sport": "swim", "kind": "css", "pace": "1:4"},
            "A CSS is written as minutes and two digits of seconds, like 1:40,"
            " or with a half second, like 1:40.5",
        ),
        (
            {"sport": "swim", "kind": "css", "pace": "100"},
            "A CSS is written as minutes and two digits of seconds, like 1:40,"
            " or with a half second, like 1:40.5",
        ),
        (
            {"sport": "run", "kind": "threshold_pace", "pace": "4:05", "valid_from": "2026-12-02"},
            "A threshold cannot hold from a day that is still to come",
        ),
        (
            {"sport": "run", "kind": "lthr", "value": 172, "source": "estimated"},
            "Only the FTP, the run's threshold pace and the swim's CSS have an estimate of ours",
        ),
    ],
)
def test_a_run_or_swim_value_that_cannot_be_is_refused_in_a_sentence(
    api: TestClient, engine: Engine, athlete: Athlete, said: dict[str, Any], sentence: str
) -> None:
    assert refusal(api, **said) == (422, sentence)
    assert rows(engine) == 0


def test_a_pace_badly_written_before_the_first_sync_is_still_the_athletes_absence(
    api: TestClient, engine: Engine
) -> None:
    # A ruling of step 2 of stage 3: the pace is read where a value is held to
    # the rules, after the athlete is found, as a value out of bounds is.
    assert refusal(api, sport="run", kind="threshold_pace", pace="4.05") == (
        409,
        "There is no athlete yet. Sync with Intervals.icu first",
    )
    assert rows(engine) == 0


def test_the_runs_lthr_is_held_against_the_runs_maximum_heart_rate(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    confirm(api, sport="run", kind="max_hr", value=192, valid_from="2026-11-10")

    assert refusal(api, sport="run", kind="lthr", value=192) == (
        422,
        "The LTHR has to be below the maximum heart rate that holds on that day",
    )
    confirm(api, sport="run", kind="lthr", value=172)
    assert refusal(api, sport="run", kind="max_hr", value=172) == (
        422,
        "The maximum heart rate has to be above the LTHR that holds on that day",
    )
    assert rows(engine) == 2


def test_the_swims_lthr_is_held_against_the_swims_maximum_heart_rate_alone(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # The bike's and the run's maxima below the swim's LTHR: never held against it.
    confirm(api, kind="max_hr", value=140, valid_from="2026-11-10")
    confirm(api, sport="run", kind="max_hr", value=140, valid_from="2026-11-10")
    confirm(api, sport="swim", kind="max_hr", value=180, valid_from="2026-11-10")

    assert refusal(api, sport="swim", kind="lthr", value=180) == (
        422,
        "The LTHR has to be below the maximum heart rate that holds on that day",
    )
    confirm(api, sport="swim", kind="lthr", value=150)
    assert refusal(api, sport="swim", kind="max_hr", value=150) == (
        422,
        "The maximum heart rate has to be above the LTHR that holds on that day",
    )
    assert rows(engine) == 4


def test_the_bikes_lthr_is_not_held_against_the_runs_maximum_heart_rate(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    confirm(api, sport="run", kind="max_hr", value=160)
    confirm(api, sport="run", kind="lthr", value=150)

    # Above the run's maximum, and below the run's LTHR: each sport's are its own.
    after = confirm(api, kind="lthr", value=170)
    confirm(api, kind="max_hr", value=145, valid_from="2026-11-01")

    assert of(after, "lthr")["in_force"]["value"] == 170.0
    assert rows(engine) == 4


def test_the_same_pace_twice_leaves_things_as_they_are(
    api: TestClient, engine: Engine, athlete: Athlete, clock: Clock
) -> None:
    first = confirm(api, sport="run", kind="threshold_pace", pace="4:05")
    clock.now += timedelta(minutes=1)
    # Written with a leading zero, it is the same 245 seconds.
    second = confirm(api, sport="run", kind="threshold_pace", pace="04:05")
    third = confirm(api, sport="swim", kind="css", pace="1:40.5")
    clock.now += timedelta(minutes=1)
    fourth = confirm(api, sport="swim", kind="css", pace="1:40.5")

    assert second == first
    assert fourth == third
    assert rows(engine) == 2


@pytest.mark.parametrize(
    "said",
    [
        # Each pair that is not a threshold: the swim and the run have no FTP.
        {"sport": "swim", "kind": "ftp", "value": 250},
        {"sport": "swim", "kind": "threshold_pace", "pace": "1:40"},
        {"sport": "run", "kind": "ftp", "value": 250},
        {"sport": "run", "kind": "css", "pace": "1:40"},
        {"sport": "bike", "kind": "css", "pace": "1:40"},
        {"sport": "bike", "kind": "threshold_pace", "pace": "4:05"},
        {"sport": "other", "kind": "lthr", "value": 150},
        # A pace as a number.
        {"sport": "run", "kind": "threshold_pace", "value": 245},
        {"sport": "run", "kind": "threshold_pace", "pace": 245},
        {"sport": "swim", "kind": "css", "value": 100},
        {"sport": "swim", "kind": "css", "pace": 100.5},
        # A watt or a heart rate as text.
        {"sport": "bike", "kind": "ftp", "value": "250"},
        {"sport": "bike", "kind": "ftp", "pace": "4:10"},
        {"sport": "run", "kind": "lthr", "value": "172"},
        # Both, or neither.
        {"sport": "run", "kind": "threshold_pace", "pace": "4:05", "value": 245},
        {"sport": "bike", "kind": "ftp", "value": 250, "pace": "4:10"},
        {"sport": "run", "kind": "threshold_pace"},
    ],
)
def test_what_is_not_a_run_or_swim_confirmation_is_the_frameworks_refusal(
    api: TestClient, engine: Engine, athlete: Athlete, said: dict[str, Any]
) -> None:
    status, detail = refusal(api, **said)

    assert status == 422
    # The framework's own answer: a list of what it could not read, no sentence.
    assert isinstance(detail, list)
    assert rows(engine) == 0


# --- refusing ---------------------------------------------------------------------------------


def test_before_the_first_sync_nothing_can_be_confirmed(api: TestClient, engine: Engine) -> None:
    assert refusal(api, value=250) == (
        409,
        "There is no athlete yet. Sync with Intervals.icu first",
    )
    assert rows(engine) == 0


@pytest.mark.parametrize(
    ("said", "sentence"),
    [
        ({"value": 25}, "An FTP is between 50 and 600 watts"),
        ({"value": 2500}, "An FTP is between 50 and 600 watts"),
        ({"value": 250.5}, "An FTP is a whole number of watts"),
        ({"kind": "lthr", "value": 16}, "An LTHR is between 80 and 220 beats per minute"),
        (
            {"kind": "max_hr", "value": 1880},
            "A maximum heart rate is between 100 and 240 beats per minute",
        ),
        (
            {"value": 250, "valid_from": "2026-12-02"},
            "A threshold cannot hold from a day that is still to come",
        ),
    ],
)
def test_a_value_that_cannot_be_is_refused_in_a_sentence_and_nothing_is_written(
    api: TestClient, engine: Engine, athlete: Athlete, said: dict[str, Any], sentence: str
) -> None:
    assert refusal(api, **said) == (422, sentence)
    assert rows(engine) == 0


def test_the_two_heart_rates_are_held_against_each_other_as_they_hold_on_that_day(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    confirm(api, kind="max_hr", value=188, valid_from="2026-11-10")

    assert refusal(api, kind="lthr", value=190) == (
        422,
        "The LTHR has to be below the maximum heart rate that holds on that day",
    )
    # Before the maximum held there was nothing to hold it against.
    confirm(api, kind="lthr", value=190, valid_from="2026-11-01")
    assert rows(engine) == 2

    assert refusal(api, kind="max_hr", value=185) == (
        422,
        "The maximum heart rate has to be above the LTHR that holds on that day",
    )
    assert rows(engine) == 2


@pytest.mark.parametrize(
    "said",
    [
        {"value": 250, "sport": "run"},
        {"value": 250, "kind": "css"},
        {"value": 250, "source": "a guess"},
        {"value": "NaN"},
        {"value": None},
        {"value": 250, "valid_from": "next week"},
        {},
    ],
)
def test_what_is_not_a_confirmation_is_refused(
    api: TestClient, engine: Engine, athlete: Athlete, said: dict[str, Any]
) -> None:
    status, _ = refusal(api, **said)

    assert status == 422
    assert rows(engine) == 0


# --- what Intervals.icu holds -----------------------------------------------------------------


def test_what_intervals_icu_holds_is_read_from_its_sport_settings(
    api: TestClient, server: FakeIntervals, engine: Engine, athlete: Athlete
) -> None:
    server.reply(payloads.SPORT_SETTINGS)

    response = api.get(AT_INTERVALS)

    assert response.status_code == 200
    assert response.json() == {
        "indoor_ftp": True,
        "thresholds": [
            {"sport": "bike", "kind": "ftp", "value": 245.0},
            {"sport": "bike", "kind": "lthr", "value": 165.0},
            {"sport": "bike", "kind": "max_hr", "value": 188.0},
            # A threshold pace is read as a speed in metres per second: 1000 /
            # 4.1 = 243.90..., 244 seconds per kilometre.
            {"sport": "run", "kind": "threshold_pace", "value": 244.0},
            {"sport": "run", "kind": "lthr", "value": 172.0},
            {"sport": "run", "kind": "max_hr", "value": 192.0},
            # 100 / 1.18 = 84.74..., 85 seconds per 100 m.
            {"sport": "swim", "kind": "css", "value": 85.0},
        ],
    }
    assert [(request.method, request.url.path) for request in server.requests] == [
        ("GET", "/api/v1/athlete/0/sport-settings")
    ]
    # Looking is not confirming.
    assert rows(engine) == 0


def test_an_account_whose_settings_hold_no_bike_threshold_offers_the_runs(
    api: TestClient, server: FakeIntervals
) -> None:
    server.reply([{"id": 12, "types": ["Run"], "lthr": 172, "max_hr": 192}])

    response = api.get(AT_INTERVALS)

    assert response.status_code == 200
    assert response.json() == {
        "indoor_ftp": False,
        "thresholds": [
            {"sport": "run", "kind": "lthr", "value": 172.0},
            {"sport": "run", "kind": "max_hr", "value": 192.0},
        ],
    }


def test_an_account_whose_settings_hold_nothing_of_ours_has_nothing_to_offer(
    api: TestClient, server: FakeIntervals
) -> None:
    server.reply([{"id": 14, "types": ["Other"], "lthr": 160, "max_hr": 185}])

    assert api.get(AT_INTERVALS).json() == {"indoor_ftp": False, "thresholds": []}


def test_the_bikes_answer_is_what_it_was_whatever_the_run_and_the_swim_hold(
    api: TestClient, server: FakeIntervals
) -> None:
    bike = {"id": 11, "types": ["Ride"], "ftp": 250, "lthr": 165, "max_hr": 188}
    expected = [
        {"sport": "bike", "kind": "ftp", "value": 250.0},
        {"sport": "bike", "kind": "lthr", "value": 165.0},
        {"sport": "bike", "kind": "max_hr", "value": 188.0},
    ]
    server.reply([bike])
    server.reply(
        [
            {"id": 13, "types": ["Swim"], "threshold_pace": 1.25, "lthr": 150, "max_hr": 180},
            bike,
            {"id": 12, "types": ["Run"], "threshold_pace": 4.0, "lthr": 172},
        ]
    )

    alone = api.get(AT_INTERVALS).json()
    among = api.get(AT_INTERVALS).json()

    assert alone == {"indoor_ftp": False, "thresholds": expected}
    # 1000 / 4 = 250 seconds per kilometre, 100 / 1.25 = 80 seconds per 100 m,
    # and the swim's heart rates, from its group (step 4 of stage 3).
    assert among == {
        "indoor_ftp": False,
        "thresholds": [
            *expected,
            {"sport": "run", "kind": "threshold_pace", "value": 250.0},
            {"sport": "run", "kind": "lthr", "value": 172.0},
            {"sport": "swim", "kind": "css", "value": 80.0},
            {"sport": "swim", "kind": "lthr", "value": 150.0},
            {"sport": "swim", "kind": "max_hr", "value": 180.0},
        ],
    }


def test_a_pace_on_a_half_second_goes_up_and_one_outside_its_bounds_is_left_out(
    api: TestClient, server: FakeIntervals
) -> None:
    server.reply(
        [
            # 1000 / 4.0733197556008145 = 245.5 exactly, in doubles: 246.
            {"id": 12, "types": ["Run"], "threshold_pace": 4.0733197556008145},
            # 100 / 2.05 = 48.78..., 49: faster than 0:50 per 100 m, left out.
            {"id": 13, "types": ["Swim"], "threshold_pace": 2.05},
        ]
    )
    server.reply(
        [
            # Seconds per kilometre where a speed is meant: 1000 / 245 = 4.08...,
            # 4 seconds per kilometre, out of bounds: left out.
            {"id": 12, "types": ["Run"], "threshold_pace": 245.0, "lthr": 172},
            # 100 / 1.183431952662722 = 84.5 exactly, in doubles: 85.
            {"id": 13, "types": ["Swim"], "threshold_pace": 1.183431952662722},
        ]
    )

    first = api.get(AT_INTERVALS).json()["thresholds"]
    second = api.get(AT_INTERVALS).json()["thresholds"]

    assert first == [{"sport": "run", "kind": "threshold_pace", "value": 246.0}]
    assert second == [
        {"sport": "run", "kind": "lthr", "value": 172.0},
        {"sport": "swim", "kind": "css", "value": 85.0},
    ]


def test_without_groups_for_runs_and_swims_those_for_trail_runs_and_open_water_are_read(
    api: TestClient, server: FakeIntervals
) -> None:
    server.reply(
        [
            {"id": 15, "types": ["TrailRun"], "threshold_pace": 4.2, "max_hr": 190},
            {"id": 16, "types": ["OpenWaterSwim"], "threshold_pace": 1.18, "lthr": 148},
        ]
    )

    # 1000 / 4.2 = 238.09..., 238; 100 / 1.18 = 84.74..., 85.
    assert api.get(AT_INTERVALS).json()["thresholds"] == [
        {"sport": "run", "kind": "threshold_pace", "value": 238.0},
        {"sport": "run", "kind": "max_hr", "value": 190.0},
        {"sport": "swim", "kind": "css", "value": 85.0},
        {"sport": "swim", "kind": "lthr", "value": 148.0},
    ]


def test_without_an_api_key_there_is_nothing_to_look_up(
    migrated_database: str,
) -> None:
    with TestClient(create_app(make_settings(database_url=migrated_database))) as client:
        assert client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success

        response = client.get(AT_INTERVALS)

    assert response.status_code == 409
    assert response.json() == {
        "detail": "Intervals.icu is not connected: no API key is set for this account."
    }


def test_a_key_intervals_refuses_is_a_502(api: TestClient, server: FakeIntervals) -> None:
    server.reply(status=401, text="Unauthorized")

    response = api.get(AT_INTERVALS)

    assert response.status_code == 502
    assert response.json() == {"detail": "Intervals.icu did not accept the API key"}


def test_an_intervals_that_fails_is_a_502_that_repeats_nothing_it_said(
    api: TestClient, server: FakeIntervals
) -> None:
    server.reply(status=500, text="FTP 251 W for Test Athlete")

    response = api.get(AT_INTERVALS)

    assert response.status_code == 502
    assert response.json() == {"detail": "Intervals.icu could not be reached"}


def test_the_intervals_rate_limit_is_a_503_that_says_when_to_come_back(
    api: TestClient, server: FakeIntervals
) -> None:
    server.reply(status=429, headers={"Retry-After": "370"})

    response = api.get(AT_INTERVALS)

    assert response.status_code == 503
    assert response.headers["retry-after"] == "370"
    assert response.json() == {"detail": "Intervals.icu rate limit reached"}


def test_every_answer_about_thresholds_is_not_to_be_stored(
    api: TestClient, server: FakeIntervals, athlete: Athlete
) -> None:
    server.reply(payloads.SPORT_SETTINGS)

    for response in (
        api.get(THRESHOLDS),
        api.post(THRESHOLDS, json={"sport": "bike", "kind": "ftp", "value": 1, "source": "manual"}),
        api.get(AT_INTERVALS),
        api.get(PROPOSALS),
        api.post(CSS_FROM_TEST, json={"time_400m": "6:40", "time_200m": "3:10"}),
        api.post(CSS_FROM_TEST, json={"time_400m": "3:10", "time_200m": "6:40"}),
    ):
        assert response.headers["cache-control"] == "no-store"


# --- the CSS from test times ------------------------------------------------------------------


def css_from_test(api: TestClient, t400: Any, t200: Any) -> tuple[int, Any]:
    response = api.post(CSS_FROM_TEST, json={"time_400m": t400, "time_200m": t200})
    return response.status_code, response.json()


@pytest.mark.parametrize(
    ("t400", "t200", "css"),
    [
        # Spec 8.4: the pace per 100 m is (T400 - T200) / 2 seconds.
        # 6:40 is 400 s and 3:10 is 190 s: (400 - 190) / 2 = 105.
        ("6:40", "3:10", 105.0),
        # 6:41 is 401 s: (401 - 190) / 2 = 105.5, which stands on a half second.
        ("6:41", "3:10", 105.5),
        # On the bounds: 4:50 is 290 s, (290 - 190) / 2 = 50, which is 0:50;
        # 13:10 is 790 s, (790 - 190) / 2 = 300, which is 5:00.
        ("4:50", "3:10", 50.0),
        ("13:10", "3:10", 300.0),
        # A leading zero, and spaces around, are read as the rules read them.
        (" 06:40 ", "3:10", 105.0),
    ],
)
def test_the_css_is_worked_out_from_a_400_m_and_a_200_m_test_time(
    api: TestClient, t400: str, t200: str, css: float
) -> None:
    assert css_from_test(api, t400, t200) == (200, {"css": css})


@pytest.mark.parametrize(
    ("t400", "t200", "sentence"),
    [
        ("6.40", "3:10", "A test time is written as minutes and two digits of seconds, like 6:40"),
        (
            "6:40",
            "3:10.5",
            "A test time is written as minutes and two digits of seconds, like 6:40",
        ),
        ("", "3:10", "A test time is written as minutes and two digits of seconds, like 6:40"),
        ("0:00", "3:10", "A test time has to be above zero"),
        ("6:40", "0:00", "A test time has to be above zero"),
        ("3:10", "3:10", "The 400 m time has to be slower than the 200 m time"),
        ("3:00", "3:10", "The 400 m time has to be slower than the 200 m time"),
        # (290 - 192) / 2 = 49 and (791 - 190) / 2 = 300.5: just outside 0:50 to 5:00.
        ("4:50", "3:12", "Those test times give a CSS outside 0:50 to 5:00 per 100 m"),
        ("13:11", "3:10", "Those test times give a CSS outside 0:50 to 5:00 per 100 m"),
    ],
)
def test_test_times_that_give_no_css_are_refused_in_a_sentence(
    api: TestClient, t400: str, t200: str, sentence: str
) -> None:
    assert css_from_test(api, t400, t200) == (422, {"detail": sentence})


@pytest.mark.parametrize(
    "said",
    [
        {"time_400m": 400, "time_200m": 190},
        {"time_400m": "6:40", "time_200m": 190},
        {"time_400m": "6:40"},
        {"time_200m": "3:10"},
        {"time_400m": "6:40", "time_200m": "3:10", "kept": True},
        {},
    ],
)
def test_what_is_not_two_test_times_is_the_frameworks_refusal(
    api: TestClient, said: dict[str, Any]
) -> None:
    response = api.post(CSS_FROM_TEST, json=said)

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)


def test_working_out_a_css_writes_nothing_and_needs_no_athlete(
    api: TestClient, engine: Engine
) -> None:
    before = every_table(engine)

    # Before the first sync there is no athlete: the answer needs none.
    assert css_from_test(api, "6:40", "3:10") == (200, {"css": 105.0})
    assert css_from_test(api, "3:10", "6:40")[0] == 422
    # Twice is the same answer: it is safe to send again.
    assert css_from_test(api, "6:40", "3:10") == (200, {"css": 105.0})

    assert every_table(engine) == before


def test_the_wider_routes_are_in_the_openapi_document(api: TestClient) -> None:
    described = api.get("/api/openapi.json").json()
    schemas = described["components"]["schemas"]

    assert "post" in described["paths"]["/api/v1/athlete/thresholds/css-from-test"]
    assert set(schemas["CssTestTimes"]["properties"]) == {"time_400m", "time_200m"}
    assert set(schemas["CssFromTest"]["properties"]) == {"css"}
    assert {"value", "pace"} <= set(schemas["Confirmation"]["properties"])
    assert schemas["ThresholdOf"]["properties"]["kind"]["enum"] == [
        "ftp",
        "threshold_pace",
        "css",
        "lthr",
        "max_hr",
    ]
    assert schemas["ThresholdOf"]["properties"]["sport"]["enum"] == ["bike", "run", "swim"]


# --- the FTP the rides show -------------------------------------------------------------------


def ride(
    engine: Engine,
    athlete: Athlete,
    day: str,
    curve: dict[int, float] | None = None,
    *,
    hour: int = 10,
    **values: Any,
) -> uuid.UUID:
    """A ride on `day` that counts, its streams read and its numbers of the current formulas.

    With its stored power curve, by duration in seconds, if it has one. It
    starts at `hour` in UTC. `values` sets any other column. Answers with our
    id of the activity.
    """
    when = date.fromisoformat(day)
    with Session(engine) as session, session.begin():
        activity = Activity(
            athlete_id=athlete.id,
            intervals_id=f"i{next(NUMBERS)}",
            sport="bike",
            type="VirtualRide",
            start_time=datetime(when.year, when.month, when.day, hour, 0, tzinfo=UTC),
            local_date=when,
            raw={},
            **({"streams_fetched_at": NOW, "model_version": MODEL_VERSION} | values),
        )
        session.add(activity)
        session.flush()
        if curve is not None:
            session.add(
                ActivityCurve(
                    activity_id=activity.id,
                    kind=POWER_CURVE,
                    durations=list(curve),
                    best_values=list(curve.values()),
                )
            )
        return activity.id


def proposal(api: TestClient) -> dict[str, Any]:
    """The bike's FTP, the first of the three proposals (the run's is second, the swim's
    third)."""
    response = api.get(PROPOSALS)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["today"] == TODAY
    ftp, run, swim = body["proposals"]
    assert (ftp["kind"], run["kind"], swim["kind"]) == ("ftp", "threshold_pace", "css")
    found: dict[str, Any] = ftp
    return found


def test_the_proposals_need_a_login(anonymous: TestClient) -> None:
    assert anonymous.get(PROPOSALS).status_code == 401


def test_before_the_first_sync_there_is_nothing_to_propose(api: TestClient) -> None:
    response = api.get(PROPOSALS)

    assert response.status_code == 200
    assert response.json() == {"today": None, "proposals": []}


def test_with_no_rides_there_is_no_estimate_but_the_period_is_given(
    api: TestClient, athlete: Athlete
) -> None:
    response = api.get(PROPOSALS)

    assert response.status_code == 200
    assert response.json() == {
        "today": TODAY,
        "proposals": [
            {
                "sport": "bike",
                "kind": "ftp",
                "verdict": "no_estimate",
                "basis": None,
                "in_force": None,
                # 2026-12-01 and the 89 days before: 1 December, 30 of November,
                # 31 of October, 28 of September down to the 3rd (30 - 3 + 1).
                # 1 + 30 + 31 + 28 = 90.
                "first_day": FIRST_DAY,
                "last_day": TODAY,
                "rides": 0,
                "waiting": 0,
                "estimate": None,
                "shorter": None,
            },
            {
                "sport": "run",
                "kind": "threshold_pace",
                "verdict": "no_fit",
                "pace_s_per_km": None,
                "in_force_s_per_km": None,
                "difference": None,
                "margin": 0.02,
                "first_day": FIRST_DAY,
                "last_day": TODAY,
                "runs": 0,
                "waiting": 0,
                "efforts": [],
                "no_fit": "no_efforts",
                "why": (
                    "No outdoor run of the last 90 days with an altitude profile lasts"
                    " 3 minutes, so there is no pace to propose"
                ),
                "assumes": critical_speed.ASSUMES,
            },
            {
                "sport": "swim",
                "kind": "css",
                "verdict": "no_fit",
                "css_s_per_100m": None,
                "in_force_s_per_100m": None,
                "difference": None,
                "margin": 0.02,
                "first_day": FIRST_DAY,
                "last_day": TODAY,
                "swims": 0,
                "waiting": 0,
                "laps": [],
                "no_fit": "no_400",
                "why": (
                    "No pool swim of the last 90 days has a lap of exactly 400 m, so there"
                    " is no CSS to propose"
                ),
                "assumes": css_laps.ASSUMES,
            },
        ],
    }


def test_with_no_ftp_in_force_the_estimate_is_a_candidate(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    held = ride(engine, athlete, "2026-11-14", {1200: 260.0}, name="Made-up twenty")
    ride(engine, athlete, "2026-11-20", {300: 300.0, 600: 270.0})

    found = proposal(api)

    assert (found["verdict"], found["in_force"]) == ("candidate", None)
    assert (found["rides"], found["waiting"]) == (2, 0)
    assert found["estimate"] == {
        # 260 * 19 / 20 = 4940 / 20 = 247.0, a whole watt already.
        "value": 247,
        "watts": 247.0,
        "share": 0.95,
        "best": {
            "watts": 260.0,
            "day": "2026-11-14",
            "activity_id": str(held),
            "name": "Made-up twenty",
        },
        # No FTP in force to hold it against.
        "difference": None,
        "margin": 0.02,
        "cross_check": {
            # Work: 300 * 300 = 90,000 J and 270 * 600 = 162,000 J. Through two
            # points the line is exact: CP = (162000 - 90000) / (600 - 300)
            # = 72000 / 300 = 240.
            "critical_power": 240.0,
            # (240 - 247) / 247 = -7 / 247 = -0.02834...
            "difference": (240 - 247) / 247,
            "tolerance": 0.03,
            # 100 * 240 = 24000 >= 97 * 247 = 23959: within 3% below.
            "supports": True,
            "efforts": [
                {"seconds": 300, "watts": 300.0, "day": "2026-11-20"},
                {"seconds": 600, "watts": 270.0, "day": "2026-11-20"},
            ],
        },
    }


def test_an_estimate_well_above_with_support_is_proposed(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    confirm(api, value=250, valid_from="2026-11-01")
    held = ride(engine, athlete, "2026-11-14", {1200: 280.0}, name="Made-up twenty")
    ride(engine, athlete, "2026-11-20", {300: 330.0, 600: 300.0})

    found = proposal(api)

    assert (found["verdict"], found["in_force"]) == ("proposed", 250.0)
    assert found["estimate"] == {
        # 280 * 19 / 20 = 5320 / 20 = 266.0.
        "value": 266,
        "watts": 266.0,
        "share": 0.95,
        "best": {
            "watts": 280.0,
            "day": "2026-11-14",
            "activity_id": str(held),
            "name": "Made-up twenty",
        },
        # (266 - 250) / 250 = 16 / 250 = 0.064; 100 * 16 = 1600 > 2 * 250 = 500: above.
        "difference": 0.064,
        "margin": 0.02,
        "cross_check": {
            # Work: 330 * 300 = 99,000 J and 300 * 600 = 180,000 J;
            # CP = (180000 - 99000) / 300 = 81000 / 300 = 270.
            "critical_power": 270.0,
            # (270 - 266) / 266 = 4 / 266 = 0.01503...
            "difference": (270 - 266) / 266,
            "tolerance": 0.03,
            # Above the estimate: 27000 >= 97 * 266 = 25802.
            "supports": True,
            "efforts": [
                {"seconds": 300, "watts": 330.0, "day": "2026-11-20"},
                {"seconds": 600, "watts": 300.0, "day": "2026-11-20"},
            ],
        },
    }


def test_an_estimate_well_above_without_support_is_unsupported(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    confirm(api, value=250, valid_from="2026-11-01")
    held = ride(engine, athlete, "2026-11-14", {1200: 280.0}, name="Made-up twenty")
    ride(engine, athlete, "2026-11-20", {300: 280.0, 600: 260.0})

    found = proposal(api)

    assert (found["verdict"], found["in_force"]) == ("unsupported", 250.0)
    assert found["estimate"] == {
        # 280 * 19 / 20 = 266.0.
        "value": 266,
        "watts": 266.0,
        "share": 0.95,
        "best": {
            "watts": 280.0,
            "day": "2026-11-14",
            "activity_id": str(held),
            "name": "Made-up twenty",
        },
        # (266 - 250) / 250 = 0.064: above by more than 2%.
        "difference": 0.064,
        "margin": 0.02,
        "cross_check": {
            # Work: 280 * 300 = 84,000 J and 260 * 600 = 156,000 J;
            # CP = (156000 - 84000) / 300 = 72000 / 300 = 240.
            "critical_power": 240.0,
            # (240 - 266) / 266 = -26 / 266 = -0.0977...
            "difference": (240 - 266) / 266,
            "tolerance": 0.03,
            # 100 * 240 = 24000 < 97 * 266 = 25802: more than 3% below.
            "supports": False,
            "efforts": [
                {"seconds": 300, "watts": 280.0, "day": "2026-11-20"},
                {"seconds": 600, "watts": 260.0, "day": "2026-11-20"},
            ],
        },
    }


def test_an_estimate_well_above_with_no_cross_check_is_unsupported(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    confirm(api, value=250, valid_from="2026-11-01")
    held = ride(engine, athlete, "2026-11-14", {300: 330.0, 1200: 280.0})

    found = proposal(api)

    assert found["verdict"] == "unsupported"
    assert found["estimate"] == {
        # 280 * 19 / 20 = 266.0.
        "value": 266,
        "watts": 266.0,
        "share": 0.95,
        "best": {"watts": 280.0, "day": "2026-11-14", "activity_id": str(held), "name": None},
        # (266 - 250) / 250 = 0.064.
        "difference": 0.064,
        "margin": 0.02,
        # One of the fit's durations is no line.
        "cross_check": None,
    }


def test_an_estimate_within_2_percent_is_in_line(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    confirm(api, value=250, valid_from="2026-11-01")
    held = ride(engine, athlete, "2026-11-14", {1200: 266.0}, name="Made-up twenty")

    found = proposal(api)

    assert (found["verdict"], found["in_force"]) == ("in_line", 250.0)
    assert found["estimate"] == {
        # 266 * 19 / 20 = 5054 / 20 = 252.7, to the nearest whole watt 253.
        "value": 253,
        "watts": 252.7,
        "share": 0.95,
        "best": {
            "watts": 266.0,
            "day": "2026-11-14",
            "activity_id": str(held),
            "name": "Made-up twenty",
        },
        # (253 - 250) / 250 = 3 / 250 = 0.012; 100 * 3 = 300 <= 500: in line.
        "difference": 0.012,
        "margin": 0.02,
        "cross_check": None,
    }


def test_an_estimate_well_below_is_below_whatever_the_cross_check_says(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    confirm(api, value=250, valid_from="2026-11-01")
    held = ride(engine, athlete, "2026-11-14", {1200: 240.0}, name="Made-up twenty")
    ride(engine, athlete, "2026-11-20", {300: 280.0, 600: 260.0})

    found = proposal(api)

    assert (found["verdict"], found["in_force"]) == ("below", 250.0)
    assert found["estimate"] == {
        # 240 * 19 / 20 = 4560 / 20 = 228.0.
        "value": 228,
        "watts": 228.0,
        "share": 0.95,
        "best": {
            "watts": 240.0,
            "day": "2026-11-14",
            "activity_id": str(held),
            "name": "Made-up twenty",
        },
        # (228 - 250) / 250 = -22 / 250 = -0.088; 100 * 22 = 2200 > 500: below.
        "difference": -0.088,
        "margin": 0.02,
        "cross_check": {
            # As above: CP = (156000 - 84000) / 300 = 240.
            "critical_power": 240.0,
            # (240 - 228) / 228 = 12 / 228 = 0.0526...
            "difference": (240 - 228) / 228,
            "tolerance": 0.03,
            # 24000 >= 97 * 228 = 22116.
            "supports": True,
            "efforts": [
                {"seconds": 300, "watts": 280.0, "day": "2026-11-20"},
                {"seconds": 600, "watts": 260.0, "day": "2026-11-20"},
            ],
        },
    }


def test_the_estimate_is_held_against_the_ftp_in_force_today(
    api: TestClient, engine: Engine, athlete: Athlete, clock: Clock
) -> None:
    confirm(api, value=250, valid_from="2026-11-10")
    clock.now += timedelta(minutes=1)
    # Confirmed later, but for an earlier day: 250 holds today, from 10 November.
    confirm(api, value=240, valid_from="2026-09-01")
    ride(engine, athlete, "2026-11-14", {1200: 266.0})

    found = proposal(api)

    assert found["in_force"] == 250.0
    # 266 * 19 / 20 = 252.7, value 253. Against 250: 3 / 250 = 0.012, in line.
    # Against 240 it would have been 13 / 240 = 0.054, above.
    assert (found["verdict"], found["estimate"]["difference"]) == ("in_line", 0.012)


def test_rides_still_waiting_are_counted_and_their_curves_left_out(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    ride(engine, athlete, "2026-11-14", {1200: 260.0})
    # Numbers of older formulas: computed again before they are used.
    ride(engine, athlete, "2026-11-15", {1200: 300.0}, model_version=MODEL_VERSION - 1)
    # Streams still to fetch.
    ride(engine, athlete, "2026-11-16", streams_fetched_at=None, model_version=None)

    found = proposal(api)

    assert (found["rides"], found["waiting"]) == (1, 2)
    # 260 * 19 / 20 = 247.0: from the one ride read, not from the 300 W one.
    assert found["estimate"]["best"]["watts"] == 260.0
    assert found["estimate"]["value"] == 247


def test_the_ride_of_the_best_20_minutes_is_one_whose_detail_can_be_read(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    ride(engine, athlete, "2026-11-10", {1200: 250.0}, name="Not the best")
    held = ride(engine, athlete, "2026-11-14", {1200: 270.0}, name="Made-up twenty")

    best = proposal(api)["estimate"]["best"]

    assert (best["activity_id"], best["name"], best["day"]) == (
        str(held),
        "Made-up twenty",
        "2026-11-14",
    )
    detail = api.get(f"/api/v1/activities/{best['activity_id']}")
    assert detail.status_code == 200
    assert (detail.json()["id"], detail.json()["day"]) == (str(held), "2026-11-14")


def test_the_90_days_end_today_where_the_athlete_lives(
    api: TestClient, engine: Engine, athlete: Athlete, clock: Clock
) -> None:
    # Two at night on 2 December in UTC is eleven at night on 1 December in Sao Paulo.
    clock.now = datetime(2026, 12, 2, 2, 0, tzinfo=UTC)
    ride(engine, athlete, "2026-09-03", {1200: 260.0})
    # The day before the period, which would be in it if today were 2 December.
    ride(engine, athlete, "2026-09-02", {1200: 300.0})

    found = proposal(api)

    assert (found["first_day"], found["last_day"]) == (FIRST_DAY, TODAY)
    assert found["rides"] == 1
    assert (found["estimate"]["best"]["day"], found["estimate"]["best"]["watts"]) == (
        "2026-09-03",
        260.0,
    )


def test_with_no_20_minutes_the_estimate_from_shorter_efforts_is_proposed_and_taken(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    """Step A5 of stage 5. Four durations of the fit, flat at 300 W, on one ride: their mean
    is 450, a whole number, so the fit's critical power is 300 exactly."""
    confirm(api, value=250, valid_from="2026-11-01")
    ride(engine, athlete, "2026-11-20", dict.fromkeys((180, 300, 600, 720), 300.0))
    value = math.floor(300.0 * SHORTER_NUMERATOR / SHORTER_DENOMINATOR + 0.5)

    found = proposal(api)

    assert (found["verdict"], found["basis"], found["estimate"]) == (
        "proposed",
        "shorter_efforts",
        None,
    )
    shorter = found["shorter"]
    assert shorter["critical_power"] == 300.0
    assert shorter["watts"] == 300.0 * SHORTER_NUMERATOR / SHORTER_DENOMINATOR
    assert shorter["value"] == value
    assert shorter["difference"] == (value - 250) / 250
    assert (shorter["share"], shorter["margin"]) == (SHORTER_SHARE, MARGIN_SHARE)
    assert shorter["assumes"] == SHORTER_ASSUMES
    assert [one["seconds"] for one in shorter["efforts"]] == [180, 300, 600, 720]

    taken = confirm(api, value=value, source="estimated")
    (ftp,) = [one for one in taken["thresholds"] if (one["sport"], one["kind"]) == ("bike", "ftp")]
    assert (ftp["in_force"]["value"], ftp["in_force"]["source"]) == (value, "estimated")
    # Taken, the proposal ends: the estimate is now the FTP in force.
    assert proposal(api)["verdict"] == "in_line"


def test_reading_the_proposals_writes_nothing(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    confirm(api, value=250, valid_from="2026-11-01")
    ride(engine, athlete, "2026-11-14", {1200: 280.0})
    ride(engine, athlete, "2026-11-20", {300: 330.0, 600: 300.0})
    ride(engine, athlete, "2026-11-21", streams_fetched_at=None, model_version=None)
    run(engine, athlete, "2026-11-22", on_a_line(4.0, 200.0))
    before = every_table(engine)

    first = api.get(PROPOSALS)
    second = api.get(PROPOSALS)

    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert every_table(engine) == before


def test_the_proposals_are_in_the_openapi_document(api: TestClient) -> None:
    described = api.get("/api/openapi.json").json()

    assert "get" in described["paths"]["/api/v1/athlete/threshold-proposals"]


# --- confirming the estimate ------------------------------------------------------------------


def test_the_estimate_can_be_confirmed_as_ours_and_is_then_in_line(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    confirm(api, value=250, valid_from="2026-11-01")
    ride(engine, athlete, "2026-11-14", {1200: 280.0})
    ride(engine, athlete, "2026-11-20", {300: 330.0, 600: 300.0})
    # 280 * 19 / 20 = 266: proposed against 250, as above.
    assert proposal(api)["verdict"] == "proposed"

    after = confirm(api, value=266, source="estimated")

    assert of(after, "ftp")["in_force"] == {
        "value": 266.0,
        "valid_from": TODAY,
        "source": "estimated",
        "confirmed_at": "2026-12-01T15:00:00Z",
    }
    found = proposal(api)
    # (266 - 266) / 266 = 0.
    assert (found["verdict"], found["in_force"], found["estimate"]["difference"]) == (
        "in_line",
        266.0,
        0.0,
    )


def test_a_value_that_is_not_the_estimate_cannot_be_confirmed_as_ours(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    ride(engine, athlete, "2026-11-14", {1200: 280.0})

    # The estimate is 266, not 265.
    assert refusal(api, value=265, source="estimated") == (
        409,
        "That is not our estimate any more. Look at what your rides show again",
    )
    assert rows(engine) == 0


def test_with_no_estimate_nothing_can_be_confirmed_as_ours(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # Five minutes, but no twenty.
    ride(engine, athlete, "2026-11-14", {300: 330.0})

    assert refusal(api, value=266, source="estimated") == (
        409,
        "That is not our estimate any more. Look at what your rides show again",
    )
    assert rows(engine) == 0


def test_only_the_ftp_the_runs_pace_and_the_swims_css_can_be_confirmed_as_ours(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    ride(engine, athlete, "2026-11-14", {1200: 280.0})

    assert refusal(api, kind="lthr", value=165, source="estimated") == (
        422,
        "Only the FTP, the run's threshold pace and the swim's CSS have an estimate of ours",
    )
    assert rows(engine) == 0


def test_the_same_estimate_confirmed_twice_is_one_row(
    api: TestClient, engine: Engine, athlete: Athlete, clock: Clock
) -> None:
    ride(engine, athlete, "2026-11-14", {1200: 280.0})

    first = confirm(api, value=266, source="estimated")
    clock.now += timedelta(minutes=1)
    second = confirm(api, value=266, source="estimated")

    assert second == first
    assert rows(engine) == 1


# --- the loads follow a confirmed FTP ---------------------------------------------------------


def paced(
    engine: Engine,
    athlete: Athlete,
    day: str,
    curve: dict[int, float] | None = None,
    **values: Any,
) -> uuid.UUID:
    """A ride on `day`: an hour at 200 W normalized, with Intervals.icu's FTP of 250 and load of 58.

    It holds the load an earlier rebuild left, with Intervals.icu's FTP:
    1 h x (200 / 250)^2 x 100 = 64, as the formula gives it to the last bit,
    since a rebuild compares exactly. With its power curve as `ride` has it,
    and `values` sets any other column.
    """
    return ride(
        engine,
        athlete,
        day,
        curve,
        **(
            {
                "normalized_watts": 200.0,
                "moving_seconds": 3600,
                "intervals_ftp": 250,
                "intervals_load": 58,
                "load": load(3600, 200.0, 250),
                "load_ftp": 250,
                "load_ftp_source": "intervals",
            }
            | values
        ),
    )


def loaded(engine: Engine, activity_id: uuid.UUID) -> tuple[object, object, object]:
    """An activity's load of ours, the FTP it was worked out with, and whose."""
    with Session(engine) as session:
        activity = session.get_one(Activity, activity_id)
        return activity.load, activity.load_ftp, activity.load_ftp_source


def daily(engine: Engine, day: str) -> float:
    """The stored load of all sports together on `day`."""
    with Session(engine) as session:
        return session.scalars(
            select(DailyLoad.load).where(
                DailyLoad.sport == "all", DailyLoad.local_date == date.fromisoformat(day)
            )
        ).one()


def test_a_confirmed_ftp_brings_the_load_of_its_rides_before_the_answer(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    held = paced(engine, athlete, "2026-11-20")
    rebuild_daily_load(engine, whose(engine), now=NOW)
    assert daily(engine, "2026-11-20") == pytest.approx(64.0)

    after = confirm(api, value=200, valid_from="2026-11-20")

    assert after["loads_changed"] == 1
    # 1 h x (200 / 200)^2 x 100 = 100.
    assert loaded(engine, held) == (pytest.approx(100.0), 200, "ours")
    assert daily(engine, "2026-11-20") == pytest.approx(100.0)
    # What the screens read right after says so too.
    series = api.get("/api/v1/stats/load", params={"from": "2026-11-20", "to": "2026-11-20"})
    assert [(day["day"], day["load"]) for day in series.json()["days"]] == [
        ("2026-11-20", pytest.approx(100.0))
    ]
    calendar = api.get("/api/v1/calendar", params={"from": "2026-11-20", "to": "2026-11-20"})
    shown = [
        (activity["id"], activity["load"], activity["load_source"])
        for week in calendar.json()["weeks"]
        for day in week["days"]
        for activity in day["activities"]
    ]
    assert shown == [(str(held), pytest.approx(100.0), "ours")]


def test_an_ftp_for_an_earlier_first_day_reaches_the_rides_from_that_day_on(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    before = paced(engine, athlete, "2026-11-09")
    reached = [paced(engine, athlete, "2026-11-10"), paced(engine, athlete, "2026-11-25")]

    after = confirm(api, value=225, valid_from="2026-11-10")

    assert after["loads_changed"] == 2
    # 1 h x (200 / 225)^2 x 100 = 6400 / 81 = 79.01...
    for one in reached:
        assert loaded(engine, one) == (pytest.approx(6400 / 81), 225, "ours")
    # Before the 10th none of the athlete's held: still 64, with Intervals.icu's.
    assert loaded(engine, before) == (pytest.approx(64.0), 250, "intervals")


def test_an_ftp_from_after_every_ride_writes_no_activity(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    paced(engine, athlete, "2026-11-20")
    paced(engine, athlete, "2026-11-28")
    activities = every_table(engine)["activity"]

    after = confirm(api, value=200)

    assert after["loads_changed"] == 0
    assert every_table(engine)["activity"] == activities


def test_an_ftp_equal_to_intervals_icus_moves_no_load_but_makes_the_ftp_the_athletes(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    held = paced(engine, athlete, "2026-11-20")

    after = confirm(api, value=250, valid_from="2026-11-01")

    # The load stays 1 h x (200 / 250)^2 x 100 = 64, but the FTP it is worked
    # out with is now the athlete's: the ride is written, and counted.
    assert after["loads_changed"] == 1
    assert loaded(engine, held) == (pytest.approx(64.0), 250, "ours")


@pytest.mark.parametrize(
    ("sport", "kind", "value"),
    [
        ("bike", "lthr", 165),
        ("bike", "max_hr", 188),
        ("run", "lthr", 172),
        ("run", "max_hr", 192),
        ("swim", "lthr", 150),
        ("swim", "max_hr", 180),
    ],
)
def test_a_confirmed_heart_rate_rebuilds_the_loads_and_the_series_as_an_ftp_does(
    api: TestClient, engine: Engine, athlete: Athlete, sport: str, kind: str, value: int
) -> None:
    # The load left is not what the numbers give with Intervals.icu's FTP,
    # and the daily series was never built: the rebuilds write both.
    held = paced(engine, athlete, "2026-11-20", load=None, load_ftp=None, load_ftp_source=None)

    after = confirm(api, sport=sport, kind=kind, value=value)

    assert after["loads_changed"] == 1
    # 1 h x (200 / 250)^2 x 100 = 64.
    assert loaded(engine, held) == (pytest.approx(64.0), 250, "intervals")
    assert daily(engine, "2026-11-20") == pytest.approx(64.0)
    assert rows(engine) == 1


def an_hour_at_160(engine: Engine, athlete: Athlete, day: str, sport: str) -> uuid.UUID:
    """An activity on `day` of an hour at 160 beats a minute, with Intervals.icu's load of 40."""
    seconds = [0.0] * 161
    seconds[160] = 3600.0
    when = date.fromisoformat(day)
    activity_id = uuid.uuid7()
    with Session(engine) as session, session.begin():
        activity = Activity(
            id=activity_id,
            athlete_id=athlete.id,
            intervals_id=f"i{next(NUMBERS)}",
            sport=sport,
            type={"swim": "Swim", "run": "Run", "bike": "Ride"}.get(sport, "Pilates"),
            start_time=datetime(when.year, when.month, when.day, 7, 0, tzinfo=UTC),
            local_date=when,
            raw={},
            moving_seconds=3600,
            intervals_load=40,
            hr_time=encode_hr_time(seconds),
            model_version=MODEL_VERSION,
        )
        session.add(activity)
        session.add(WellnessDay(athlete_id=athlete.id, local_date=when, resting_hr=50))
    return activity_id


def hr_loaded(engine: Engine, activity_id: uuid.UUID) -> tuple[object, ...]:
    """An activity's load of ours and the heart rates behind it, and whose."""
    with Session(engine) as session:
        activity = session.get_one(Activity, activity_id)
        return (
            activity.load,
            activity.load_lthr,
            activity.load_max_hr,
            activity.load_rest_hr,
            activity.load_hr_source,
        )


@pytest.mark.parametrize("k", WEIGHTINGS)
def test_a_confirmed_swim_lthr_brings_the_swims_heart_rate_load_before_the_answer(
    api: TestClient, engine: Engine, athlete: Athlete, k: float
) -> None:
    with Session(engine) as session, session.begin():
        session.get_one(Athlete, athlete.id).hr_weighting = k
    swim = an_hour_at_160(engine, athlete, "2026-11-20", "swim")
    rebuild_daily_load(engine, whose(engine), now=NOW)
    assert daily(engine, "2026-11-20") == pytest.approx(40.0)
    # The maximum alone is not a pair, and Intervals.icu recorded none.
    first = confirm(api, sport="swim", kind="max_hr", value=190, valid_from="2026-11-01")
    assert first["loads_changed"] == 0

    after = confirm(api, sport="swim", kind="lthr", value=160, valid_from="2026-11-01")

    assert after["loads_changed"] == 1
    # An hour at LTHR scores 100, whatever the weighting.
    assert hr_loaded(engine, swim) == (pytest.approx(100.0), 160, 190, 50, "ours")
    assert daily(engine, "2026-11-20") == pytest.approx(100.0)
    # The Calendar brings the same load as the day holds.
    calendar = api.get("/api/v1/calendar", params={"from": "2026-11-20", "to": "2026-11-20"})
    shown = [
        (activity["id"], activity["load"], activity["load_source"])
        for week in calendar.json()["weeks"]
        for day in week["days"]
        for activity in day["activities"]
    ]
    assert shown == [(str(swim), pytest.approx(100.0), "ours")]


def run_or_swim(engine: Engine, athlete: Athlete, day: str, sport: str, **values: Any) -> uuid.UUID:
    """A run or a swim on `day` that counts, at 07:00 UTC; `values` sets any other column."""
    when = date.fromisoformat(day)
    with Session(engine) as session, session.begin():
        activity = Activity(
            athlete_id=athlete.id,
            intervals_id=f"i{next(NUMBERS)}",
            sport=sport,
            type="Run" if sport == "run" else "Swim",
            start_time=datetime(when.year, when.month, when.day, 7, 0, tzinfo=UTC),
            local_date=when,
            raw={},
            **values,
        )
        session.add(activity)
        session.flush()
        return activity.id


def paced_loaded(engine: Engine, activity_id: uuid.UUID) -> tuple[object, object, object]:
    """A run's or a swim's load of ours, the threshold pace it was worked out with, and whose."""
    with Session(engine) as session:
        activity = session.get_one(Activity, activity_id)
        return activity.load, activity.load_pace, activity.load_pace_source


def test_a_confirmed_threshold_pace_brings_the_load_of_its_runs_before_the_answer(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # An hour over 14,400 m is 4 m/s; Intervals.icu's 4 m/s is 250 s/km: 100.
    run = run_or_swim(
        engine,
        athlete,
        "2026-11-20",
        "run",
        moving_seconds=3600,
        distance_m=14_400.0,
        intervals_threshold_pace=4.0,
        intervals_load=70,
    )
    before = run_or_swim(
        engine,
        athlete,
        "2026-10-20",
        "run",
        moving_seconds=3600,
        distance_m=14_400.0,
        intervals_threshold_pace=4.0,
    )
    ride_left = paced(engine, athlete, "2026-11-25")
    rebuild_activity_loads(engine, whose(engine))
    rebuild_daily_load(engine, whose(engine), now=NOW)
    assert paced_loaded(engine, run) == (pytest.approx(100.0), 250.0, "intervals")
    # Ours on Intervals.icu's threshold is stored, not counted: its own 70 is.
    assert daily(engine, "2026-11-20") == pytest.approx(70.0)

    after = confirm(api, sport="run", kind="threshold_pace", pace="3:20", valid_from="2026-11-01")

    assert after["loads_changed"] == 1
    # 200 s/km is 5 m/s: 1 h x (4 / 5)^2 x 100 = 64.
    assert paced_loaded(engine, run) == (pytest.approx(64.0), 200.0, "ours")
    assert daily(engine, "2026-11-20") == pytest.approx(64.0)
    # Before the first day, and the ride, as they were.
    assert paced_loaded(engine, before) == (pytest.approx(100.0), 250.0, "intervals")
    assert loaded(engine, ride_left) == (pytest.approx(64.0), 250, "intervals")


def test_a_confirmed_css_brings_the_load_of_its_swims_before_the_answer(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # An hour over 4,050 m is 1.125 m/s. Intervals.icu's 1.25 m/s is 80 s per
    # 100 m: 1 h x (1.125 / 1.25)^3 x 100 = 72.9.
    swim = run_or_swim(
        engine,
        athlete,
        "2026-11-20",
        "swim",
        moving_seconds=3600,
        distance_m=4050.0,
        intervals_threshold_pace=1.25,
        intervals_load=40,
    )
    rebuild_activity_loads(engine, whose(engine))
    rebuild_daily_load(engine, whose(engine), now=NOW)
    assert paced_loaded(engine, swim) == (pytest.approx(72.9), 80.0, "intervals")
    # Ours on Intervals.icu's CSS is stored, not counted: its own 40 is.
    assert daily(engine, "2026-11-20") == pytest.approx(40.0)

    after = confirm(api, sport="swim", kind="css", pace="1:40", valid_from="2026-11-01")

    assert after["loads_changed"] == 1
    # 100 s per 100 m is 1 m/s: 1 h x 1.125^3 x 100 = 142.3828125.
    assert paced_loaded(engine, swim) == (pytest.approx(142.3828125), 100.0, "ours")
    assert daily(engine, "2026-11-20") == pytest.approx(142.3828125)


def test_a_css_confirmed_from_an_earlier_day_moves_the_swims_from_that_day_on(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # Both swims an hour over 4,050 m, 1.125 m/s, on Intervals.icu's 1.25 m/s:
    # ours 72.9 on each, stored and not counted. Intervals.icu's own: 40 and 45.
    swims = {
        day: run_or_swim(
            engine,
            athlete,
            day,
            "swim",
            moving_seconds=3600,
            distance_m=4050.0,
            intervals_threshold_pace=1.25,
            intervals_load=theirs,
        )
        for day, theirs in (("2026-10-20", 40), ("2026-11-20", 45))
    }
    rebuild_activity_loads(engine, whose(engine))
    rebuild_daily_load(engine, whose(engine), now=NOW)
    assert daily(engine, "2026-10-20") == pytest.approx(40.0)
    assert daily(engine, "2026-11-20") == pytest.approx(45.0)

    # Confirmed today, to hold from 1 November: the later swim only.
    confirm(api, sport="swim", kind="css", pace="1:40", valid_from="2026-11-01")

    # 1 h x (1.125 / 1)^3 x 100 = 142.3828125 on the later swim, which now counts.
    assert paced_loaded(engine, swims["2026-11-20"]) == (
        pytest.approx(142.3828125),
        100.0,
        "ours",
    )
    assert daily(engine, "2026-11-20") == pytest.approx(142.3828125)
    # Before that day: still ours on Intervals.icu's CSS, and its own 40 counts.
    assert paced_loaded(engine, swims["2026-10-20"]) == (pytest.approx(72.9), 80.0, "intervals")
    assert daily(engine, "2026-10-20") == pytest.approx(40.0)


def test_the_same_ftp_confirmed_twice_changes_the_loads_once(
    api: TestClient, engine: Engine, athlete: Athlete, clock: Clock
) -> None:
    paced(engine, athlete, "2026-11-20")

    first = confirm(api, value=200, valid_from="2026-11-20")
    clock.now += timedelta(minutes=1)
    second = confirm(api, value=200, valid_from="2026-11-20")

    assert (first["loads_changed"], second["loads_changed"]) == (1, 0)
    assert {**second, "loads_changed": 1} == first
    assert rows(engine) == 1


def test_confirming_again_finishes_a_first_attempt_cut_before_the_rebuilds(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    held = paced(engine, athlete, "2026-11-20")
    rebuild_daily_load(engine, whose(engine), now=NOW)
    # The row was committed, and the loads are still those of before.
    with Session(engine) as session, session.begin():
        thresholds.confirm(
            session,
            session.get_one(Athlete, athlete.id),
            sport="bike",
            kind="ftp",
            value=200,
            valid_from=date(2026, 11, 20),
            source="manual",
            now=NOW,
        )

    after = confirm(api, value=200, valid_from="2026-11-20")

    assert rows(engine) == 1
    assert after["loads_changed"] == 1
    # 1 h x (200 / 200)^2 x 100 = 100.
    assert loaded(engine, held) == (pytest.approx(100.0), 200, "ours")
    assert daily(engine, "2026-11-20") == pytest.approx(100.0)


def test_a_value_refused_as_out_of_bounds_rebuilds_nothing(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # Loads a rebuild would change: none stored, and no daily series.
    paced(engine, athlete, "2026-11-20", load=None, load_ftp=None, load_ftp_source=None)
    # The first request brings the accounts into their table (spec 5.6); here it has been.
    api.get(THRESHOLDS)
    before = every_table(engine)

    assert refusal(api, value=2500, valid_from="2026-11-01") == (
        422,
        "An FTP is between 50 and 600 watts",
    )
    assert every_table(engine) == before


def test_a_value_refused_as_not_the_estimate_rebuilds_nothing(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    paced(
        engine,
        athlete,
        "2026-11-20",
        {1200: 280.0},
        load=None,
        load_ftp=None,
        load_ftp_source=None,
    )
    # The first request brings the accounts into their table (spec 5.6); here it has been.
    api.get(THRESHOLDS)
    before = every_table(engine)

    # The estimate is 280 * 19 / 20 = 266, not 265.
    assert refusal(api, value=265, source="estimated") == (
        409,
        "That is not our estimate any more. Look at what your rides show again",
    )
    assert every_table(engine) == before


def test_a_sync_running_does_not_stop_a_confirmation_or_its_loads(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    held = paced(engine, athlete, "2026-11-20")

    with engine.connect() as other:
        wait_for_lock(other, "intervals-sync", whose(engine))

        response = api.post(
            THRESHOLDS,
            json={
                "sport": "bike",
                "kind": "ftp",
                "value": 200,
                "valid_from": "2026-11-20",
                "source": "manual",
            },
        )

    assert response.status_code == 200, response.text
    assert response.json()["loads_changed"] == 1
    # 1 h x (200 / 200)^2 x 100 = 100.
    assert loaded(engine, held) == (pytest.approx(100.0), 200, "ours")


def test_our_estimate_confirmed_brings_the_loads_like_any_other_value(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # An hour at 240 W normalized today, holding the best 20 minutes of 280 W.
    held = paced(
        engine,
        athlete,
        TODAY,
        {1200: 280.0},
        normalized_watts=240.0,
        load=None,
        load_ftp=None,
        load_ftp_source=None,
    )

    # The estimate: 280 * 19 / 20 = 266.
    after = confirm(api, value=266, source="estimated")

    assert after["loads_changed"] == 1
    # 1 h x (240 / 266)^2 x 100 = 5,760,000 / 70,756 = 81.40...
    assert loaded(engine, held) == (pytest.approx(5_760_000 / 70_756), 266, "ours")


def test_reading_the_thresholds_answers_what_it_did_and_no_count(
    api: TestClient, athlete: Athlete
) -> None:
    after = confirm(api, value=250)

    read = api.get(THRESHOLDS).json()

    assert set(read) == {"today", "thresholds"}
    assert read == {"today": after["today"], "thresholds": after["thresholds"]}


# --- the run's threshold pace the runs show (step A2 of stage 5) ------------------------------

# The durations the fit reads, from 3 to 30 minutes.
FIT_SECONDS = (180, 240, 300, 360, 420, 480, 600, 720, 900, 1200, 1500, 1800)


def run(
    engine: Engine,
    athlete: Athlete,
    day: str,
    flat: dict[int, float] | None = None,
    *,
    recorded: dict[int, float] | None = None,
    **values: Any,
) -> uuid.UUID:
    """An outdoor run on `day` that counts, its streams read and its numbers of the current
    formulas, with its stored flat-equivalent and recorded best distances, if it has them.
    `values` sets any other column."""
    when = date.fromisoformat(day)
    with Session(engine) as session, session.begin():
        activity = Activity(
            athlete_id=athlete.id,
            intervals_id=f"i{next(NUMBERS)}",
            sport="run",
            type="Run",
            start_time=datetime(when.year, when.month, when.day, 10, 0, tzinfo=UTC),
            local_date=when,
            raw={},
            **(
                {"indoor": False, "streams_fetched_at": NOW, "model_version": MODEL_VERSION}
                | values
            ),
        )
        session.add(activity)
        session.flush()
        for kind, curve in ((RUN_FLAT_CURVE, flat), (RUN_CURVE, recorded)):
            if curve is not None:
                session.add(
                    ActivityCurve(
                        activity_id=activity.id,
                        kind=kind,
                        durations=list(curve),
                        best_values=list(curve.values()),
                    )
                )
        return activity.id


def on_a_line(
    speed: float, d_prime: float, seconds: tuple[int, ...] = FIT_SECONDS
) -> dict[int, float]:
    """Best distances on distance = speed x t + D' exactly."""
    return {one: speed * one + d_prime for one in seconds}


def run_proposal(api: TestClient) -> dict[str, Any]:
    response = api.get(PROPOSALS)
    assert response.status_code == 200, response.text
    (found,) = [one for one in response.json()["proposals"] if one["kind"] == "threshold_pace"]
    assert found["sport"] == "run"
    result: dict[str, Any] = found
    return result


def confirm_pace(api: TestClient, pace: str, **said: Any) -> dict[str, Any]:
    return confirm(api, sport="run", kind="threshold_pace", pace=pace, **said)


def test_with_no_pace_in_force_the_runs_pace_is_a_candidate(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # 4 m/s and 200 m above it: 4 x 180 + 200 = 920 m in 3 minutes, and so on to
    # 4 x 1800 + 200 = 7,400 m in 30. 1000 / 4 = 250 s per km.
    run(engine, athlete, "2026-11-20", on_a_line(4.0, 200.0))

    found = run_proposal(api)

    assert found == {
        "sport": "run",
        "kind": "threshold_pace",
        "verdict": "candidate",
        "pace_s_per_km": 250,
        "in_force_s_per_km": None,
        "difference": None,
        "margin": 0.02,
        "first_day": FIRST_DAY,
        "last_day": TODAY,
        "runs": 1,
        "waiting": 0,
        "efforts": [
            {"duration_seconds": one, "distance_m": 4.0 * one + 200.0, "day": "2026-11-20"}
            for one in FIT_SECONDS
        ],
        "no_fit": None,
        "why": None,
        "assumes": critical_speed.ASSUMES,
    }


@pytest.mark.parametrize(
    ("in_force", "verdict"),
    [
        # 250 against 256: 100 x 6 = 600 > 2 x 256 = 512, more than 2% faster.
        ("4:16", "faster"),
        # 250 against 255: 100 x 5 = 500 <= 2 x 255 = 510, within 2%, the end included.
        ("4:15", "in_line"),
        # 250 against 245: 100 x 5 = 500 > 2 x 245 = 490, more than 2% slower.
        ("4:05", "slower"),
    ],
)
def test_the_runs_pace_is_held_against_the_pace_in_force(
    api: TestClient, engine: Engine, athlete: Athlete, in_force: str, verdict: str
) -> None:
    confirm_pace(api, in_force, valid_from="2026-11-01")
    run(engine, athlete, "2026-11-20", on_a_line(4.0, 200.0))

    found = run_proposal(api)

    seconds = 60 * int(in_force[0]) + int(in_force[2:])
    assert (found["verdict"], found["pace_s_per_km"], found["in_force_s_per_km"]) == (
        verdict,
        250,
        seconds,
    )
    assert found["difference"] == (250 - seconds) / seconds


def test_the_runs_efforts_are_the_best_of_the_outdoor_runs_of_the_90_days_hill_corrected(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    """The athlete's way (2026-12-21): the flat-equivalent efforts of every outdoor run."""
    # The fit's three shortest and its longest, on 4 m/s and 200 m.
    run(engine, athlete, "2026-11-10", on_a_line(4.0, 200.0, (180, 240, 300)))
    run(engine, athlete, "2026-11-20", on_a_line(4.0, 200.0, (900,)))
    # Recorded efforts alone are never read, however fast.
    run(engine, athlete, "2026-11-21", recorded=on_a_line(6.0, 0.0))
    # Nor an indoor run's, nor a run before the period, nor one of older formulas.
    run(engine, athlete, "2026-11-22", on_a_line(6.0, 0.0), indoor=True)
    run(engine, athlete, "2026-09-02", on_a_line(6.0, 0.0))
    run(engine, athlete, "2026-11-23", on_a_line(6.0, 0.0), model_version=MODEL_VERSION - 1)
    # A run whose streams wait, and an indoor one, which would bring nothing.
    run(engine, athlete, "2026-11-24", streams_fetched_at=None, model_version=None)
    run(engine, athlete, "2026-11-25", streams_fetched_at=None, model_version=None, indoor=True)

    found = run_proposal(api)

    # The two runs read, and two waiting: the older formulas and the streams to fetch.
    assert (found["runs"], found["waiting"]) == (2, 2)
    assert [(one["duration_seconds"], one["day"]) for one in found["efforts"]] == [
        (180, "2026-11-10"),
        (240, "2026-11-10"),
        (300, "2026-11-10"),
        (900, "2026-11-20"),
    ]
    assert (found["verdict"], found["pace_s_per_km"]) == ("candidate", 250)


@pytest.mark.parametrize(
    ("seconds", "no_fit", "why"),
    [
        (
            (180, 240),
            "too_few_durations",
            "Your outdoor runs of the last 90 days reach fewer than 3 of the durations from"
            " 3 to 30 minutes, so there is no pace to propose",
        ),
        (
            (180, 240, 300, 360, 420, 480, 600, 720),
            "longest_too_short",
            "No outdoor run of the last 90 days with an altitude profile lasts 15 minutes,"
            " so there is no pace to propose",
        ),
    ],
)
def test_with_no_fit_the_answer_says_why_in_a_fixed_sentence(
    api: TestClient,
    engine: Engine,
    athlete: Athlete,
    seconds: tuple[int, ...],
    no_fit: str,
    why: str,
) -> None:
    confirm_pace(api, "4:16", valid_from="2026-11-01")
    run(engine, athlete, "2026-11-20", on_a_line(4.0, 200.0, seconds))

    found = run_proposal(api)

    assert (found["verdict"], found["no_fit"], found["why"]) == ("no_fit", no_fit, why)
    assert (found["pace_s_per_km"], found["in_force_s_per_km"], found["difference"]) == (
        None,
        256,
        None,
    )
    # The efforts there are, though no fit stands on them.
    assert [one["duration_seconds"] for one in found["efforts"]] == list(seconds)


def test_a_faster_pace_can_be_taken_as_ours_and_is_then_in_line(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    confirm_pace(api, "4:16", valid_from="2026-11-01")
    run(engine, athlete, "2026-11-20", on_a_line(4.0, 200.0))

    after = confirm_pace(api, "4:10", source="estimated")

    assert of(after, "threshold_pace", "run")["in_force"] == {
        "value": 250.0,
        "valid_from": TODAY,
        "source": "estimated",
        "confirmed_at": "2026-12-01T15:00:00Z",
    }
    found = run_proposal(api)
    assert (found["verdict"], found["in_force_s_per_km"], found["difference"]) == (
        "in_line",
        250,
        0.0,
    )


def test_a_candidate_pace_can_be_taken_as_ours(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    run(engine, athlete, "2026-11-20", on_a_line(4.0, 200.0))

    after = confirm_pace(api, "4:10", source="estimated")

    assert of(after, "threshold_pace", "run")["in_force"]["source"] == "estimated"


NOT_OUR_PACE = "That is not a pace your runs propose now. Look at what your runs show again"


@pytest.mark.parametrize(
    ("in_force", "taken"),
    [
        # In line (255 against 250) and slower (245): never ours to take.
        ("4:15", "4:10"),
        ("4:05", "4:10"),
        # Faster, but not the pace proposed.
        ("4:16", "4:11"),
        # No pace in force and no runs: no fit.
        (None, "4:10"),
    ],
)
def test_a_pace_that_is_not_a_proposal_of_the_runs_cannot_be_taken_as_ours(
    api: TestClient, engine: Engine, athlete: Athlete, in_force: str | None, taken: str
) -> None:
    if in_force is not None:
        confirm_pace(api, in_force, valid_from="2026-11-01")
        run(engine, athlete, "2026-11-20", on_a_line(4.0, 200.0))
    before = rows(engine)

    assert refusal(api, sport="run", kind="threshold_pace", pace=taken, source="estimated") == (
        409,
        NOT_OUR_PACE,
    )
    assert rows(engine) == before


# --- the swim's CSS from laps (step A4 of stage 5) -----------------------------------------

NOT_OUR_CSS = "That is not a CSS your swims propose now. Look at what your swims show again"


def swim(
    engine: Engine,
    athlete: Athlete,
    day: str,
    laps: Sequence[tuple[str, float | None, float | None]],
    **values: Any,
) -> uuid.UUID:
    """A pool swim of 25 m on `day` that counts, its laps read, with `laps` as (kind,
    distance in metres, moving seconds) in its order. `values` sets any other column."""
    when = date.fromisoformat(day)
    with Session(engine) as session, session.begin():
        activity = Activity(
            athlete_id=athlete.id,
            intervals_id=f"i{next(NUMBERS)}",
            sport="swim",
            start_time=datetime(when.year, when.month, when.day, 7, 0, tzinfo=UTC),
            local_date=when,
            raw={},
            **({"type": "Swim", "pool_length_m": 25.0, "laps_fetched_at": NOW} | values),
        )
        session.add(activity)
        session.flush()
        for position, (kind, distance, moving) in enumerate(laps):
            session.add(
                ActivityLap(
                    activity_id=activity.id,
                    position=position,
                    kind=kind,
                    distance_m=distance,
                    moving_seconds=moving,
                    elapsed_seconds=moving,
                )
            )
        return activity.id


# A 400 m in 360 s and a 200 m in 171 s, with their rests: (360 - 171) / 2 = 94.5 s per
# 100 m. The 200's pace 85.5 is 5% faster than the 400's 90, within 2% and 12%.
TEST_SET = [("work", 400.0, 360.0), ("recovery", None, 30.0), ("work", 200.0, 171.0)]


def swim_proposal(api: TestClient) -> dict[str, Any]:
    response = api.get(PROPOSALS)
    assert response.status_code == 200, response.text
    (found,) = [one for one in response.json()["proposals"] if one["kind"] == "css"]
    assert found["sport"] == "swim"
    result: dict[str, Any] = found
    return result


def confirm_css(api: TestClient, pace: str, **said: Any) -> dict[str, Any]:
    return confirm(api, sport="swim", kind="css", pace=pace, **said)


def test_with_no_pool_swims_there_is_no_css_and_the_answer_says_why(
    api: TestClient, athlete: Athlete
) -> None:
    assert swim_proposal(api) == {
        "sport": "swim",
        "kind": "css",
        "verdict": "no_fit",
        "css_s_per_100m": None,
        "in_force_s_per_100m": None,
        "difference": None,
        "margin": 0.02,
        "first_day": FIRST_DAY,
        "last_day": TODAY,
        "swims": 0,
        "waiting": 0,
        "laps": [],
        "no_fit": "no_400",
        "why": "No pool swim of the last 90 days has a lap of exactly 400 m, so there is no CSS"
        " to propose",
        "assumes": css_laps.ASSUMES,
    }


def test_with_no_css_in_force_the_swims_css_is_a_candidate(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    swim(engine, athlete, "2026-11-20", TEST_SET)

    found = swim_proposal(api)

    assert found == {
        "sport": "swim",
        "kind": "css",
        "verdict": "candidate",
        "css_s_per_100m": 94.5,
        "in_force_s_per_100m": None,
        "difference": None,
        "margin": 0.02,
        "first_day": FIRST_DAY,
        "last_day": TODAY,
        "swims": 1,
        "waiting": 0,
        "laps": [
            {"distance_m": 400, "moving_seconds": 360, "day": "2026-11-20"},
            {"distance_m": 200, "moving_seconds": 171, "day": "2026-11-20"},
        ],
        "no_fit": None,
        "why": None,
        "assumes": css_laps.ASSUMES,
    }


def test_the_laps_are_the_fastest_work_laps_of_the_pool_swims_that_count_of_the_90_days(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # The two laps, in two swims, the moving times rounded to whole seconds: 359.6 is
    # 360 and 170.5 is 171.
    swim(engine, athlete, "2026-11-10", [("work", 400.0, 359.6), ("work", 200.0, 180.0)])
    swim(engine, athlete, "2026-11-20", [("work", 200.0, 170.5), ("work", 100.0, 70.0)])
    # Faster, never read: a rest, a lap not a whole number of the pool's lengths, a swim
    # gone from Intervals.icu, a copy set aside, a swim before the period, an open-water
    # swim and a pool swim with no pool length.
    swim(engine, athlete, "2026-11-21", [("recovery", 400.0, 300.0)])
    swim(engine, athlete, "2026-11-21", [("work", 400.0, 300.0)], pool_length_m=33.0)
    swim(engine, athlete, "2026-11-22", [("work", 400.0, 300.0)], deleted_at=NOW)
    swim(engine, athlete, "2026-11-22", [("work", 400.0, 300.0)], is_canonical=False)
    swim(engine, athlete, "2026-09-02", [("work", 400.0, 300.0)])
    swim(engine, athlete, "2026-11-23", [("work", 400.0, 300.0)], type="OpenWaterSwim")
    swim(engine, athlete, "2026-11-23", [("work", 200.0, 140.0)], pool_length_m=None)
    # A pool swim whose laps wait, and one Intervals.icu refused them for.
    swim(engine, athlete, "2026-11-24", [], laps_fetched_at=None)
    swim(engine, athlete, "2026-11-25", [], laps_fetched_at=None, laps_error="HTTP 404")

    found = swim_proposal(api)

    # Read: the two, the rest's swim, the 33 m pool's, the one with no pool length.
    assert (found["swims"], found["waiting"]) == (5, 1)
    assert found["laps"] == [
        {"distance_m": 400, "moving_seconds": 360, "day": "2026-11-10"},
        {"distance_m": 200, "moving_seconds": 171, "day": "2026-11-20"},
    ]
    assert (found["verdict"], found["css_s_per_100m"]) == ("candidate", 94.5)


@pytest.mark.parametrize(
    ("in_force", "verdict"),
    [
        # 94.5 against 97: in half seconds 100 x 5 = 500 > 2 x 194 = 388: faster.
        ("1:37", "faster"),
        # 94.5 against 96: 100 x 3 = 300 <= 2 x 192 = 384: in line.
        ("1:36", "in_line"),
        # 94.5 against 92: 100 x 5 = 500 > 2 x 184 = 368: slower.
        ("1:32", "slower"),
    ],
)
def test_the_swims_css_is_held_against_the_css_in_force(
    api: TestClient, engine: Engine, athlete: Athlete, in_force: str, verdict: str
) -> None:
    confirm_css(api, in_force, valid_from="2026-11-01")
    swim(engine, athlete, "2026-11-20", TEST_SET)

    found = swim_proposal(api)

    seconds = 60 * int(in_force[0]) + int(in_force[2:])
    assert (found["verdict"], found["css_s_per_100m"], found["in_force_s_per_100m"]) == (
        verdict,
        94.5,
        seconds,
    )
    assert found["difference"] == (94.5 - seconds) / seconds


@pytest.mark.parametrize(
    ("laps", "no_fit"),
    [
        ([("work", 400.0, 360.0)], "no_200"),
        # 178 / 2 = 89 against 90: 1.1% faster.
        ([("work", 400.0, 360.0), ("work", 200.0, 178.0)], "too_alike"),
        # 150 / 2 = 75 against 90: 16.7% faster.
        ([("work", 400.0, 360.0), ("work", 200.0, 150.0)], "too_far_apart"),
    ],
)
def test_with_no_css_the_answer_says_why_in_a_fixed_sentence(
    api: TestClient,
    engine: Engine,
    athlete: Athlete,
    laps: Sequence[tuple[str, float | None, float | None]],
    no_fit: css_laps.NoFit,
) -> None:
    confirm_css(api, "1:40", valid_from="2026-11-01")
    swim(engine, athlete, "2026-11-20", laps)

    found = swim_proposal(api)

    assert (found["verdict"], found["no_fit"], found["why"]) == (
        "no_fit",
        no_fit,
        css_laps.NO_FIT_SENTENCES[no_fit],
    )
    assert (found["css_s_per_100m"], found["in_force_s_per_100m"], found["difference"]) == (
        None,
        100.0,
        None,
    )
    # The laps there are, though no CSS stands on them.
    assert [one["distance_m"] for one in found["laps"]] == [int(d or 0) for _, d, _ in laps]


def test_a_faster_css_can_be_taken_as_ours_and_is_then_in_line(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    confirm_css(api, "1:40", valid_from="2026-11-01")
    swim(engine, athlete, "2026-11-20", TEST_SET)

    after = confirm_css(api, "1:34.5", source="estimated")

    assert of(after, "css", "swim")["in_force"] == {
        "value": 94.5,
        "valid_from": TODAY,
        "source": "estimated",
        "confirmed_at": "2026-12-01T15:00:00Z",
    }
    found = swim_proposal(api)
    assert (found["verdict"], found["in_force_s_per_100m"], found["difference"]) == (
        "in_line",
        94.5,
        0.0,
    )


def test_a_candidate_css_can_be_taken_as_ours(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    swim(engine, athlete, "2026-11-20", TEST_SET)

    after = confirm_css(api, "1:34.5", source="estimated")

    assert of(after, "css", "swim")["in_force"]["source"] == "estimated"


@pytest.mark.parametrize(
    ("in_force", "taken"),
    [
        # In line (96 against 94.5) and slower (92): never ours to take.
        ("1:36", "1:34.5"),
        ("1:32", "1:34.5"),
        # Faster, but not the CSS proposed.
        ("1:40", "1:34"),
        # No CSS in force and no swims: no CSS.
        (None, "1:34.5"),
    ],
)
def test_a_css_that_is_not_a_proposal_of_the_swims_cannot_be_taken_as_ours(
    api: TestClient, engine: Engine, athlete: Athlete, in_force: str | None, taken: str
) -> None:
    if in_force is not None:
        confirm_css(api, in_force, valid_from="2026-11-01")
        swim(engine, athlete, "2026-11-20", TEST_SET)
    before = rows(engine)

    assert refusal(api, sport="swim", kind="css", pace=taken, source="estimated") == (
        409,
        NOT_OUR_CSS,
    )
    assert rows(engine) == before
