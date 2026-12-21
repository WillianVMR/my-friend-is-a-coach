"""The measure of the FTP from shorter efforts over a year, as counts (step A5 of stage 5).

Every ride here is made up. The measure is run on a database only in the last test, on
one taken down to migration 0006, the one a local copy may stand at.
"""

import io
import json
import uuid
from collections.abc import Mapping
from datetime import date, datetime, timedelta

import pytest
from alembic import command
from sqlalchemy import Engine, text

from app.athlete.curve import BestEffort
from app.athlete.ftp import ESTIMATE_SECONDS, FIT_SECONDS, stands_alone
from app.athlete.ftp_check import (
    ABOVE_BANDS,
    BELOW_BANDS,
    DAYS,
    Ride,
    band_names,
    band_of,
    ftp_in_use,
    measure,
    run_measure,
)
from tests.conftest import alembic_config

TODAY = date(2026, 12, 1)
# Four durations of the fit whose mean is a whole number (1,800 / 4 = 450), so that a
# flat curve over them fits its own watts exactly.
FOUR = (180, 300, 600, 720)
# An FTP far below any estimate here, so that every estimate is above it.
LOW_FTP = 150


def flat(watts: float, *, twenty: bool) -> dict[int, float]:
    held = dict.fromkeys(FOUR, watts)
    if twenty:
        held[ESTIMATE_SECONDS] = watts
    return held


def ride(
    back: int,
    best: Mapping[int, float] | None,
    *,
    ftp: int | None = None,
    indoor: bool = True,
    start: str | None = None,
) -> Ride:
    return Ride(
        day=TODAY - timedelta(days=back), start=start, indoor=indoor, intervals_ftp=ftp, best=best
    )


def test_the_four_durations_stand_alone_and_are_the_fits() -> None:
    assert set(FOUR) <= set(FIT_SECONDS)
    assert stands_alone([BestEffort(seconds, 300.0, TODAY) for seconds in FOUR])


# --- the bands --------------------------------------------------------------------------------


def test_the_bands_run_by_002_from_090_to_110_with_one_either_side() -> None:
    names = band_names()

    assert names[0] == BELOW_BANDS
    assert names[-1] == ABOVE_BANDS
    assert names[1] == "0.90 to 0.92"
    assert names[-2] == "1.08 to 1.10"
    assert len(names) == 12


@pytest.mark.parametrize(
    ("critical_power", "band"),
    [
        (89.0, BELOW_BANDS),
        # A band holds its lower end: 90 / 100 is 45 fiftieths exactly.
        (90.0, "0.90 to 0.92"),
        (91.9, "0.90 to 0.92"),
        (92.0, "0.92 to 0.94"),
        (100.0, "1.00 to 1.02"),
        (109.9, "1.08 to 1.10"),
        (110.0, ABOVE_BANDS),
        (150.0, ABOVE_BANDS),
    ],
)
def test_a_critical_power_falls_in_its_band(critical_power: float, band: str) -> None:
    assert band_of(critical_power, 100.0) == band


# --- the FTP in use ---------------------------------------------------------------------------


def test_the_ftp_in_use_is_the_latest_trainer_rides_on_or_before_the_day() -> None:
    rides = [
        ride(30, None, ftp=240),
        ride(20, None, ftp=250, start="2026-11-11T07:00:00"),
        # The same day, later: it holds.
        ride(20, None, ftp=255, start="2026-11-11T18:00:00"),
        # Outdoors: not the trainer's.
        ride(10, None, ftp=999, indoor=False),
        # No FTP on it.
        ride(5, None),
        # After the day asked about.
        ride(0, None, ftp=300),
    ]

    assert ftp_in_use(rides, TODAY - timedelta(days=1)) == 255
    assert ftp_in_use(rides, TODAY - timedelta(days=25)) == 240
    assert ftp_in_use(rides, TODAY - timedelta(days=31)) is None
    assert ftp_in_use(rides, TODAY) == 300


# --- the measure ------------------------------------------------------------------------------


def a_year() -> list[Ride]:
    """A ride with both estimates 10 days ago; one with the fit's durations only 200 days
    ago; the trainer's FTP set 300 days ago; an outdoor ride with no curve."""
    return [
        ride(10, flat(300.0, twenty=True)),
        ride(200, flat(300.0, twenty=False)),
        ride(300, None, ftp=LOW_FTP),
        ride(5, None, ftp=999, indoor=False),
    ]


def test_the_measure_counts_each_day_with_its_own_90_days() -> None:
    found = measure(a_year(), TODAY)

    assert found.days == DAYS == 365
    # The ride of 10 days ago is in the 90 days of those 10 days and today: 11 days.
    assert found.twenty == found.both == 11
    # The ride of 200 days ago is in the 90 days of 90 days, from it on.
    assert found.only_shorter == 90
    assert found.shorter == 11 + 90
    # A flat curve: critical power over the best 20 minutes is 1 exactly.
    assert found.bands["1.00 to 1.02"] == 11
    assert sum(found.bands.values()) == found.both
    # The FTP is set 300 days ago: the 64 days from 364 to 301 days ago have none.
    assert found.no_ftp == 64
    # Every estimate is far above the low FTP.
    assert found.shorter_above == 101
    # The 20-minute estimate leads where it exists and is supported (a flat curve).
    assert (found.proposed_twenty, found.proposed_shorter) == (11, 90)


def test_rides_with_no_curve_count_for_nothing_but_the_ftp() -> None:
    found = measure([ride(300, None, ftp=LOW_FTP)], TODAY)

    assert (found.twenty, found.shorter, found.both, found.only_shorter) == (0, 0, 0, 0)
    assert found.no_ftp == 64
    assert found.shorter_above == found.proposed_twenty == found.proposed_shorter == 0


# --- on a database at migration 0006 ----------------------------------------------------------


def add_at_0006(engine: Engine, rides: list[Ride]) -> None:
    """The rides, as rows of the tables of migration 0006."""
    athlete = uuid.uuid4()
    with engine.begin() as connection:
        connection.execute(
            text("insert into athlete (id, name) values (:id, 'A made-up athlete')"),
            {"id": athlete},
        )
        for number, one in enumerate(rides):
            activity = uuid.uuid4()
            connection.execute(
                text(
                    "insert into activity (id, athlete_id, intervals_id, sport, type,"
                    " start_time, local_date, indoor, measured_power, raw, intervals_ftp)"
                    " values (:id, :athlete, :intervals_id, 'bike', 'VirtualRide', :start,"
                    " :day, :indoor, :measured, cast(:raw as jsonb), :ftp)"
                ),
                {
                    "id": activity,
                    "athlete": athlete,
                    "intervals_id": f"i{number}",
                    "start": datetime(one.day.year, one.day.month, one.day.day, 7),
                    "day": one.day,
                    "indoor": one.indoor,
                    "measured": one.best is not None,
                    "raw": json.dumps({"start_date_local": f"{one.day.isoformat()}T07:00:00"}),
                    "ftp": one.intervals_ftp,
                },
            )
            if one.best is not None:
                durations = sorted(one.best)
                connection.execute(
                    text(
                        "insert into activity_curve (id, activity_id, kind, durations,"
                        " best_values) values (:id, :activity, 'power', :durations, :values)"
                    ),
                    {
                        "id": uuid.uuid4(),
                        "activity": activity,
                        "durations": durations,
                        "values": [one.best[seconds] for seconds in durations],
                    },
                )
        # A copy set aside and a deleted ride: neither counts.
        for number, (canonical, deleted) in enumerate([(False, None), (True, datetime.now())]):
            connection.execute(
                text(
                    "insert into activity (id, athlete_id, intervals_id, sport, type,"
                    " start_time, local_date, indoor, raw, intervals_ftp, is_canonical,"
                    " deleted_at) values (:id, :athlete, :intervals_id, 'bike', 'VirtualRide',"
                    " now(), :day, true, '{}'::jsonb, 999, :canonical, :deleted)"
                ),
                {
                    "id": uuid.uuid4(),
                    "athlete": athlete,
                    "intervals_id": f"x{number}",
                    "day": TODAY,
                    "canonical": canonical,
                    "deleted": deleted,
                },
            )


@pytest.mark.db
@pytest.mark.fresh_schema
def test_the_measure_reads_a_copy_at_migration_0006(migrated_database: str, engine: Engine) -> None:
    command.downgrade(alembic_config(migrated_database), "0006")
    add_at_0006(engine, a_year())
    out = io.StringIO()

    found = run_measure(engine, today=TODAY, out=out)

    assert found == measure(a_year(), TODAY)
    printed = out.getvalue()
    assert "Days with both: 11" in printed
    assert "Days proposed on shorter efforts: 90" in printed
    # Counts only: no watt and no FTP of the rides is printed.
    for watts in ("300", "285", str(LOW_FTP), "999"):
        assert watts not in printed
    # Nothing was written: the read was a read-only transaction, and it ended.
    with engine.connect() as connection:
        assert connection.execute(text("select count(*) from activity")).scalar_one() == 6
