"""The made-up cyclist whose generated week is asked for the benchmark ride (step B4, part 2).

She is the reference cyclist of `tests.planner.test_store`, with what Generate needs, on
the shipped Polarized file in São Paulo, and with:

- an FTP of 230 W from 1 November 2026 and of 250 W from 1 December, so her series,
  started on 15 November, is on 230 W and her plans on 250 W;
- an A event on Sunday 28 March 2027, which makes the week Generate makes on Wednesday 13
  January, Monday 18 to Sunday 24, the recovery week of her base phase; on Sunday 4 April
  instead, the same week is a build week;
- a bike series to that Wednesday, as `tests.planner.test_store` stores it.

The week then aims at a load of 227.5 and holds the ride on its Sunday at 07:00, her
window's start. `no_room` gives every day of the week one window of 70 minutes, shorter
than the ride's 75, so the week is asked for the ride and made without it. Every row is
made up.
"""

import dataclasses
import uuid
from datetime import date, time, timedelta

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.athlete import benchmark_series
from app.athlete.availability import Window
from app.db.models import Athlete
from app.methodology.benchmark_rides import LoadedBenchmarks, sha256_of, shipped
from app.methodology.schema import Step
from tests.planner.test_store import (
    EVENT_DAY,
    MONDAY,
    TODAY,
    a_day,
    a_ready_athlete,
    a_threshold,
    an_event,
    an_override,
)

RIDE_ID = "benchmark_ride"
SERIES_FTP = 230
SERIES_DAY = date(2026, 11, 15)
# The Sunday after her event's: with her event there, the week of the 18th is a build week.
A_WEEK_LATER = EVENT_DAY + timedelta(days=7)
# The ride's day and start in her recovery week: its Sunday, at her window's start.
RIDE_DAY = date(2027, 1, 24)
RIDE_START = time(7, 0)


def copy_of(loaded: LoadedBenchmarks | None = None, ftp: int = SERIES_FTP) -> dict[str, object]:
    """What the copy of a plan asked for the ride holds of it, as `parameters` writes it."""
    ride = (shipped() if loaded is None else loaded).ride
    return {"id": ride.id, "ftp": ftp, "ride_sha256": sha256_of(ride)}


def _shorter(step: Step) -> Step:
    """A work step five minutes shorter; any other step as it is."""
    if step.type != "work":
        return step
    assert isinstance(step.duration, int)
    return step.model_copy(update={"duration": step.duration - 300})


def another_ride() -> LoadedBenchmarks:
    """The shipped benchmarks with a ride of the same id and other numbers, as if the file
    had changed: its steady part five minutes shorter."""
    loaded = shipped()
    ride = loaded.ride
    steps = tuple(_shorter(one) if isinstance(one, Step) else one for one in ride.steps)
    changed = ride.model_copy(update={"steps": steps})
    assert sha256_of(changed) != sha256_of(ride)
    return dataclasses.replace(
        loaded, file=loaded.file.model_copy(update={"benchmarks": (changed,)}), sha256="0" * 64
    )


def a_cyclist(session: Session, *, event_day: date = EVENT_DAY) -> Athlete:
    """The cyclist with her two FTPs, her event and her bike series, and no benchmark
    series yet."""
    athlete = a_ready_athlete(session)
    a_threshold(session, athlete, "ftp", float(SERIES_FTP), date(2026, 11, 1))
    an_event(session, athlete, event_day)
    for day, load in (
        (date(2026, 12, 22), 100.0),
        (date(2026, 12, 26), 200.0),
        (date(2026, 12, 29), 110.0),
        (date(2027, 1, 2), 240.0),
        (date(2027, 1, 5), 100.0),
        (date(2027, 1, 9), 230.0),
        (date(2027, 1, 12), 90.0),
    ):
        a_day(session, athlete, day, load)
    a_day(session, athlete, TODAY, 60.0, fitness=45.0)
    return athlete


def a_series(
    session: Session,
    athlete: Athlete,
    *,
    loaded: LoadedBenchmarks | None = None,
    day: date = SERIES_DAY,
) -> None:
    """Start her series on `day`, as the athlete starts one: on the FTP in force that day,
    of the ride as `loaded` (the shipped file by default)."""
    found = shipped() if loaded is None else loaded
    benchmark_series.start(session, athlete, found.ride, day, ride_sha256=found.ride_sha256)


def end_the_series(session: Session, athlete: Athlete, day: date = TODAY) -> None:
    benchmark_series.end(session, athlete, shipped().ride, day)


def no_room(session: Session, athlete: Athlete, monday: date = MONDAY) -> None:
    """Every day of the week from `monday` with one window of 70 minutes from 06:00: long
    enough for a key session of 63 minutes, too short for the ride's 75."""
    for at in range(7):
        an_override(
            session,
            athlete,
            monday + timedelta(days=at),
            [Window(start=time(6, 0), end=time(7, 10), sports=None)],
        )


def with_a_series(engine: Engine, *, event_day: date = EVENT_DAY, room: bool = True) -> uuid.UUID:
    """The cyclist with her series running; `room` False gives her week no room for the
    ride."""
    with Session(engine) as session, session.begin():
        athlete = a_cyclist(session, event_day=event_day)
        a_series(session, athlete)
        if not room:
            no_room(session, athlete)
        return athlete.id


def without_a_series(engine: Engine, *, event_day: date = EVENT_DAY) -> uuid.UUID:
    with Session(engine) as session, session.begin():
        return a_cyclist(session, event_day=event_day).id
