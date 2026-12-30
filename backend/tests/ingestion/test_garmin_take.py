"""A workout of Garmin's, stored once and only when it is missing (step G5 of the connection).

Every workout, id and file is invented (`fit_files.py`).
"""

import io
import logging
import uuid
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from itertools import count
from typing import Any, get_args

import pytest
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.athlete import thresholds
from app.db.locks import wait_for_lock
from app.db.models import Activity, Athlete, DailyLoad, GarminUnread
from app.ingestion import garmin_take, reading
from app.ingestion.dedup import mark_duplicates
from app.ingestion.garmin import ListedActivity
from app.ingestion.garmin_take import (
    Sorted,
    Taken,
    Unread,
    after_taking,
    remember_unread,
    sort_out,
    take_file,
    wanted,
)
from app.ingestion.origin import FILE, GARMIN, INTERVALS, Origin
from app.ingestion.recordings import store_recording
from app.ingestion.streams import store_channels
from tests.chat.tools.world import every_row
from tests.ingestion.fit_files import (
    FILE_TYPES,
    START,
    activity,
    after,
    file_id,
    fit_file,
    record,
    ride,
    run,
    session,
)
from tests.ingestion.test_recordings import the_one

pytestmark = pytest.mark.db

NOW = datetime(2026, 5, 12, 15, 0, tzinfo=UTC)
DAY = date(2026, 5, 10)
HOUR = 3600
MINUTE = 60


@pytest.fixture
def athlete_id(engine: Engine) -> uuid.UUID:
    return an_athlete(engine)


def an_athlete(engine: Engine) -> uuid.UUID:
    with Session(engine) as stored, stored.begin():
        athlete = Athlete(name="Test Athlete")
        stored.add(athlete)
        stored.flush()
        return athlete.id


_numbers = count(1)


def add(
    engine: Engine,
    athlete_id: uuid.UUID,
    start: datetime = START,
    seconds: int | None = HOUR,
    *,
    origin: Origin = INTERVALS,
    samples: bool = True,
    **values: Any,
) -> uuid.UUID:
    """One stored activity, an hour of riding at Intervals.icu unless told otherwise.

    It holds its recording, as little of one as there can be, unless `samples` is False.
    """
    number = next(_numbers)
    named = {"intervals_id": f"i{number}"} if origin == INTERVALS else {"origin_id": f"{number}:1"}
    with Session(engine) as stored, stored.begin():
        row = Activity(
            **{
                "athlete_id": athlete_id,
                "origin": origin,
                "sport": "bike",
                "type": "Ride",
                "start_time": start,
                "local_date": start.date(),
                "elapsed_seconds": seconds,
                "raw": {},
                "streams_fetched_at": NOW,
                **named,
                **values,
            }
        )
        stored.add(row)
        stored.flush()
        if samples:
            store_channels(stored, row, {"time": [0.0, 1.0]})
        return row.id


def listed(
    garmin_id: int = 900001,
    start: datetime = START,
    seconds: int | None = HOUR,
    *,
    manual: bool = False,
    leg_of: int | None = None,
    type_key: str = "road_biking",
) -> ListedActivity:
    return ListedActivity(garmin_id, start, seconds, type_key, manual, leg_of)


def ask(engine: Engine, athlete_id: uuid.UUID, *workouts: ListedActivity) -> list[int]:
    with Session(engine) as stored:
        return wanted(stored, athlete_id, workouts, now=NOW)


def zipped(data: bytes, name: str = "900001_ACTIVITY.fit") -> bytes:
    made = io.BytesIO()
    with zipfile.ZipFile(made, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(name, data)
    return made.getvalue()


def trainer_ride(starts: datetime = START) -> bytes:
    """Twenty minutes at a steady 200 W on a trainer, a sample a second."""
    late = (starts - START).total_seconds()
    return fit_file(
        [
            file_id(),
            *(record(late + second, power=200, heart_rate=140) for second in range(1201)),
            session(
                "cycling",
                "indoor_cycling",
                start_time=starts,
                total_elapsed_time=1200.0,
                total_timer_time=1200.0,
            ),
            activity(after(late + 1200)),
        ]
    )


def ride_then_run() -> bytes:
    """Five minutes of riding and then two of running, recorded as one workout."""
    return fit_file(
        [
            file_id(),
            *(record(second, heart_rate=140) for second in range(0, 421, 5)),
            session("cycling", "road", total_elapsed_time=300.0, total_timer_time=300.0),
            session(
                "running", start_time=after(300), total_elapsed_time=120.0, total_timer_time=120.0
            ),
            activity(after(420)),
        ]
    )


def rows(engine: Engine, athlete_id: uuid.UUID, origin: Origin = GARMIN) -> list[Activity]:
    with Session(engine) as stored:
        return list(
            stored.scalars(
                select(Activity)
                .where(Activity.athlete_id == athlete_id, Activity.origin == origin)
                .order_by(Activity.origin_id)
            )
        )


def unread(engine: Engine) -> list[tuple[uuid.UUID, int, str, datetime]]:
    with Session(engine) as stored:
        return [
            (one.athlete_id, one.garmin_id, one.reason, one.tried_at)
            for one in stored.scalars(select(GarminUnread).order_by(GarminUnread.garmin_id))
        ]


def remember(
    engine: Engine, athlete_id: uuid.UUID, garmin_id: int, reason: Unread, now: datetime = NOW
) -> None:
    with Session(engine) as stored, stored.begin():
        remember_unread(stored, athlete_id, garmin_id, reason, now=now)


@contextmanager
def held(engine: Engine, athlete_id: uuid.UUID) -> Iterator[None]:
    """A sync of the athlete's that is running."""
    with engine.connect() as other:
        wait_for_lock(other, "intervals-sync", athlete_id)
        yield


# --- which workouts are asked for ----------------------------------------------------------------


def test_with_nothing_stored_every_workout_is_wanted_newest_first(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    older, newer = listed(900002), listed(900001, START + timedelta(days=1))

    assert ask(engine, athlete_id, older, newer) == [900001, 900002]
    assert ask(engine, athlete_id) == []


def test_what_has_no_file_or_no_length_or_starts_in_the_future_is_left_out(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    a_day_ahead = NOW + timedelta(hours=24)

    assert ask(
        engine,
        athlete_id,
        listed(1, manual=True),
        listed(2, seconds=None),
        listed(3, seconds=0),
        listed(4, a_day_ahead + timedelta(seconds=1)),
        listed(5, a_day_ahead),
    ) == [5]


@pytest.mark.parametrize("hidden", [False, True])
def test_a_workout_taken_already_is_not_wanted_and_its_id_is_read_whole(
    engine: Engine, athlete_id: uuid.UUID, hidden: bool
) -> None:
    # Stored on another day, so that it is the id that leaves it out and not the time.
    add(
        engine,
        athlete_id,
        START - timedelta(days=3),
        origin=GARMIN,
        origin_id="123:1",
        deleted_at=NOW if hidden else None,
    )

    others = [listed(number) for number in (12, 123, 1234, 23)]
    assert sorted(ask(engine, athlete_id, *others)) == [12, 23, 1234]


def test_an_upload_named_by_a_number_is_not_garmins(engine: Engine, athlete_id: uuid.UUID) -> None:
    add(engine, athlete_id, START - timedelta(days=3), origin=FILE, origin_id="123:1")

    assert ask(engine, athlete_id, listed(123)) == [123]


def test_a_workout_that_could_not_be_read_is_not_asked_for_again(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    remember(engine, athlete_id, 900001, "too_large")

    assert ask(engine, athlete_id, listed(900001), listed(900002)) == [900002]


@pytest.mark.parametrize("origin", [INTERVALS, FILE, GARMIN])
def test_a_workout_whose_time_is_covered_is_not_wanted_whatever_the_sport(
    engine: Engine, athlete_id: uuid.UUID, origin: Origin
) -> None:
    # A copy set aside covers as well: what is stored is here.
    add(engine, athlete_id, origin=origin, sport="run", type="Run", is_canonical=False)

    assert ask(engine, athlete_id, listed(start=START + timedelta(minutes=2))) == []


def test_a_workout_marked_deleted_covers_nothing(engine: Engine, athlete_id: uuid.UUID) -> None:
    add(engine, athlete_id, deleted_at=NOW)

    assert ask(engine, athlete_id, listed()) == [900001]


def test_a_warm_up_inside_a_long_ride_is_wanted(engine: Engine, athlete_id: uuid.UUID) -> None:
    add(engine, athlete_id, seconds=2 * HOUR)

    inside = listed(start=START + timedelta(minutes=6), seconds=10 * MINUTE)
    assert ask(engine, athlete_id, inside) == [900001]


def test_a_short_workout_that_starts_with_a_long_stored_one_is_not_wanted(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    # Accepted: the measurement could not tell it from a copy whose listed length is wrong.
    add(engine, athlete_id, seconds=2 * HOUR)

    assert ask(engine, athlete_id, listed(seconds=10 * MINUTE)) == []


def test_a_short_workout_right_after_a_stored_one_is_wanted(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    add(engine, athlete_id, seconds=3 * MINUTE)

    after_it = listed(start=START + timedelta(minutes=3), seconds=3 * MINUTE)
    assert ask(engine, athlete_id, after_it) == [900001]


@pytest.mark.parametrize("here", [36 * MINUTE, 84 * MINUTE], ids=["40% shorter", "40% longer"])
def test_a_workout_that_starts_with_a_stored_one_is_not_wanted_whatever_the_lengths(
    engine: Engine, athlete_id: uuid.UUID, here: int
) -> None:
    add(engine, athlete_id, START + timedelta(minutes=2), here)

    assert ask(engine, athlete_id, listed()) == []


def test_a_stored_one_that_starts_over_five_minutes_away_has_to_share_enough(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    add(engine, athlete_id, START - timedelta(minutes=6), 36 * MINUTE)

    assert ask(engine, athlete_id, listed()) == [900001]


def test_a_stored_one_that_ended_before_the_workout_began_does_not_cover_it(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    add(engine, athlete_id, START - timedelta(minutes=4), 2 * MINUTE)

    assert ask(engine, athlete_id, listed()) == [900001]


def test_one_marked_deleted_that_starts_with_the_workout_covers_nothing(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    add(engine, athlete_id, START + timedelta(minutes=2), 36 * MINUTE, deleted_at=NOW)

    assert ask(engine, athlete_id, listed()) == [900001]


def test_a_long_ride_that_began_well_before_still_covers(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    """The reading of what is stored reaches as far as anything that can cover."""
    add(engine, athlete_id, START - timedelta(hours=2), 10 * HOUR)
    add(engine, athlete_id, START + timedelta(days=2, hours=2), 8 * HOUR)

    assert (
        ask(
            engine,
            athlete_id,
            listed(1, seconds=8 * HOUR),
            listed(2, START + timedelta(days=2), 10 * HOUR),
        )
        == []
    )


def test_a_stored_activity_with_no_elapsed_time_is_measured_by_its_moving_time(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    add(engine, athlete_id, seconds=None, moving_seconds=HOUR)

    inside = listed(2, START + timedelta(minutes=6), 10 * MINUTE)
    assert ask(engine, athlete_id, listed(1), inside) == [2]


def test_a_stored_activity_with_no_length_covers_what_starts_with_it(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    add(engine, athlete_id, seconds=None)

    five = timedelta(minutes=5)
    assert ask(
        engine,
        athlete_id,
        listed(1, START - five),
        listed(2, START + five),
        listed(3, START + five + timedelta(seconds=1)),
    ) == [3]


def test_what_another_athlete_holds_leaves_nothing_out(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    other = an_athlete(engine)
    add(engine, other)
    add(engine, other, START - timedelta(days=3), origin=GARMIN, origin_id="900002:1")
    remember(engine, other, 900003, "no_file")

    workouts = [listed(900001), listed(900002), listed(900003)]
    assert sorted(ask(engine, athlete_id, *workouts)) == [900001, 900002, 900003]


# --- a stored one without its recording ----------------------------------------------------------


# What Intervals.icu's copy says of its streams.
REFUSED: dict[str, Any] = {
    "streams_error": "HTTP 404",
    "streams_fetched_at": None,
    "samples": False,
}
READ_AND_EMPTY: dict[str, Any] = {"samples": False}
NOT_ASKED_FOR: dict[str, Any] = {"streams_fetched_at": None, "samples": False}
HOLDS_ONE: dict[str, Any] = {}


@pytest.mark.parametrize("theirs", [REFUSED, READ_AND_EMPTY], ids=["refused", "empty"])
@pytest.mark.parametrize("minutes_after", [0, 6], ids=["starts with it", "shares its time"])
def test_a_stored_one_known_to_hold_no_recording_covers_nothing(
    engine: Engine, athlete_id: uuid.UUID, theirs: dict[str, Any], minutes_after: int
) -> None:
    add(engine, athlete_id, START + timedelta(minutes=minutes_after), **theirs)

    with Session(engine) as stored:
        assert sort_out(stored, athlete_id, [listed()], now=NOW) == Sorted((900001,), 0, 0, 0)


@pytest.mark.parametrize(
    ("origin", "theirs"),
    [(INTERVALS, NOT_ASKED_FOR), (INTERVALS, HOLDS_ONE), (FILE, HOLDS_ONE)],
    ids=["not asked for yet", "holds one", "an upload"],
)
def test_a_stored_one_that_holds_its_recording_or_may_covers_the_workout(
    engine: Engine, athlete_id: uuid.UUID, origin: Origin, theirs: dict[str, Any]
) -> None:
    add(engine, athlete_id, origin=origin, **theirs)

    with Session(engine) as stored:
        assert sort_out(stored, athlete_id, [listed()], now=NOW) == Sorted((), 1, 0, 0)


@pytest.mark.parametrize(
    ("channels", "answer"),
    [({}, [900001]), ({"time": [None, None]}, [900001]), ({"time": [0.0, 1.0]}, [])],
    ids=["no channel", "no sample", "holds one"],
)
def test_an_upload_whose_file_had_no_samples_covers_nothing(
    engine: Engine,
    athlete_id: uuid.UUID,
    channels: dict[str, list[float | None]],
    answer: list[int],
) -> None:
    """Beside the same upload with its samples, so that it is their lack that is told."""
    uploaded = replace(the_one(run()), channels=channels, elapsed_seconds=HOUR)
    with Session(engine) as stored, stored.begin():
        athlete = stored.get_one(Athlete, athlete_id)
        store_recording(stored, athlete, uploaded, origin=FILE, origin_id="made-up:1", now=NOW)

    assert ask(engine, athlete_id, listed(start=uploaded.start)) == answer


def test_one_that_holds_its_recording_covers_beside_one_that_does_not(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    add(engine, athlete_id, **REFUSED)
    add(engine, athlete_id, origin=FILE)

    with Session(engine) as stored:
        assert sort_out(stored, athlete_id, [listed()], now=NOW) == Sorted((), 1, 0, 0)


# --- a workout of several sports -----------------------------------------------------------------


RUN_STARTS = START + timedelta(hours=3)


def brick() -> list[ListedActivity]:
    """Three hours of riding and 25 minutes of running, the legs listed too."""
    return [
        listed(10, seconds=3 * HOUR + 25 * MINUTE),
        listed(11, seconds=3 * HOUR, leg_of=10),
        listed(12, RUN_STARTS, 25 * MINUTE, leg_of=10),
    ]


def test_a_workout_of_several_sports_with_every_leg_here_is_not_wanted(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    add(engine, athlete_id, seconds=3 * HOUR)
    add(engine, athlete_id, RUN_STARTS, 25 * MINUTE)

    assert ask(engine, athlete_id, *brick()) == []


def test_a_leg_that_is_missing_brings_the_whole_workout_by_its_own_id(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    """The ride alone is over 80% of the whole, and the run would never come."""
    add(engine, athlete_id, seconds=3 * HOUR)

    assert ask(engine, athlete_id, *brick()) == [10]


def test_a_leg_here_without_its_recording_brings_the_whole_workout(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    add(engine, athlete_id, seconds=3 * HOUR)
    add(engine, athlete_id, RUN_STARTS, 25 * MINUTE, **REFUSED)

    with Session(engine) as stored:
        assert sort_out(stored, athlete_id, brick(), now=NOW) == Sorted((10,), 0, 0, 0)


@pytest.mark.parametrize(("minutes_after", "answer"), [(2, []), (6, [10])])
def test_a_leg_that_starts_with_a_stored_one_is_here_whatever_the_lengths(
    engine: Engine, athlete_id: uuid.UUID, minutes_after: int, answer: list[int]
) -> None:
    add(engine, athlete_id, seconds=3 * HOUR)
    add(engine, athlete_id, RUN_STARTS + timedelta(minutes=minutes_after), 15 * MINUTE)

    assert ask(engine, athlete_id, *brick()) == answer


def test_with_no_leg_listed_it_is_judged_by_its_own_time(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    add(engine, athlete_id, seconds=3 * HOUR)

    assert ask(engine, athlete_id, brick()[0]) == []


def test_a_leg_with_no_length_is_not_asked_about(engine: Engine, athlete_id: uuid.UUID) -> None:
    add(engine, athlete_id, seconds=3 * HOUR)
    whole, a_ride, _ = brick()
    unknown = listed(12, RUN_STARTS, None, leg_of=10)

    assert ask(engine, athlete_id, whole, a_ride, unknown) == []
    # None of its legs says how long it was: the whole is judged.
    assert ask(engine, athlete_id, whole, unknown) == []
    assert ask(engine, an_athlete(engine), whole, unknown) == [10]


# A triathlon's sports, and what its two transitions could be called: after how many minutes
# each starts, and how many it lasts.
SPORTS = [(0, 30), (33, 60), (95, 40)]
TRANSITIONS = [(30, 3, "transition_v2"), (93, 2, "Swim_Transition")]


@pytest.mark.parametrize(("here", "answer"), [(3, []), (2, [10])])
def test_a_transition_is_no_leg_to_wait_for(
    engine: Engine, athlete_id: uuid.UUID, here: int, answer: list[int]
) -> None:
    def at(minutes: int) -> datetime:
        return START + timedelta(minutes=minutes)

    for starts, lasts in SPORTS[:here]:
        add(engine, athlete_id, at(starts), lasts * MINUTE)
    legs = [(starts, lasts, "a_sport") for starts, lasts in SPORTS] + TRANSITIONS
    triathlon = [listed(10, seconds=135 * MINUTE)] + [
        listed(number, at(starts), lasts * MINUTE, leg_of=10, type_key=type_key)
        for number, (starts, lasts, type_key) in enumerate(legs, start=11)
    ]

    assert ask(engine, athlete_id, *triathlon) == answer


def test_a_workout_whose_only_legs_are_transitions_is_judged_by_its_own_time(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    whole = listed(10)
    between = listed(11, START, 3 * MINUTE, leg_of=10, type_key="transition_v2")
    assert ask(engine, athlete_id, whole, between) == [10]

    add(engine, athlete_id)

    assert ask(engine, athlete_id, whole, between) == []


def test_a_leg_is_never_wanted_by_itself(engine: Engine, athlete_id: uuid.UUID) -> None:
    assert ask(engine, athlete_id, *brick()[1:]) == []


# --- what was listed, counted ---------------------------------------------------------------------


def test_what_was_listed_is_sorted_out(engine: Engine, athlete_id: uuid.UUID) -> None:
    def ago(days: int) -> datetime:
        return START - timedelta(days=days)

    add(engine, athlete_id, ago(3))
    add(engine, athlete_id, ago(4), origin=GARMIN, origin_id="4:1")
    add(engine, athlete_id, ago(5), origin=GARMIN, origin_id="5:1", deleted_at=NOW)
    # Two activities of one workout are one workout.
    add(engine, athlete_id, ago(4) + timedelta(hours=2), origin=GARMIN, origin_id="4:2")
    remember(engine, athlete_id, 6, "damaged")
    remember(engine, athlete_id, 7, "not_answered")
    remember(engine, athlete_id, 8, "reader_fault")
    workouts = [
        listed(2, ago(2)),
        listed(1, ago(1)),
        *(listed(number, ago(number)) for number in range(3, 9)),
        # In no count at all.
        listed(10, ago(10), manual=True),
        listed(11, ago(11), None),
        listed(12, NOW + timedelta(hours=24, seconds=1)),
        listed(13, ago(1), leg_of=1),
        listed(14, ago(14), leg_of=99),
    ]

    with Session(engine) as stored:
        found = sort_out(stored, athlete_id, workouts, now=NOW)

    assert found == Sorted(wanted=(1, 2), here_already=1, from_garmin=2, unread=3)
    assert ask(engine, athlete_id, *workouts) == [1, 2]


def test_with_nothing_wanted_the_rest_is_still_counted(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    remember(engine, athlete_id, 900001, "no_file")

    with Session(engine) as stored:
        assert sort_out(stored, athlete_id, [listed()], now=NOW) == Sorted((), 0, 0, 1)
        assert sort_out(stored, athlete_id, [], now=NOW) == Sorted((), 0, 0, 0)


def test_a_workout_taken_and_also_remembered_is_counted_once(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    add(engine, athlete_id, origin=GARMIN, origin_id="900001:1")
    remember(engine, athlete_id, 900001, "not_answered")

    with Session(engine) as stored:
        assert sort_out(stored, athlete_id, [listed()], now=NOW) == Sorted((), 0, 1, 0)


# --- a file taken ---------------------------------------------------------------------------------


def test_a_workout_that_was_missing_is_stored_and_counts(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    with_a_threshold(engine, athlete_id)

    assert take_file(engine, athlete_id, 900001, zipped(trainer_ride()), now=NOW) == "stored"
    after_taking(engine, athlete_id, now=NOW)

    (stored,) = rows(engine, athlete_id)
    assert (stored.origin_id, stored.intervals_id, stored.counts) == ("900001:1", None, True)
    # 1200 s at 200 W on an FTP of 250: 1/3 h x 0.8^2 x 100.
    assert stored.load == pytest.approx(100 / 3 * 0.64)
    assert loads(engine, athlete_id) == {DAY: pytest.approx(100 / 3 * 0.64)}
    assert ask(engine, athlete_id, listed(seconds=1200)) == []


def with_a_threshold(engine: Engine, athlete_id: uuid.UUID) -> None:
    with Session(engine) as stored, stored.begin():
        assert thresholds.confirm(
            stored,
            stored.get_one(Athlete, athlete_id),
            sport="bike",
            kind="ftp",
            value=250,
            valid_from=date(2026, 1, 1),
            source="manual",
            now=NOW,
        )


def loads(engine: Engine, athlete_id: uuid.UUID) -> dict[date, float]:
    """The days with a load, over all sports."""
    with Session(engine) as stored:
        found = stored.execute(
            select(DailyLoad.local_date, DailyLoad.load).where(
                DailyLoad.athlete_id == athlete_id, DailyLoad.sport == "all", DailyLoad.load > 0
            )
        )
        return {row.local_date: row.load for row in found}


# Intervals.icu's copy of `trainer_ride`, as good as it.
COPY: dict[str, Any] = {
    "seconds": 1200,
    "indoor": True,
    "measured_power": True,
    "average_heartrate": 140,
    "intervals_load": 33,
}


def test_beside_its_copy_of_intervals_it_is_set_aside_and_no_total_moves(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    with_a_threshold(engine, athlete_id)
    theirs = add(engine, athlete_id, **COPY)
    after_taking(engine, athlete_id, now=NOW)
    before = every_row(engine)["daily_load"]
    assert loads(engine, athlete_id) == {DAY: 33}

    assert take_file(engine, athlete_id, 900001, zipped(trainer_ride()), now=NOW) == "stored"
    after_taking(engine, athlete_id, now=NOW)

    (stored,) = rows(engine, athlete_id)
    assert not stored.counts
    assert stored.load == pytest.approx(100 / 3 * 0.64)
    with Session(engine) as here:
        kept = here.get_one(Activity, theirs)
        assert (kept.counts, kept.dedup_group_id) == (True, stored.dedup_group_id)
    assert every_row(engine)["daily_load"] == before


def test_it_steps_aside_for_a_copy_of_intervals_that_comes_later(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    with_a_threshold(engine, athlete_id)
    take_file(engine, athlete_id, 900001, zipped(trainer_ride()), now=NOW)
    after_taking(engine, athlete_id, now=NOW)

    add(engine, athlete_id, **COPY)
    with Session(engine) as stored, stored.begin():
        mark_duplicates(stored, athlete_id)
    after_taking(engine, athlete_id, now=NOW)

    assert [one.counts for one in rows(engine, athlete_id)] == [False]
    assert [one.counts for one in rows(engine, athlete_id, INTERVALS)] == [True]
    assert loads(engine, athlete_id) == {DAY: 33}


def test_the_same_file_twice_writes_nothing(engine: Engine, athlete_id: uuid.UUID) -> None:
    data = zipped(trainer_ride())
    take_file(engine, athlete_id, 900001, data, now=NOW)
    after_taking(engine, athlete_id, now=NOW)
    before = every_row(engine)

    later = NOW + timedelta(minutes=5)
    assert take_file(engine, athlete_id, 900001, data, now=later) == "stored"
    after_taking(engine, athlete_id, now=later)

    assert every_row(engine) == before


def test_a_file_of_two_sports_is_two_activities(engine: Engine, athlete_id: uuid.UUID) -> None:
    # The ride is here, and the run is what was missing.
    add(engine, athlete_id, seconds=300, average_heartrate=140)

    assert take_file(engine, athlete_id, 900001, zipped(ride_then_run()), now=NOW) == "stored"

    assert [(one.origin_id, one.sport, one.counts) for one in rows(engine, athlete_id)] == [
        ("900001:1", "bike", False),
        ("900001:2", "run", True),
    ]


def test_each_athlete_has_their_own_copy(engine: Engine, athlete_id: uuid.UUID) -> None:
    other = an_athlete(engine)
    data = zipped(run())

    assert take_file(engine, athlete_id, 900001, data, now=NOW) == "stored"
    assert take_file(engine, other, 900001, data, now=NOW) == "stored"

    assert (len(rows(engine, athlete_id)), len(rows(engine, other))) == (1, 1)


@pytest.mark.parametrize(
    ("data", "reason"),
    [
        pytest.param(None, "no_file", id="no file"),
        pytest.param(zipped(b"<gpx></gpx>", "a.gpx"), "not_one_file", id="a GPX"),
        pytest.param(zipped(b"<gpx></gpx>"), "not_fit", id="a FIT by its name alone"),
        pytest.param(zipped(ride()[:-9]), "damaged", id="cut short"),
        pytest.param(
            zipped(fit_file([file_id(type=FILE_TYPES["workout"]), session("cycling")])),
            "not_an_activity",
            id="a planned workout",
        ),
        pytest.param(zipped(fit_file([file_id()])), "no_recording", id="nothing recorded"),
        pytest.param(
            zipped(trainer_ride(NOW + timedelta(hours=24, seconds=1))),
            "in_the_future",
            id="ahead of now",
        ),
    ],
)
def test_a_file_that_cannot_become_an_activity_is_remembered_and_not_asked_for_again(
    engine: Engine, athlete_id: uuid.UUID, data: bytes | None, reason: Taken
) -> None:
    assert ask(engine, athlete_id, listed()) == [900001]

    assert take_file(engine, athlete_id, 900001, data, now=NOW) == reason

    assert unread(engine) == [(athlete_id, 900001, reason, NOW)]
    assert rows(engine, athlete_id) == []
    assert ask(engine, athlete_id, listed()) == []


def test_a_file_over_the_limit_is_remembered(
    engine: Engine, athlete_id: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(reading, "LARGEST_FILE_BYTES", 1000)

    assert take_file(engine, athlete_id, 900001, zipped(trainer_ride()), now=NOW) == "too_large"
    assert ask(engine, athlete_id, listed()) == []


def test_a_fault_of_our_reader_is_remembered_and_logged_by_its_class_alone(
    engine: Engine,
    athlete_id: uuid.UUID,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def read(data: bytes, timezone: str) -> Any:
        raise IndexError("heart rate 141 in 900001_ACTIVITY.fit")

    monkeypatch.setattr(reading, "read_file", read)

    with caplog.at_level(logging.DEBUG, logger="app"):
        taken = take_file(engine, athlete_id, 900001, zipped(run()), now=NOW)

    assert taken == "reader_fault"
    assert unread(engine) == [(athlete_id, 900001, "reader_fault", NOW)]
    assert rows(engine, athlete_id) == []
    assert ask(engine, athlete_id, listed()) == []
    (record,) = caplog.records
    assert record.getMessage() == "The file of a Garmin workout could not be read: IndexError"
    assert record.exc_info is None


def test_what_our_reader_said_does_not_travel_with_a_failure_to_remember_it(
    engine: Engine, athlete_id: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    def read(data: bytes, timezone: str) -> Any:
        raise IndexError("heart rate 141")

    def remember_nothing(*args: object, **kwargs: object) -> None:
        raise RuntimeError("the database is away")

    monkeypatch.setattr(reading, "read_file", read)
    monkeypatch.setattr(garmin_take, "remember_unread", remember_nothing)

    with pytest.raises(RuntimeError, match="away") as raised:
        take_file(engine, athlete_id, 900001, zipped(run()), now=NOW)

    assert raised.value.__context__ is None


def test_running_out_of_memory_is_no_fault_of_the_file(
    engine: Engine, athlete_id: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    def read(data: bytes, timezone: str) -> Any:
        raise MemoryError

    monkeypatch.setattr(reading, "read_file", read)

    with pytest.raises(MemoryError):
        take_file(engine, athlete_id, 900001, zipped(run()), now=NOW)

    assert unread(engine) == []
    assert ask(engine, athlete_id, listed()) == [900001]


def test_while_a_sync_runs_nothing_is_written_and_the_workout_is_still_wanted(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    before = every_row(engine)

    with held(engine, athlete_id):
        assert take_file(engine, athlete_id, 900001, zipped(run()), now=NOW) == "busy"

    assert every_row(engine) == before
    assert ask(engine, athlete_id, listed()) == [900001]


def test_no_session_is_open_while_a_file_is_read(
    engine: Engine, athlete_id: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    zones: list[str] = []

    def read(data: bytes, timezone: str) -> Any:
        assert engine.pool.checkedout() == 0  # type: ignore[attr-defined]
        zones.append(timezone)
        return read_file(data, timezone)

    read_file = reading.read_file
    monkeypatch.setattr(reading, "read_file", read)
    with Session(engine) as stored, stored.begin():
        stored.get_one(Athlete, athlete_id).timezone = "Europe/Lisbon"

    assert take_file(engine, athlete_id, 900001, zipped(run()), now=NOW) == "stored"
    assert zones == ["Europe/Lisbon"]


# --- what is remembered ---------------------------------------------------------------------------


def test_a_workout_is_remembered_once_as_it_was_first(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    remember(engine, athlete_id, 2**40, "too_large")
    remember(engine, athlete_id, 2**40, "damaged", NOW + timedelta(hours=1))

    assert unread(engine) == [(athlete_id, 2**40, "too_large", NOW)]


def test_the_table_takes_every_reason_there_is(engine: Engine, athlete_id: uuid.UUID) -> None:
    reasons = get_args(Unread.__value__)
    for number, reason in enumerate(reasons):
        remember(engine, athlete_id, number, reason)

    assert [reason for _, _, reason, _ in unread(engine)] == list(reasons)


# --- the numbers that follow ----------------------------------------------------------------------


def test_the_loads_follow_while_another_batch_of_numbers_runs(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    add(engine, athlete_id, **COPY)

    with engine.connect() as other:
        wait_for_lock(other, "athlete-model", athlete_id)
        after_taking(engine, athlete_id, now=NOW)

    assert loads(engine, athlete_id) == {DAY: 33}
    with Session(engine) as stored:
        assert stored.scalar(select(func.count()).select_from(GarminUnread)) == 0
