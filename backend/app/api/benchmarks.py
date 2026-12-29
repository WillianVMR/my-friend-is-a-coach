"""The series of the benchmark ride (step B2).

- `GET /benchmarks/series`: the open series, the earlier ones, and whether one can start.
- `POST /benchmarks/series`: start one, ending the open one. Safe to send twice.
- `POST /benchmarks/series/end`: end the open one. Sent again it is refused, having written
  nothing.

The rules are `app.athlete.benchmark_series`'. No watt is worked out here.
"""

import uuid
from collections.abc import Callable
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.api.intervals import athlete_id_of
from app.athlete import benchmark_series as rules
from app.athlete.thresholds import today_of
from app.auth.accounts import session_athlete
from app.auth.session import require_session
from app.db.models import Athlete, BenchmarkSeries
from app.db.session import get_session
from app.methodology.benchmark_rides import LoadedBenchmarks
from app.words.door import Sentence

router = APIRouter(
    prefix="/api/v1/benchmarks",
    tags=["benchmarks"],
    dependencies=[Depends(require_session)],
)


class BenchmarkNamed(BaseModel):
    id: str
    name: Sentence


class Series(BaseModel):
    """One series, open or ended."""

    id: uuid.UUID
    started_on: date
    # Null while it is open.
    ended_on: date | None
    # The FTP it was started with, and the watts of its rides' steady part on that FTP.
    ftp_w: int
    steady_w: int
    # The FTP in force today is another, or there is none.
    ftp_moved: bool
    # The benchmark's ride, as installed, is not the one it was started with.
    ride_changed: bool
    # A ride of it may be added to a week: it is open and the ride has not changed.
    takes_a_ride: bool
    # What there is to know of an open series. Null for an ended one, and with nothing to say.
    note: Sentence | None


class BenchmarkSeriesAnswer(BaseModel):
    """The benchmark ride's series, as they stand."""

    benchmark: BenchmarkNamed
    open: Series | None
    # Newest first.
    earlier: list[Series]
    can_start: bool
    # Why one cannot start. Null when it can.
    no_ftp: Sentence | None


_REFUSED: dict[int | str, dict[str, object]] = {
    409: {"description": "No FTP is confirmed, no series is running, or there is no athlete yet"}
}


@router.get("/series")
def get_series(
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> BenchmarkSeriesAnswer:
    """The series of the benchmark ride. Writes nothing."""
    return _answer(session, athlete, request)


@router.post("/series", responses=_REFUSED)
def start_series(request: Request) -> BenchmarkSeriesAnswer:
    """Start a series on the FTP in force today, ending the open one. Answers with the series
    as they then stand.

    When the open one already has that FTP and the ride as installed, nothing is written.
    """
    loaded: LoadedBenchmarks = request.app.state.benchmarks
    return _written(
        request,
        lambda session, athlete, today: rules.start(
            session, athlete, loaded.ride, today, ride_sha256=loaded.ride_sha256
        ),
    )


@router.post("/series/end", responses=_REFUSED)
def end_series(request: Request) -> BenchmarkSeriesAnswer:
    """End the open series today. Answers with the series as they then stand."""
    loaded: LoadedBenchmarks = request.app.state.benchmarks
    return _written(
        request,
        lambda session, athlete, today: rules.end(session, athlete, loaded.ride, today),
    )


def _written(
    request: Request, write: Callable[[Session, Athlete, date], object]
) -> BenchmarkSeriesAnswer:
    """Carry a write out for the session's athlete, in a transaction of its own, and read the
    series back."""
    athlete_id = athlete_id_of(request)
    with Session(request.app.state.engine) as session:
        with session.begin():
            athlete = None if athlete_id is None else session.get(Athlete, athlete_id)
            if athlete is None:
                raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
            try:
                write(session, athlete, today_of(athlete, request.app.state.clock()))
            except rules.Refused as refused:
                raise HTTPException(status.HTTP_409_CONFLICT, refused.sentence) from None
        return _answer(session, athlete, request)


def _answer(session: Session, athlete: Athlete | None, request: Request) -> BenchmarkSeriesAnswer:
    loaded: LoadedBenchmarks = request.app.state.benchmarks
    ride = loaded.ride
    stored: list[BenchmarkSeries] = []
    ftp_today: int | None = None
    if athlete is not None:
        stored = [one for one in rules.series(session, athlete.id) if one.benchmark_id == ride.id]
        today = today_of(athlete, request.app.state.clock())
        ftp_today = rules.ftp_in_force(session, athlete.id, today)

    def said(one: BenchmarkSeries) -> Series:
        return Series(
            id=one.id,
            started_on=one.started_on,
            ended_on=one.ended_on,
            ftp_w=one.ftp,
            steady_w=rules.watts(ride, one.ftp),
            ftp_moved=rules.ftp_moved(one, ftp_today),
            ride_changed=rules.ride_changed(one, loaded.ride_sha256),
            takes_a_ride=rules.takes_a_ride(one, loaded.ride_sha256),
            note=rules.note(one, ftp_today=ftp_today, ride_sha256=loaded.ride_sha256),
        )

    return BenchmarkSeriesAnswer(
        benchmark=BenchmarkNamed(id=ride.id, name=ride.name),
        # One at most is open: the table holds it.
        open=next((said(one) for one in stored if one.ended_on is None), None),
        earlier=[said(one) for one in stored if one.ended_on is not None],
        can_start=ftp_today is not None,
        no_ftp=rules.NO_FTP_SENTENCE if ftp_today is None else None,
    )
