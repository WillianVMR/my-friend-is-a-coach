"""The benchmark rides done, as Statistics compares them: `GET /stats/benchmarks` (spec 4.3,
16; step B3). What is worked out is tested by hand in `tests/adaptation/test_benchmarks.py`;
here is what is read and answered, and that the page of the ride says the same. Every ride,
series and plan is made up.

It is noon on Tuesday 1 December 2026 in Sao Paulo, three hours behind UTC. The series runs
from Monday 5 October on an FTP of 250 W, so its steady part is at 175 W.
"""

import itertools
import math
import uuid
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.db.models import (
    Activity,
    ActivityCheckIn,
    ActivityConditions,
    ActivityFlag,
    ActivityStream,
    BenchmarkSeries,
)
from app.ingestion.encoding import encode_samples
from app.methodology.benchmark_rides import shipped
from app.planner.model import PlannedSession, Snapshot
from app.planner.sessions import benchmark_session
from tests.accounts import TwoAccounts
from tests.api.made_up_plans import Made, edited, ftp_step, store_plan, store_planned
from tests.api.unbound import unbind
from tests.chat.tools.world import every_row
from tests.planner import reference

pytestmark = pytest.mark.db

BENCHMARKS = "/api/v1/stats/benchmarks"
NOW = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
STARTED = date(2026, 10, 5)
SATURDAY = date(2026, 11, 14)
NAMED = {"id": "benchmark_ride", "name": "Benchmark ride"}
NOTHING = {"benchmark": NAMED, "held_within_percent": 3, "series": [], "no_series": []}

NOT_ON_THE_TRAINER = "This benchmark was not ridden on the trainer, so it is not on the line."
CUT_SHORT = "The steady part of this benchmark was cut short, so it is not on the line."
OTHER_WATTS = "This benchmark was not ridden at the watts of its series, so it is not on the line."
NO_SERIES = "This benchmark belongs to no series, so it is on no line."

_numbers = itertools.count(700001)


@pytest.fixture(autouse=True)
def at_noon(two: TwoAccounts) -> None:
    two.app.state.clock = lambda: NOW


def ride(
    watts: float = 175.0, second_bpm: float = 137.0, seconds: int = 4500
) -> dict[str, Sequence[float]]:
    """The benchmark as ridden, one sample a second: its hour at 130 bpm, then at
    `second_bpm`, between a warm-up of 600 s and a cool-down of 300 s."""
    channels = {
        "time": [float(one) for one in range(4500)],
        "power": [140.0] * 600 + [watts] * 3600 + [125.0] * 300,
        "heart_rate": [110.0] * 600 + [130.0] * 1800 + [second_bpm] * 1800 + [120.0] * 300,
    }
    return {name: samples[:seconds] for name, samples in channels.items()}


def a_series(
    engine: Engine,
    athlete_id: uuid.UUID,
    started_on: date = STARTED,
    ended_on: date | None = None,
    ftp: int = 250,
    steady_w: int = 175,
) -> str:
    with Session(engine) as session, session.begin():
        row = BenchmarkSeries(
            athlete_id=athlete_id,
            benchmark_id=shipped().ride.id,
            ftp=ftp,
            steady_w=steady_w,
            ride_sha256=shipped().ride_sha256,
            started_on=started_on,
            ended_on=ended_on,
        )
        session.add(row)
        session.flush()
        return str(row.id)


def benchmark_on(day: date, ftp: int) -> PlannedSession:
    snapshot = Snapshot(ftp=ftp, lthr=160)
    return benchmark_session(shipped().ride, snapshot, day=day, start=time(6, 0))


def planned(engine: Engine, athlete_id: uuid.UUID, day: date = SATURDAY, ftp: int = 250) -> str:
    """The benchmark in a generated week of its own, at 06:00."""
    monday = day - timedelta(days=day.weekday())
    (made,) = store_planned(
        engine,
        athlete_id,
        monday,
        [benchmark_on(day, ftp)],
        reference.polarized(),
        made_at=datetime.combine(monday, time(12), tzinfo=UTC) - timedelta(days=5),
    )
    return str(made)


def another_week(engine: Engine, athlete_id: uuid.UUID) -> None:
    """The week of `SATURDAY` made again, newest, with an easy ride there of no benchmark."""
    easy = Made(SATURDAY, time(6), "Easy", 50.0, ftp_step("work", 4500, (0.6, 0.7), (150, 175)))
    store_plan(engine, athlete_id, date(2026, 11, 9), [easy], made_at=NOW)


def ridden(
    engine: Engine,
    athlete_id: uuid.UUID,
    day: date = SATURDAY,
    channels: Mapping[str, Sequence[float]] | None = None,
    flags: Sequence[tuple[str, float, float]] = (),
    **values: Any,
) -> str:
    """A ride on the trainer of 75 minutes from 06:05, its recording fetched."""
    values = {
        "sport": "bike",
        "type": "VirtualRide",
        "indoor": True,
        "measured_power": True,
        "streams_fetched_at": NOW,
        "moving_seconds": 4500,
        "elapsed_seconds": 4500,
        **values,
    }
    with Session(engine) as session, session.begin():
        activity = Activity(
            athlete_id=athlete_id,
            intervals_id=f"i{next(_numbers)}",
            start_time=datetime.combine(day, time(9, 5), tzinfo=UTC),
            local_date=day,
            raw={},
            **values,
        )
        session.add(activity)
        session.flush()
        for name, samples in (ride() if channels is None else channels).items():
            session.add(
                ActivityStream(
                    activity_id=activity.id,
                    channel=name,
                    sample_count=len(samples),
                    data=encode_samples(samples),
                )
            )
        for kind, start, end in flags:
            session.add(
                ActivityFlag(
                    activity_id=activity.id, kind=kind, start_seconds=start, end_seconds=end
                )
            )
        return str(activity.id)


def read(client: TestClient, headers: dict[str, str] | None = None) -> dict[str, Any]:
    response = client.get(BENCHMARKS, headers=headers)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def steady(client: TestClient, activity_id: str) -> dict[str, Any]:
    response = client.get(f"/api/v1/activities/{activity_id}/steady")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def the_point(two: TwoAccounts, **values: Any) -> dict[str, Any]:
    """The one point of the series, of a benchmark planned and ridden with `values`."""
    a_series(two.engine, two.owner_id)
    planned(two.engine, two.owner_id)
    ridden(two.engine, two.owner_id, **values)
    body = read(two.owner)
    assert body["no_series"] == []
    (series,) = body["series"]
    (point,) = series["points"]
    found: dict[str, Any] = point
    return found


# --- asking ---------------------------------------------------------------------------------------


def test_it_needs_a_login(two: TwoAccounts) -> None:
    assert TestClient(two.app).get(BENCHMARKS).status_code == 401


def test_with_no_athlete_and_with_nothing_started(two: TwoAccounts) -> None:
    assert read(two.owner) == NOTHING
    unbind(two)
    assert read(two.second) == NOTHING


def test_another_athletes_benchmarks_are_not_in_the_answer(two: TwoAccounts) -> None:
    mine, theirs = (a_series(two.engine, who) for who in (two.owner_id, two.second_id))
    session_id = planned(two.engine, two.second_id)
    activity_id = ridden(two.engine, two.second_id)

    (series,) = read(two.owner)["series"]
    assert (series["id"], series["points"]) == (mine, [])
    (series,) = read(two.second)["series"]
    (point,) = series["points"]
    assert (series["id"], point["session_id"], point["activity_id"]) == (
        theirs,
        session_id,
        activity_id,
    )


def test_the_read_writes_nothing(two: TwoAccounts) -> None:
    the_point(two)
    before = every_row(two.engine)
    assert before["benchmark_series"]
    assert before["activity_stream"]

    assert read(two.owner)["series"][0]["points"]

    assert every_row(two.engine) == before


# --- the answer -----------------------------------------------------------------------------------


def test_a_benchmark_on_the_line_of_its_series(two: TwoAccounts) -> None:
    """130 then 137 bpm at 175 W: 133.5 bpm, a half going up, and 1 - 130/137 = 5.11%."""
    series_id = a_series(two.engine, two.owner_id)
    session_id = planned(two.engine, two.owner_id)
    activity_id = ridden(two.engine, two.owner_id, average_temp=19.4)
    with Session(two.engine) as session, session.begin():
        session.add(ActivityCheckIn(activity_id=uuid.UUID(activity_id), effort=4, answered_at=NOW))

    response = two.owner.get(BENCHMARKS)

    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "benchmark": NAMED,
        "held_within_percent": 3,
        "series": [
            {
                "id": series_id,
                "started_on": "2026-10-05",
                "ended_on": None,
                "ftp_w": 250,
                "steady_w": 175,
                "points": [
                    {
                        "activity_id": activity_id,
                        "session_id": session_id,
                        "ridden_on": "2026-11-14",
                        "on_the_line": True,
                        "steady_heart_rate_bpm": 134,
                        "steady_decoupling_percent": 5.1,
                        "held_w": 175,
                        "left_off": None,
                        "temperature_c": 19,
                        "effort_given": 4,
                    }
                ],
            }
        ],
        "no_series": [],
    }


def test_the_series_are_newest_first_and_their_benchmarks_oldest_first(two: TwoAccounts) -> None:
    engine, who = two.engine, two.owner_id
    earlier = a_series(engine, who, date(2026, 6, 1), STARTED, ftp=240, steady_w=168)
    now = a_series(engine, who)
    for day, ftp, watts in (
        (date(2026, 11, 14), 250, 175.0),
        (date(2026, 10, 10), 250, 175.0),
        (date(2026, 6, 13), 240, 168.0),
        # Before every series.
        (date(2026, 5, 16), 240, 168.0),
    ):
        planned(engine, who, day, ftp)
        ridden(engine, who, day, ride(watts))

    body = read(two.owner)

    assert [
        (one["id"], one["ended_on"], [point["ridden_on"] for point in one["points"]])
        for one in body["series"]
    ] == [
        (now, None, ["2026-10-10", "2026-11-14"]),
        (earlier, "2026-10-05", ["2026-06-13"]),
    ]
    assert all(point["on_the_line"] for one in body["series"] for point in one["points"])
    (alone,) = body["no_series"]
    # Its numbers are true of the ride all the same.
    assert (alone["ridden_on"], alone["on_the_line"], alone["left_off"], alone["held_w"]) == (
        "2026-05-16",
        False,
        NO_SERIES,
        168,
    )


def test_a_temperature_typed_and_no_effort_rated(two: TwoAccounts) -> None:
    a_series(two.engine, two.owner_id)
    planned(two.engine, two.owner_id)
    activity_id = uuid.UUID(ridden(two.engine, two.owner_id, average_temp=19.4))
    with Session(two.engine) as session, session.begin():
        session.add(ActivityConditions(activity_id=activity_id, temperature_c=24, said_at=NOW))
        # What was taken alone is no answer.
        session.add(ActivityCheckIn(activity_id=activity_id, carbs_g=60, answered_at=NOW))

    (point,) = read(two.owner)["series"][0]["points"]

    assert (point["temperature_c"], point["effort_given"]) == (24, None)


# --- which are listed -----------------------------------------------------------------------------


def test_only_a_benchmark_planned_and_done_is_listed(two: TwoAccounts) -> None:
    engine, who = two.engine, two.owner_id
    a_series(engine, who)
    # Planned and not ridden, planned and still to come, ridden with no plan.
    planned(engine, who, date(2026, 10, 17))
    planned(engine, who, date(2026, 12, 5))
    ridden(engine, who, date(2026, 11, 28))
    # Skipped, and one the newest plan of its week does not hold.
    skipped = planned(engine, who, date(2026, 11, 7))
    edited(engine, skipped, status="skipped")
    ridden(engine, who, date(2026, 11, 7))
    planned(engine, who, SATURDAY)
    another_week(engine, who)
    ridden(engine, who, SATURDAY)

    body = read(two.owner)

    assert (body["series"][0]["points"], body["no_series"]) == ([], [])


def test_the_activity_is_the_one_the_sessions_page_names(two: TwoAccounts) -> None:
    """Ridden the day after: the matching's own pair."""
    a_series(two.engine, two.owner_id)
    session_id = planned(two.engine, two.owner_id)
    activity_id = ridden(two.engine, two.owner_id, date(2026, 11, 15))

    (point,) = read(two.owner)["series"][0]["points"]

    page = two.owner.get(f"/api/v1/plan/sessions/{session_id}").json()
    assert point["activity_id"] == activity_id == page["done"]["activity_id"]
    assert point["ridden_on"] == "2026-11-15"


# --- left off the line ----------------------------------------------------------------------------

A_GAP = [("gap", 1000.0, 1020.0)]


@pytest.mark.parametrize(
    ("values", "said"),
    [
        # What the next one says holds of each too, wherever it can.
        ({"indoor": False, "measured_power": False}, NOT_ON_THE_TRAINER),
        ({"indoor": None}, NOT_ON_THE_TRAINER),
        (
            {"measured_power": False, "streams_error": "a made-up refusal"},
            "This ride has no measured power, so its steady work is not measured.",
        ),
        (
            {"streams_error": "a made-up refusal", "streams_fetched_at": None},
            "Intervals.icu did not give this activity's recording.",
        ),
        (
            {"streams_fetched_at": None, "channels": {}},
            "The activity's recording is not fetched yet.",
        ),
        ({"channels": {}}, "This activity has no recording."),
        (
            {"channels": {**ride(seconds=3000), "heart_rate": [math.nan] * 3000}},
            "This ride has no heart rate, so its steady work is not measured.",
        ),
        ({"channels": ride(seconds=3599), "flags": A_GAP}, CUT_SHORT),
        (
            {"channels": ride(watts=200.0), "flags": A_GAP},
            "Too much of this ride's recording is missing or flagged to measure its steady work.",
        ),
        (
            {
                "channels": {
                    **ride(),
                    "power": [140.0] * 600 + [190.0] * 1800 + [220.0] * 1800 + [125.0] * 300,
                }
            },
            "The power of this ride was not steady enough to measure.",
        ),
    ],
)
def test_one_that_could_not_be_measured_has_no_numbers(
    two: TwoAccounts, values: dict[str, Any], said: str
) -> None:
    point = the_point(two, **values)

    assert (point["on_the_line"], point["left_off"]) == (False, said)
    assert (
        point["steady_heart_rate_bpm"],
        point["steady_decoupling_percent"],
        point["held_w"],
    ) == (None, None, None)


def test_one_ridden_at_other_watts_keeps_its_numbers(two: TwoAccounts) -> None:
    """180.4 W is 3.1% above 175, though it is said as 180. 1 - 130/126 = -3.17%."""
    point = the_point(two, channels=ride(watts=180.4, second_bpm=126.0))

    assert (point["on_the_line"], point["left_off"]) == (False, OTHER_WATTS)
    assert (
        point["steady_heart_rate_bpm"],
        point["steady_decoupling_percent"],
        point["held_w"],
    ) == (128, -3.2, 180)


def test_no_series_is_said_before_anything_else(two: TwoAccounts) -> None:
    planned(two.engine, two.owner_id)
    ridden(two.engine, two.owner_id, indoor=False)

    body = read(two.owner)

    assert body["series"] == []
    (point,) = body["no_series"]
    assert (point["left_off"], point["held_w"]) == (NO_SERIES, None)


@pytest.mark.parametrize(
    ("language", "said"),
    [
        (
            "pt",
            "Este pedal de referência não foi feito nos watts da série dele, por isso não está"
            " na linha.",
        ),
        (
            "es",
            "Esta sesión de referencia en bici no se hizo a los vatios de su serie, por eso no"
            " está en la línea.",
        ),
    ],
)
def test_the_sentence_in_the_language_asked_for(two: TwoAccounts, language: str, said: str) -> None:
    the_point(two, channels=ride(watts=200.0))

    (point,) = read(two.owner, {"Accept-Language": language})["series"][0]["points"]

    assert point["left_off"] == said


# --- the page of the ride -------------------------------------------------------------------------

# The same recording as any other ride: from the 600th second to the end, 3,900 s in halves of
# 1,950. First 175 W and (1,800 x 130 + 150 x 137) / 1,950 = 130.5 bpm; second (1,650 x 175
# + 300 x 125) / 1,950 = 167.3 W and (1,650 x 137 + 300 x 120) / 1,950 = 134.4 bpm: 7.1%.
AS_ANY_OTHER = {
    "state": "measured",
    "sentence": None,
    "decoupling_percent": 7.1,
    "direction": "fell",
    "change_percent": 7.1,
    "starts_seconds": 600,
    "ends_seconds": 4500,
    "first": {"power_watts": 175, "heart_rate_bpm": 131},
    "second": {"power_watts": 167, "heart_rate_bpm": 134},
}


def test_the_page_of_the_ride_says_the_decoupling_of_the_point(two: TwoAccounts) -> None:
    point = the_point(two)

    assert point["steady_decoupling_percent"] == 5.1
    assert steady(two.owner, point["activity_id"]) == {
        "state": "measured",
        "sentence": None,
        "decoupling_percent": 5.1,
        "direction": "fell",
        "change_percent": 5.1,
        "starts_seconds": 600,
        "ends_seconds": 4200,
        "first": {"power_watts": 175, "heart_rate_bpm": 130},
        "second": {"power_watts": 175, "heart_rate_bpm": 137},
    }


def test_the_page_says_why_the_hour_is_not_measured_as_the_point_does(two: TwoAccounts) -> None:
    point = the_point(two, flags=A_GAP)

    said = steady(two.owner, point["activity_id"])

    assert (said["state"], said["sentence"]) == ("not_measured", point["left_off"])


def test_a_ride_that_carried_out_no_benchmark_is_answered_as_before(two: TwoAccounts) -> None:
    """One with no planned session, and one that carried out another easy ride."""
    engine, who = two.engine, two.owner_id
    a_series(engine, who)
    alone = ridden(engine, who, date(2026, 11, 28))
    another_week(engine, who)
    another = ridden(engine, who, SATURDAY)
    detail = two.owner.get(f"/api/v1/activities/{another}").json()
    assert detail["planned"]["session_title"] == "Easy"

    assert steady(two.owner, alone) == AS_ANY_OTHER
    assert steady(two.owner, another) == AS_ANY_OTHER


def test_a_benchmark_whose_hour_is_not_whole_is_answered_as_before(two: TwoAccounts) -> None:
    """3,599 s: from the 600th on, 2,999 are enough for any other ride."""
    short = ride(seconds=3599)
    point = the_point(two, channels=short)
    alone = ridden(two.engine, two.owner_id, date(2026, 11, 28), short)

    said = steady(two.owner, point["activity_id"])

    assert point["left_off"] == CUT_SHORT
    assert (said["state"], said["ends_seconds"]) == ("measured", 3599)
    assert said == steady(two.owner, alone)
