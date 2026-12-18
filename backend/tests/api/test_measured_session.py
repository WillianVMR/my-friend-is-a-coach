"""A key session's work measured on the page of a planned session (spec 13.1; step 3 of stage
4): `work`, `work_unmeasured`, `ceiling` and `ceiling_unchecked` inside `done`, from
`app.api.matched`.

Every session and recording is made up. The athlete lives in São Paulo, three hours behind
UTC, and it is noon on Tuesday 1 December 2026 there. Each test stores one session on
Tuesday 24 November at 17:00 and one activity of its sport that day at 20:00 UTC, 17:00 on
the athlete's clock, which carries it out. The recordings are sampled once a second, and
every expected number is worked out by hand from the rules of `app.adaptation.measured`.
"""

import uuid
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime, time
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event, select
from sqlalchemy.orm import Session

from app.chat.tools.planned_session import GET_PLANNED_SESSION
from app.db.models import Activity, ActivityStream, Athlete
from app.ingestion.encoding import encode_samples
from app.main import create_app
from app.planner.model import Item, PlannedHrCeiling, PlannedStep, StepKind
from tests.api.made_up_plans import Made, edited, ftp_step, lthr_step, repeat, store_plan
from tests.api.test_matched import (
    CALENDAR,
    MON,
    NOW,
    THRESHOLDS,
    as_the_coach,
    coach_done,
    day,
    one_step,
)
from tests.conftest import TEST_PASSWORD, make_settings

pytestmark = pytest.mark.db

NAN = float("nan")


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
        athlete = Athlete(
            name="Made-up Athlete", intervals_athlete_id="i0001", timezone="America/Sao_Paulo"
        )
        session.add(athlete)
    return athlete


def work(seconds: int, ceiling: int | None = None, *, no_beats: bool = False) -> PlannedStep:
    """A work step against FTP 250: 0.8 to 0.88 is 200 to 220 W; its ceiling in beats, or
    one with no beats (the plan held no LTHR)."""
    return PlannedStep(
        kind="work",
        seconds=seconds,
        anchor="ftp",
        range=(0.8, 0.88),
        power_equivalent=None,
        resolved=(200, 220),
        hr_ceiling=PlannedHrCeiling(below_lthr=5, beats=None if no_beats else ceiling)
        if ceiling is not None or no_beats
        else None,
    )


def easy(kind: StepKind, seconds: int) -> PlannedStep:
    return ftp_step(kind, seconds, (0.4, 0.6), (100, 150))


def pace_work(seconds: int) -> PlannedStep:
    """Against a threshold pace of 270 s/km: 0.8 to 0.9 of its speed is 300 to 338 s/km."""
    return PlannedStep(
        kind="work",
        seconds=seconds,
        anchor="threshold_pace",
        range=(0.8, 0.9),
        power_equivalent=None,
        resolved=(300, 338),
    )


_TYPES = {"bike": "VirtualRide", "run": "Run", "swim": "Swim"}
_ENVIRONMENTS = {"bike": "trainer", "run": "outdoor", "swim": "pool"}


def stored(
    engine: Engine,
    athlete: Athlete,
    *steps: Item,
    sport: str = "bike",
    key: bool = True,
    channels: Mapping[str, Sequence[float]] | None = None,
    fetched: bool = True,
    measured_power: bool | None = True,
    paired: bool = True,
    indoor: bool | None = None,
) -> uuid.UUID:
    """The session of Tuesday and, when `paired`, its activity with `channels` stored (a
    time channel of one sample a second as long as the first channel given)."""
    (session_id,) = store_plan(
        engine,
        athlete.id,
        MON,
        [
            Made(
                day(1),
                time(17, 0),
                "Made-up session",
                60.0,
                *steps,
                reason="key" if key else "fill",
                sport=sport,
                environment=_ENVIRONMENTS[sport],
                snapshot=THRESHOLDS,
            )
        ],
        made_at=datetime(2026, 11, 20, 12, 0, tzinfo=UTC),
    )
    if not paired:
        return session_id
    with Session(engine) as session, session.begin():
        activity = Activity(
            athlete_id=athlete.id,
            intervals_id="i900001",
            sport=sport,
            type=_TYPES[sport],
            start_time=datetime(2026, 11, 24, 20, 0, tzinfo=UTC),
            local_date=day(1),
            moving_seconds=3600,
            intervals_load=60,
            measured_power=measured_power,
            indoor=indoor,
            streams_fetched_at=NOW if fetched else None,
            raw={},
        )
        session.add(activity)
        session.flush()
        given = dict(channels or {})
        if given:
            length = len(next(iter(given.values())))
            given = {"time": [float(one) for one in range(length)], **given}
        for name, samples in given.items():
            session.add(
                ActivityStream(
                    activity_id=activity.id,
                    channel=name,
                    sample_count=len(samples),
                    data=encode_samples(samples),
                )
            )
    return session_id


def done_of(api: TestClient, session_id: uuid.UUID) -> dict[str, Any]:
    answer = api.get(f"/api/v1/plan/sessions/{session_id}")
    assert answer.status_code == 200, answer.text
    done: dict[str, Any] = answer.json()["done"]
    return done


def measured_of(done: dict[str, Any]) -> tuple[Any, Any, Any, Any]:
    return done["work"], done["work_unmeasured"], done["ceiling"], done["ceiling_unchecked"]


# A key ride of 3 x 20 s of work at 200 to 220 W after a warm-up of 2 s, 3 s easy after each.
THREE_BY_TWENTY = (easy("warmup", 2), repeat(3, work(20), easy("recovery", 3)))


def three_by_twenty_ridden() -> list[float]:
    """The first repeat at 210 W, the second at 300, the third at 150: 71 s."""
    return (
        [100.0] * 2
        + [210.0] * 20
        + [100.0] * 3
        + [300.0] * 20
        + [100.0] * 3
        + [150.0] * 20
        + [100.0] * 3
    )


# --- work -----------------------------------------------------------------------------------------


def test_a_ride_by_power(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    """Each window lies on its repeat: 20 s in range, 20 above, 20 below; 20 / 60 =
    0.333333."""
    session_id = stored(
        engine, athlete, *THREE_BY_TWENTY, channels={"power": three_by_twenty_ridden()}
    )
    done = done_of(api, session_id)
    assert measured_of(done) == (
        {
            "channel": "power",
            "seconds": 60,
            "found": 60,
            "in_range": 20,
            "below": 20,
            "above": 20,
            "rest": 0,
            "in_share": 0.333333,
            "pace_read": None,
        },
        None,
        None,
        None,
    )
    # The fields of step 2 are still there, as they were.
    assert (done["kind"], done["seconds"]) == ("exceeded", 3600)


def test_a_run_by_pace_cut_short(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    """2 x 10 s at 300 to 338 s/km on 14 s of recording: 2 s at 2.5 m/s, 10 at 3.2, 2 at
    2.5. One window fits, best at 2 (sum 32.0 against 30.6 at 0 and 4); the second is left
    out. 1000 / 3.2 = 312.5 -> 313, in range: 10 of 20, 10 not done; 0.5."""
    session_id = stored(
        engine,
        athlete,
        repeat(2, pace_work(10)),
        sport="run",
        channels={"speed": [2.5] * 2 + [3.2] * 10 + [2.5] * 2},
        measured_power=None,
    )
    assert measured_of(done_of(api, session_id)) == (
        {
            "channel": "pace",
            "seconds": 20,
            "found": 10,
            "in_range": 10,
            "below": 0,
            "above": 0,
            "rest": 10,
            "in_share": 0.5,
            # No distance or altitude recorded: read as recorded.
            "pace_read": {"case": "recorded", "sentence": "Read by the pace as recorded."},
        },
        None,
        None,
        None,
    )


# Step A1 of stage 5: 140 s up a steady 2% slope at 2.85 m/s, 399 m. By the curve,
# Cr(0.02) = 155.4 x 0.02^5 - 30.4 x 0.02^4 - 43.3 x 0.02^3 + 46.3 x 0.02^2 + 19.5 x 0.02
# + 3.6 = 4.00817..., a ratio of 1.11338 to the flat. Recorded, 1000 / 2.85 = 350.9 s/km,
# 351: slower than 338, below the range. On the flat, 2.85 x 1.11338 = 3.1731 m/s, 315.2
# s/km, 315: inside 300 to 338.
UPHILL = {
    "speed": [2.85] * 140,
    "distance": [2.85 * second for second in range(140)],
    "altitude": [100.0 + 0.02 * 2.85 * second for second in range(140)],
}


def uphill_work(*, in_range: int, below: int, read: dict[str, str]) -> dict[str, Any]:
    return {
        "channel": "pace",
        "seconds": 100,
        "found": 100,
        "in_range": in_range,
        "below": below,
        "above": 0,
        "rest": 0,
        "in_share": in_range / 100,
        "pace_read": read,
    }


GRADE_ADJUSTED = {
    "case": "grade_adjusted",
    "sentence": "Read by grade-adjusted pace: each second's pace as it would be on the flat.",
}
RECORDED = {"case": "recorded", "sentence": "Read by the pace as recorded."}


def test_a_key_run_uphill_is_inside_its_range_by_grade_adjusted_pace(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    session_id = stored(
        engine, athlete, pace_work(100), sport="run", channels=UPHILL, measured_power=None
    )

    work = measured_of(done_of(api, session_id))[0]

    assert work == uphill_work(in_range=100, below=0, read=GRADE_ADJUSTED)


@pytest.mark.parametrize(
    ("indoor", "channels"),
    [
        pytest.param(True, UPHILL, id="indoors"),
        pytest.param(False, {"speed": UPHILL["speed"]}, id="without altitude or distance"),
        pytest.param(
            False,
            {**UPHILL, "altitude": [NAN] * 140},
            id="an altitude with no sample",
        ),
    ],
)
def test_a_key_run_that_cannot_be_graded_is_read_by_its_recorded_pace(
    api: TestClient,
    engine: Engine,
    athlete: Athlete,
    indoor: bool,
    channels: Mapping[str, Sequence[float]],
) -> None:
    session_id = stored(
        engine,
        athlete,
        pace_work(100),
        sport="run",
        channels=channels,
        measured_power=None,
        indoor=indoor,
    )

    work = measured_of(done_of(api, session_id))[0]

    assert work == uphill_work(in_range=0, below=100, read=RECORDED)


def test_a_session_by_heart_rate(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    """10 s at 150 to 160 bpm on 3 s at 120, 6 at 155 and 4 at 165: the window at 3 sums
    1,590 (against 1,545 at 2), 6 s in range and 4 above; 0.6."""
    session_id = stored(
        engine,
        athlete,
        lthr_step("work", 10, (0.9375, 1.0), (150, 160)),
        channels={"heart_rate": [120.0] * 3 + [155.0] * 6 + [165.0] * 4},
        measured_power=None,
    )
    assert measured_of(done_of(api, session_id)) == (
        {
            "channel": "heart_rate",
            "seconds": 10,
            "found": 10,
            "in_range": 6,
            "below": 0,
            "above": 4,
            "rest": 0,
            "in_share": 0.6,
            "pace_read": None,
        },
        None,
        None,
        None,
    )


# --- work_unmeasured ------------------------------------------------------------------------------


def unmeasured(case: str, sentence: str) -> tuple[None, dict[str, str], None, None]:
    return None, {"case": case, "sentence": sentence}, None, None


def test_a_swims_work_is_not_measured(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    session_id = stored(
        engine,
        athlete,
        one_step("swim", 600),
        sport="swim",
        channels={"speed": [1.0] * 700},
        measured_power=None,
    )
    assert measured_of(done_of(api, session_id)) == unmeasured(
        "swim", "A swim's recording gives no pace by the second."
    )


def test_work_with_two_kinds_of_target(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    session_id = stored(
        engine,
        athlete,
        work(4),
        lthr_step("work", 4, (0.9375, 1.0), (150, 160)),
        channels={"power": [210.0] * 10, "heart_rate": [150.0] * 10},
    )
    assert measured_of(done_of(api, session_id)) == unmeasured(
        "two_anchors", "Work with two kinds of target is not measured."
    )


def test_a_recording_not_fetched(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    session_id = stored(engine, athlete, work(4), fetched=False)
    assert measured_of(done_of(api, session_id)) == unmeasured(
        "not_fetched", "The activity's recording is not fetched yet."
    )


@pytest.mark.parametrize(
    ("measured_power", "channels"),
    [
        # The power is an estimate: not read.
        (False, {"power": [210.0] * 10}),
        (None, {"power": [210.0] * 10}),
        # A meter, and no power recorded.
        (True, {"heart_rate": [150.0] * 10}),
        # Fetched, and no channel at all.
        (True, {}),
    ],
)
def test_no_measured_power(
    api: TestClient,
    engine: Engine,
    athlete: Athlete,
    measured_power: bool | None,
    channels: dict[str, list[float]],
) -> None:
    session_id = stored(engine, athlete, work(4), channels=channels, measured_power=measured_power)
    assert measured_of(done_of(api, session_id)) == unmeasured(
        "no_power", "The activity has no measured power."
    )


def test_no_speed(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    session_id = stored(
        engine,
        athlete,
        pace_work(4),
        sport="run",
        channels={"heart_rate": [150.0] * 10},
        measured_power=None,
    )
    assert measured_of(done_of(api, session_id)) == unmeasured(
        "no_speed", "The activity has no speed recorded."
    )


def test_no_heart_rate(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    session_id = stored(
        engine,
        athlete,
        lthr_step("work", 4, (0.9375, 1.0), (150, 160)),
        channels={"power": [210.0] * 10},
    )
    assert measured_of(done_of(api, session_id)) == unmeasured(
        "no_heart_rate", "The activity has no heart rate recorded."
    )


# --- the ceiling ----------------------------------------------------------------------------------

# 2 x 20 s of work under a ceiling of 155 bpm, 3 s easy between.
UNDER_A_CEILING = (repeat(2, work(20, 155), easy("recovery", 3)),)


def ceiling_ridden(above: int) -> dict[str, list[float]]:
    """210 W on the work and 100 between; the heart rate 150, and 160 for `above` seconds at
    the start of the second repeat."""
    return {
        "power": [210.0] * 20 + [100.0] * 3 + [210.0] * 20,
        "heart_rate": [150.0] * 23 + [160.0] * above + [150.0] * (20 - above),
    }


ALL_IN_RANGE = {
    "channel": "power",
    "seconds": 40,
    "found": 40,
    "in_range": 40,
    "below": 0,
    "above": 0,
    "rest": 0,
    "in_share": 1.0,
    "pace_read": None,
}


def test_the_ceiling_held(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    """2 s above of 40 is 5%: not more, held."""
    session_id = stored(engine, athlete, *UNDER_A_CEILING, channels=ceiling_ridden(2))
    assert measured_of(done_of(api, session_id)) == (
        ALL_IN_RANGE,
        None,
        {"beats": 155, "seconds": 40, "above": 2, "share_above": 0.05, "over": False},
        None,
    )


def test_the_ceiling_over(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    """3 s above of 40 is 7.5%: over."""
    session_id = stored(engine, athlete, *UNDER_A_CEILING, channels=ceiling_ridden(3))
    assert measured_of(done_of(api, session_id)) == (
        ALL_IN_RANGE,
        None,
        {"beats": 155, "seconds": 40, "above": 3, "share_above": 0.075, "over": True},
        None,
    )


def unchecked(case: str, sentence: str) -> dict[str, str]:
    return {"case": case, "sentence": sentence}


def test_a_ceiling_with_no_beats(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    """The work is still measured; the ceiling is not checked."""
    session_id = stored(
        engine,
        athlete,
        repeat(2, work(20, no_beats=True), easy("recovery", 3)),
        channels=ceiling_ridden(3),
    )
    assert measured_of(done_of(api, session_id)) == (
        ALL_IN_RANGE,
        None,
        None,
        unchecked("no_lthr", "The plan held no LTHR, so the ceiling has no beats."),
    )


def test_no_lthr_comes_before_work_not_found(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    session_id = stored(engine, athlete, work(4, no_beats=True), fetched=False)
    done = done_of(api, session_id)
    assert done["ceiling_unchecked"]["case"] == "no_lthr"
    assert done["work_unmeasured"]["case"] == "not_fetched"


def test_the_ceiling_with_the_work_not_measured(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    session_id = stored(engine, athlete, *UNDER_A_CEILING, fetched=False)
    assert measured_of(done_of(api, session_id)) == (
        None,
        {"case": "not_fetched", "sentence": "The activity's recording is not fetched yet."},
        None,
        unchecked("work_not_found", "The work was not measured."),
    )


def test_the_ceiling_with_no_heart_rate(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    session_id = stored(
        engine, athlete, *UNDER_A_CEILING, channels={"power": ceiling_ridden(0)["power"]}
    )
    assert measured_of(done_of(api, session_id)) == (
        ALL_IN_RANGE,
        None,
        None,
        unchecked("no_heart_rate", "The activity has no heart rate recorded."),
    )


# --- nothing measured -----------------------------------------------------------------------------


def test_a_session_that_is_not_key(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    session_id = stored(engine, athlete, *UNDER_A_CEILING, key=False, channels=ceiling_ridden(3))
    done = done_of(api, session_id)
    assert done["kind"] is not None
    assert measured_of(done) == (None, None, None, None)


def test_a_key_session_with_no_work_step(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    session_id = stored(
        engine, athlete, easy("warmup", 4), easy("cooldown", 4), channels={"power": [210.0] * 10}
    )
    assert measured_of(done_of(api, session_id)) == (None, None, None, None)


def test_a_key_session_with_no_pair_and_one_skipped(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    alone = stored(engine, athlete, *UNDER_A_CEILING, paired=False)
    page = api.get(f"/api/v1/plan/sessions/{alone}").json()
    assert (page["done"], page["missed"]) == (None, True)


def test_a_key_session_skipped(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    session_id = stored(engine, athlete, *UNDER_A_CEILING, channels=ceiling_ridden(3))
    edited(engine, session_id, status="skipped")
    page = api.get(f"/api/v1/plan/sessions/{session_id}").json()
    assert (page["done"], page["missed"]) == (None, False)


# --- nothing else changes -------------------------------------------------------------------------


def test_the_calendars_and_the_activitys_answers_are_as_before(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    session_id = stored(engine, athlete, *UNDER_A_CEILING, channels=ceiling_ridden(3))
    calendar = api.get(CALENDAR, params={"from": "2026-11-24", "to": "2026-11-24"}).json()
    (pair,) = calendar["matches"]
    assert pair["session_id"] == str(session_id)
    # The fields of step 2, and nothing of the work.
    assert set(pair) == {
        "session_id",
        "session_day",
        "session_title",
        "activity_id",
        "activity_day",
        "activity_name",
        "kind",
        "adjacent",
        "time_ratio",
        "load_ratio",
    }
    planned = api.get(f"/api/v1/activities/{pair['activity_id']}").json()["planned"]
    assert set(planned) == {
        "session_id",
        "session_day",
        "session_title",
        "start",
        "seconds",
        "load",
        "kind",
        "adjacent",
        "time_ratio",
        "load_ratio",
    }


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


def test_measuring_reads_one_query_more(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    """The page of a key session whose work is measured reads its activity's channels in one
    query; one whose recording is not fetched reads none, as every page did before."""
    measured = stored(engine, athlete, *UNDER_A_CEILING, channels=ceiling_ridden(3))
    done_of(api, measured)
    with every_statement() as reading:
        assert done_of(api, measured)["work"] is not None
    with Session(engine) as session, session.begin():
        activity = session.scalars(select(Activity)).one()
        activity.streams_fetched_at = None
    with every_statement() as before:
        assert done_of(api, measured)["work_unmeasured"]["case"] == "not_fetched"
    assert len(reading) == len(before) + 1
    assert [one for one in reading if "activity_stream" in one] == [
        one for one in reading if one not in before
    ]


# --- what the coach reads of it (step 10 of stage 4) ------------------------------------------


def coach_measured(api: TestClient, engine: Engine, athlete: Athlete, session_id: uuid.UUID) -> Any:
    found = as_the_coach(api, engine, athlete, GET_PLANNED_SESSION, {"session_id": str(session_id)})
    return found["done"]


def test_the_coach_reads_a_key_sessions_work_with_each_count_of_seconds_named_so(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    session_id = stored(
        engine, athlete, *THREE_BY_TWENTY, channels={"power": three_by_twenty_ridden()}
    )

    done = coach_measured(api, engine, athlete, session_id)

    assert done == coach_done(done_of(api, session_id))
    assert measured_of(done) == (
        {
            "channel": "power",
            "seconds": 60,
            "found_seconds": 60,
            "in_range_seconds": 20,
            "below_seconds": 20,
            "above_seconds": 20,
            # The page's `rest`, renamed: no key of a result holds "rest" (world's guard).
            "missing_seconds": 0,
            "in_share": 0.333333,
        },
        None,
        None,
        None,
    )


def test_the_coach_reads_a_ceiling_over(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    session_id = stored(engine, athlete, *UNDER_A_CEILING, channels=ceiling_ridden(3))

    done = coach_measured(api, engine, athlete, session_id)

    assert done == coach_done(done_of(api, session_id))
    assert done["ceiling"] == {
        "ceiling_bpm": 155,
        "seconds": 40,
        "above_seconds": 3,
        "share_above": 0.075,
        "over": True,
    }
    assert done["ceiling_unchecked"] is None


def test_the_coach_reads_why_a_ceiling_is_not_checked(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    session_id = stored(
        engine,
        athlete,
        repeat(2, work(20, no_beats=True), easy("recovery", 3)),
        channels=ceiling_ridden(3),
    )

    done = coach_measured(api, engine, athlete, session_id)

    assert done == coach_done(done_of(api, session_id))
    assert (done["ceiling"], done["ceiling_unchecked"]) == (
        None,
        unchecked("no_lthr", "The plan held no LTHR, so the ceiling has no beats."),
    )


def test_the_coach_reads_why_work_is_not_measured(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    session_id = stored(engine, athlete, work(4), fetched=False)

    done = coach_measured(api, engine, athlete, session_id)

    assert measured_of(done) == unmeasured(
        "not_fetched", "The activity's recording is not fetched yet."
    )
