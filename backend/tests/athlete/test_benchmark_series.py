"""The benchmark ride's series (step B2): what is worked out of one, and its rows.

Every FTP and day here is made up. The shipped benchmark's steady part is at 70% of FTP.
"""

import uuid
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.athlete.benchmark_series import (
    FTP_MOVED_NOTE,
    NO_FTP,
    NO_SERIES,
    RIDE_CHANGED_NOTE,
    Refused,
    end,
    ftp_moved,
    note,
    open_series,
    ride_changed,
    ride_offered,
    series,
    start,
    takes_a_ride,
    watts,
)
from app.db.models import Athlete, BenchmarkSeries, Threshold
from app.methodology.benchmark_rides import BENCHMARKS_FILE, load_benchmarks, shipped
from app.planner.model import Snapshot, flat_steps
from app.planner.sessions import benchmark_session

MON = date(2026, 11, 2)
NOW_HASH, OLD_HASH = "aa", "bb"
RIDE = shipped().ride
SHIPPED = shipped().ride_sha256


def a_series(*, ended: bool = False, ride_sha256: str = NOW_HASH) -> BenchmarkSeries:
    return BenchmarkSeries(
        ftp=250,
        steady_w=175,
        ride_sha256=ride_sha256,
        started_on=MON,
        ended_on=MON if ended else None,
    )


# --- worked out when read ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("ftp", "steady"),
    [
        (250, 175),  # 175.0
        (261, 183),  # 182.7
        (255, 179),  # 178.5, a half going up
    ],
)
def test_the_watts_are_the_steady_part_on_the_series_ftp(ftp: int, steady: int) -> None:
    assert watts(RIDE, ftp) == steady


@pytest.mark.parametrize(
    ("ended", "ride_sha256", "ftp_today", "expected"),
    [
        # What is said, then: the FTP moved, the ride changed, it takes one.
        (False, NOW_HASH, 250, (None, False, False, True)),
        (False, NOW_HASH, 251, (FTP_MOVED_NOTE, True, False, True)),
        (False, NOW_HASH, None, (FTP_MOVED_NOTE, True, False, True)),
        (False, OLD_HASH, 250, (RIDE_CHANGED_NOTE, False, True, False)),
        # The ride's is said before the FTP's.
        (False, OLD_HASH, 251, (RIDE_CHANGED_NOTE, True, True, False)),
        (True, NOW_HASH, 250, (None, False, False, False)),
        (True, OLD_HASH, 251, (None, True, True, False)),
    ],
)
def test_what_is_worked_out_of_a_series(
    ended: bool,
    ride_sha256: str,
    ftp_today: int | None,
    expected: tuple[str | None, bool, bool, bool],
) -> None:
    one = a_series(ended=ended, ride_sha256=ride_sha256)

    assert (
        note(one, ftp_today=ftp_today, ride_sha256=NOW_HASH),
        ftp_moved(one, ftp_today),
        ride_changed(one, NOW_HASH),
        takes_a_ride(one, NOW_HASH),
    ) == expected


# --- the rows ---------------------------------------------------------------------------------


def an_athlete(engine: Engine) -> uuid.UUID:
    with Session(engine) as session, session.begin():
        athlete = Athlete(name="Test Athlete")
        session.add(athlete)
        session.flush()
        return athlete.id


def confirm_ftp(
    engine: Engine, athlete_id: uuid.UUID, ftp: float, valid_from: date = MON, sport: str = "bike"
) -> None:
    kind = "ftp" if sport == "bike" else "threshold_pace"
    with Session(engine) as session, session.begin():
        session.add(
            Threshold(
                athlete_id=athlete_id,
                sport=sport,
                kind=kind,
                value=ftp,
                source="manual",
                valid_from=valid_from,
                confirmed_at=datetime(2026, 9, 1, tzinfo=UTC),
            )
        )


def started(
    engine: Engine, athlete_id: uuid.UUID, today: date, ride_sha256: str = SHIPPED
) -> uuid.UUID:
    with Session(engine) as session, session.begin():
        athlete = session.get_one(Athlete, athlete_id)
        return start(session, athlete, RIDE, today, ride_sha256=ride_sha256).id


def ended(engine: Engine, athlete_id: uuid.UUID, today: date) -> None:
    with Session(engine) as session, session.begin():
        end(session, session.get_one(Athlete, athlete_id), RIDE, today)


def rows(engine: Engine, athlete_id: uuid.UUID) -> list[tuple[int, date, date | None]]:
    with Session(engine) as session:
        return [(one.ftp, one.started_on, one.ended_on) for one in series(session, athlete_id)]


def offered(engine: Engine, athlete_id: uuid.UUID) -> int | None:
    with Session(engine) as session:
        found = ride_offered(session, athlete_id, shipped())
        assert found is None or found[0] is RIDE
        return None if found is None else found[1]


@pytest.mark.db
def test_a_series_keeps_the_bikes_ftp_in_force_that_day(engine: Engine) -> None:
    athlete_id = an_athlete(engine)
    confirm_ftp(engine, athlete_id, 230, MON - timedelta(days=30))
    confirm_ftp(engine, athlete_id, 250, MON)
    # In force only from tomorrow.
    confirm_ftp(engine, athlete_id, 260, MON + timedelta(days=1))

    id_ = started(engine, athlete_id, MON)

    with Session(engine) as session:
        stored = open_series(session, athlete_id, RIDE)
        assert stored is not None
        assert (stored.id, stored.benchmark_id, stored.ftp) == (id_, "benchmark_ride", 250)
        assert stored.steady_w == 175
        assert (stored.ride_sha256, stored.started_on, stored.ended_on) == (SHIPPED, MON, None)
    # The FTP has moved the day after, and the series keeps its own.
    assert offered(engine, athlete_id) == 250


@pytest.mark.db
def test_no_ftp_of_the_bike_in_force_is_refused(engine: Engine) -> None:
    athlete_id = an_athlete(engine)
    confirm_ftp(engine, athlete_id, 250, MON + timedelta(days=1))
    confirm_ftp(engine, athlete_id, 270, sport="run")

    with pytest.raises(Refused) as refused:
        started(engine, athlete_id, MON)

    assert refused.value.sentence == NO_FTP
    assert rows(engine, athlete_id) == []
    assert offered(engine, athlete_id) is None


@pytest.mark.db
def test_the_same_press_twice_stores_one(engine: Engine) -> None:
    athlete_id = an_athlete(engine)
    confirm_ftp(engine, athlete_id, 250)

    assert started(engine, athlete_id, MON) == started(engine, athlete_id, MON + timedelta(days=9))
    assert rows(engine, athlete_id) == [(250, MON, None)]


@pytest.mark.db
def test_a_start_on_another_ftp_ends_the_open_series_that_day(engine: Engine) -> None:
    athlete_id = an_athlete(engine)
    later = MON + timedelta(days=40)
    confirm_ftp(engine, athlete_id, 250)
    started(engine, athlete_id, MON)
    confirm_ftp(engine, athlete_id, 260, later)

    started(engine, athlete_id, later)

    assert rows(engine, athlete_id) == [(260, later, None), (250, MON, later)]
    assert offered(engine, athlete_id) == 260


@pytest.mark.db
def test_a_start_after_the_ride_changed_makes_a_new_series_on_the_same_ftp(engine: Engine) -> None:
    athlete_id = an_athlete(engine)
    confirm_ftp(engine, athlete_id, 250)
    started(engine, athlete_id, MON, ride_sha256=OLD_HASH)
    assert offered(engine, athlete_id) is None

    started(engine, athlete_id, MON)

    assert rows(engine, athlete_id) == [(250, MON, None), (250, MON, MON)]
    assert offered(engine, athlete_id) == 250


@pytest.mark.db
def test_a_series_keeps_its_watts_when_the_ride_changes_after(
    engine: Engine, tmp_path: Path
) -> None:
    # The steady part at 66% in place of 70%: 165 W on 250 W, where the series has 175.
    path = tmp_path / "benchmark_rides.yaml"
    text = BENCHMARKS_FILE.read_text()
    assert text.count("[0.70, 0.70]") == 1
    path.write_text(text.replace("[0.70, 0.70]", "[0.66, 0.66]"))
    changed = load_benchmarks(path)
    assert watts(changed.ride, 250) == 165
    athlete_id = an_athlete(engine)
    confirm_ftp(engine, athlete_id, 250)
    first = started(engine, athlete_id, MON)

    with Session(engine) as session, session.begin():
        old = session.get_one(BenchmarkSeries, first)
        assert ride_changed(old, changed.ride_sha256)
        assert ride_offered(session, athlete_id, changed) is None
        athlete = session.get_one(Athlete, athlete_id)
        new = start(session, athlete, changed.ride, MON, ride_sha256=changed.ride_sha256)
        assert (old.steady_w, new.steady_w) == (175, 165)

    with Session(engine) as session:
        assert [(one.steady_w, one.ended_on) for one in series(session, athlete_id)] == [
            (165, None),
            (175, MON),
        ]


@pytest.mark.db
# 178.5 W on 255 W, a half going up.
@pytest.mark.parametrize(("ftp", "steady"), [(250, 175), (255, 179), (261, 183)])
def test_a_session_of_the_series_is_ridden_at_its_stored_watts(
    engine: Engine, ftp: int, steady: int
) -> None:
    athlete_id = an_athlete(engine)
    confirm_ftp(engine, athlete_id, ftp)
    id_ = started(engine, athlete_id, MON)

    with Session(engine) as session:
        found = ride_offered(session, athlete_id, shipped())
        assert found is not None
        ride, on_ftp = found
        made = benchmark_session(
            ride, Snapshot(ftp=float(on_ftp), lthr=None), day=MON, start=time(7, 0)
        )
        (step,) = [one for one in flat_steps(made.steps) if one.kind == "work"]
        stored = session.get_one(BenchmarkSeries, id_).steady_w
        assert step.resolved == (stored, stored) == (steady, steady)


@pytest.mark.db
def test_an_end_ends_the_open_series_and_another_is_refused(engine: Engine) -> None:
    athlete_id = an_athlete(engine)
    later = MON + timedelta(days=8)
    confirm_ftp(engine, athlete_id, 250)
    started(engine, athlete_id, MON)

    ended(engine, athlete_id, later)

    assert offered(engine, athlete_id) is None
    with pytest.raises(Refused) as refused:
        ended(engine, athlete_id, later + timedelta(days=1))
    assert refused.value.sentence == NO_SERIES
    assert rows(engine, athlete_id) == [(250, MON, later)]


@pytest.mark.db
def test_a_series_never_ends_before_it_started(engine: Engine) -> None:
    """A time zone changed since can put the athlete's today a day back."""
    athlete_id = an_athlete(engine)
    confirm_ftp(engine, athlete_id, 250)
    started(engine, athlete_id, MON)

    ended(engine, athlete_id, MON - timedelta(days=1))

    assert rows(engine, athlete_id) == [(250, MON, MON)]


@pytest.mark.db
def test_another_athletes_series_is_neither_read_nor_ended(engine: Engine) -> None:
    mine, theirs = an_athlete(engine), an_athlete(engine)
    for athlete_id in (mine, theirs):
        confirm_ftp(engine, athlete_id, 250)
    started(engine, theirs, MON)

    assert (rows(engine, mine), offered(engine, mine)) == ([], None)
    with pytest.raises(Refused):
        ended(engine, mine, MON)
    started(engine, mine, MON)
    ended(engine, mine, MON)
    assert rows(engine, theirs) == [(250, MON, None)]
