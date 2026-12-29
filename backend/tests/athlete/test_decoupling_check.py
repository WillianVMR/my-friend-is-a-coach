"""The measurement of a steady ride's decoupling, on made-up rides in the test database."""

import io
import math
import uuid
from collections import Counter
from dataclasses import replace
from datetime import date
from typing import Any

import pytest
from alembic import command
from sqlalchemy import Engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import InternalError
from sqlalchemy.orm import Session

from app.athlete import decoupling_check
from app.athlete.decoupling_check import (
    GRID,
    NO_LIMITS,
    Against,
    DecouplingReport,
    lengths_named,
    main,
    run_check,
)
from tests.athlete.test_zones_check import NAME, _everything, add
from tests.conftest import alembic_config, make_settings

NAN = math.nan
DAY = date(2026, 5, 4)

Channels = dict[str, list[float]]


def ride(minutes: int = 50, *, second_bpm: float = 147.0, second_watts: float = 200.0) -> Channels:
    """10 minutes at 140 bpm and 200 W, then two halves of what is left: as those minutes, and
    at what is said."""
    count = 60 * minutes
    half = (count - 600) // 2
    return {
        "time": [float(one) for one in range(count)],
        "power": [200.0] * (count - half) + [second_watts] * half,
        "heart_rate": [140.0] * (count - half) + [second_bpm] * half,
    }


def store_rides(engine: Engine, *, theirs: bool = True) -> None:
    with engine.begin() as connection:
        athlete = uuid.uuid7()
        connection.execute(
            text("insert into athlete (id, name) values (:id, 'Test Athlete')"), {"id": athlete}
        )

        def store(
            channels: Channels,
            decoupling: object = None,
            *,
            sport: str = "bike",
            indoor: bool | None = True,
            measured: bool | None = True,
            deleted: bool = False,
            canonical: bool = True,
            **lengths: object,
        ) -> None:
            raw = {"decoupling": decoupling} if theirs and decoupling is not None else {}
            add(
                connection,
                athlete,
                sport,
                DAY,
                channels,
                measured=measured,
                indoor=indoor,
                deleted=deleted,
                canonical=canonical,
                **raw,
                **lengths,
            )

        # Measured. 4.76 under the defaults.
        store(ride(), 4.5, icu_warmup_time=525, icu_cooldown_time=45)
        # -4.48, of 140 bpm then 134; theirs of the other sign. One length is a text.
        store(ride(second_bpm=134.0), 1.0, icu_warmup_time="625", icu_cooldown_time=75)
        # 80 minutes, 4.76, with no value of theirs, though both lengths are there.
        store(ride(80), icu_warmup_time=0, icu_cooldown_time=0)
        # Holes: a tenth and more with no heart rate, one stretch of it, which is a dropout too.
        holed = ride()
        holed["heart_rate"][1500:1800] = [NAN] * 300
        store(holed, "4.5")
        # Holes: a gap, 100 s in which the distance went on for 800 m. One length alone.
        gone_on = ride()
        gone_on["time"] = [one if one < 2000 else one + 100 for one in gone_on["time"]]
        gone_on["distance"] = [8.0 * one for one in gone_on["time"]]
        store(gone_on, icu_warmup_time=625)
        # Too short: 45 minutes, so 35 kept.
        store(ride(45), 20.0, icu_warmup_time=625, icu_cooldown_time=-75)
        # Not steady: the halves 7.5% apart, over the lengths its record names too.
        store(ride(second_watts=185.0), icu_warmup_time=600, icu_cooldown_time=0)
        # No heart rate, and none that is a reading.
        store({"time": ride()["time"], "power": ride()["power"]}, 4.0)
        store({**ride(), "heart_rate": [20.0] * 3000})
        # No streams, though theirs is there; and a power of another length.
        store({}, 3.0, icu_warmup_time=625, icu_cooldown_time=75)
        store({**ride(), "power": [200.0]})

        # None of these is one of the rides.
        store(ride(), 4.5, indoor=False)
        store(ride(), 4.5, indoor=None)
        store(ride(), 4.5, measured=False)
        store(ride(), 4.5, measured=None)
        store(ride(), 4.5, sport="run")
        store(ride(), 4.5, deleted=True)
        store(ride(), 4.5, canonical=False, icu_warmup_time=625, icu_cooldown_time=75)


# Worked out by hand.
#
# 11 rides: two have no power stream as long as the time, so 9 with streams. A number of
# theirs: 4.5, 1.0, 20.0, 4.0 and 3.0; "4.5" is a text.
#
# The warm-up, with 40 minutes to keep. At 0 and 5 minutes the 45-minute ride keeps 45 and 40,
# so it comes in: 4. At 15 and 20 minutes the 50-minute rides keep 35 and 30: the ride of 80
# alone. The uneven ride's halves stay over 5% apart: with no warm-up the first is all at 200
# and the second holds 300 s at 200 and 1,200 at 185, a mean of 188, 6% apart.
# The least time: at 30 minutes the one of 45 comes in; at 60 the one of 80 alone.
# The halves' power: at 10% the uneven one comes in. The variability: all are flat but that
# one, whose own is about 1.001.
#
# Against theirs, defaults: 4.76 - 4.5 = 0.26, within 1; -4.48 - 1.0 = -5.48, over 5 and
# opposite.
# The whole recording, n s: the first half is all at 140; the second holds 300 s of the first
# 600 more at 140 and the rest at what is said, for the 45-minute ride too.
#   1: 1,200 at 147 of 1,500, a mean of 145.6: 1 - 140/145.6 = 3.85. Less 4.5 is -0.65.
#   2: 1,200 at 134 of 1,500, a mean of 135.2: 1 - 140/135.2 = -3.55. Less 1.0 is -4.55,
#      and opposite.
#   6: 1,350 a half, 1,050 at 147, a mean of 145.44: 3.74. Less 20 is -16.26, over 5.
#
# The grid compares the same three. Ours of the first, whose heart rate goes from 140 to 147
# at 1,800 s of 3,000, is within 1 of 4.5 from 3.5 up and within 2 from 2.5 up. The share of
# a half that is at 147, always of the second unless said, then ours:
#   warm-up  0: 12/15, 3.85;  9/13.5, 3.23;  6/12, 2.44
#   warm-up  5: 12/13.5, 4.26;  9/12, 3.61;  6/10.5, 2.78
#   warm-up 10: all, 4.76;  9/10.5, 4.11;  6/9, 3.23
#   warm-up 15: all and 1.5/10.5 of the first, 4.08;  all, 4.76;  6/7.5, 3.85
#   warm-up 20: all and 3/9 of the first, 3.17;  all and 1.5/7.5 of the first, 3.81;  all, 4.76
# The second is as far below zero, never nearer than -2.19 (warm-up 0, cool-down 10), which is
# 3.19 from 1.0. The sixth never passes 4.76, which is far from 20.
#
# The lengths named: numbers and not negative on the first, the third, the uneven one and the
# one with no streams; only the first has a value of theirs and a recording. 2,430 s from 525 to
# 2,955: the first 1,215 at 140, the others 60 at 140 and 1,155 at 147, a mean of 146.65: 4.54,
# within 1.
#
# The steady ones over those lengths: the one with no streams is not asked, so 3. The first keeps
# 2,430 s, over the 2,400, all at 200 W: measured, 4.54 again. The third keeps its 80 minutes and
# is measured, with no value of theirs. The uneven one's halves, from 600, are 200 and 185 W.
EXPECTED = """\
1. The rides on the trainer with measured power that count.
  Rides: 11
  Of those, with a time and a power stream: 9
  Of those rides, whose record holds decoupling as a number: 5
2. The rides with streams under the default limits, each under the first that applies.
  measured: 3, holes: 2, too short: 1, not steady: 1, no heart rate: 2
3. How many are measured with one limit changed and the others at their defaults.
  By the warm-up left out: 0 min: 4, 5 min: 4, 10 min: 3, 15 min: 1, 20 min: 1
  By the least time kept: 30 min: 4, 40 min: 3, 60 min: 1
  By how far apart the halves' power may be: 3%: 3, 5%: 3, 10%: 4
  By the highest variability: 1.03: 3, 1.05: 3, 1.10: 3
4. Ours against Intervals.icu's, in points whatever the sign of the difference.
  Under the default limits, rides compared: 2; within 1 point: 1, over 1 to 2: 0, over 2 to 5: 0, over 5: 1; of opposite signs: 1
  Over the whole recording, with no limit, rides compared: 3; within 1 point: 1, over 1 to 2: 0, over 2 to 5: 1, over 5: 1; of opposite signs: 1
5. Ours over the recording with a warm-up and a cool-down left out and no other limit, against Intervals.icu's: rides compared, and how many within 1 point and within 2.
  warm-up 0 min, cool-down 0 min: compared 3; within 1 point: 1; within 2: 1
  warm-up 0 min, cool-down 5 min: compared 3; within 1 point: 0; within 2: 1
  warm-up 0 min, cool-down 10 min: compared 3; within 1 point: 0; within 2: 0
  warm-up 5 min, cool-down 0 min: compared 3; within 1 point: 1; within 2: 1
  warm-up 5 min, cool-down 5 min: compared 3; within 1 point: 1; within 2: 1
  warm-up 5 min, cool-down 10 min: compared 3; within 1 point: 0; within 2: 1
  warm-up 10 min, cool-down 0 min: compared 3; within 1 point: 1; within 2: 1
  warm-up 10 min, cool-down 5 min: compared 3; within 1 point: 1; within 2: 1
  warm-up 10 min, cool-down 10 min: compared 3; within 1 point: 0; within 2: 1
  warm-up 15 min, cool-down 0 min: compared 3; within 1 point: 1; within 2: 1
  warm-up 15 min, cool-down 5 min: compared 3; within 1 point: 1; within 2: 1
  warm-up 15 min, cool-down 10 min: compared 3; within 1 point: 1; within 2: 1
  warm-up 20 min, cool-down 0 min: compared 3; within 1 point: 0; within 2: 1
  warm-up 20 min, cool-down 5 min: compared 3; within 1 point: 1; within 2: 1
  warm-up 20 min, cool-down 10 min: compared 3; within 1 point: 1; within 2: 1
6. With the warm-up and the cool-down each record names (icu_warmup_time, icu_cooldown_time): rides whose record holds both as numbers: 4. Ours over those lengths, with no other limit, against Intervals.icu's:
  Over the lengths each record names, rides compared: 1; within 1 point: 1, over 1 to 2: 0, over 2 to 5: 0, over 5: 0; of opposite signs: 0
7. Ours on the rides that are steady by our own limits, the default ones, with the warm-up and the cool-down each record names in place of ours, against Intervals.icu's:
  Rides asked, those with a time, a power and a heart-rate stream whose record names both lengths: 3; measured: 2
  On the steady rides, over the lengths each record names, rides compared: 1; within 1 point: 1, over 1 to 2: 0, over 2 to 5: 0, over 5: 0; of opposite signs: 0
Finished: every line above was printed, and nothing was written to the database.
"""  # noqa: E501


@pytest.mark.parametrize(
    ("theirs", "band", "opposite"),
    [
        (3.0, 0, False),
        (2.0, 0, False),
        (1.9, 1, False),
        (5.0, 1, False),
        (5.1, 2, False),
        (-2.0, 2, True),
        (-2.1, 3, True),
        (0.0, 2, False),
    ],
)
def test_a_band_holds_its_upper_edge_and_zero_has_no_sign(
    theirs: float, band: int, opposite: bool
) -> None:
    against = Against()
    against.add(3.0, theirs)

    assert (against.compared, dict(against.bands)) == (1, {band: 1})
    assert against.opposite == opposite


def test_within_two_points_holds_those_within_one() -> None:
    against = Against()
    for theirs in (3.0, 2.0, 1.5, 1.0, 0.5):
        against.add(3.0, theirs)

    assert (against.within(1), against.within(2), against.within(5)) == (2, 4, 5)


@pytest.mark.parametrize(
    ("warm_up", "cool_down", "seconds"),
    [
        (600.0, 300.0, (600, 300)),
        (0.0, 0.0, (0, 0)),
        (600.4, 299.6, (600, 300)),
        (None, 300.0, None),
        (600.0, None, None),
        (None, None, None),
        (-1.0, 300.0, None),
        (600.0, -0.4, None),
    ],
)
def test_the_lengths_a_record_names_are_both_there_or_none(
    warm_up: float | None, cool_down: float | None, seconds: tuple[int, int] | None
) -> None:
    expected = seconds and replace(
        NO_LIMITS, warm_up_seconds=seconds[0], cool_down_seconds=seconds[1]
    )

    assert lengths_named(warm_up, cool_down) == expected


@pytest.mark.db
def test_a_ride_that_agrees_only_over_the_lengths_its_record_names(engine: Engine) -> None:
    """The ride of 50 minutes and 600 s more at 200 W and 120 bpm. Over 600 to 3,000 s ours is
    4.76, and theirs is made up as 4.8. Under the defaults the stretch goes to 3,600: the first
    1,500 s hold 1,200 at 140 and 300 at 147, a mean of 141.4, the others 900 at 147 and 600 at
    120, a mean of 136.2: -3.82, over 5 away and of the other sign."""
    channels = ride()
    channels["time"] = [float(one) for one in range(3600)]
    channels["power"] += [200.0] * 600
    channels["heart_rate"] += [120.0] * 600
    named: dict[str, Any] = {"icu_warmup_time": 600, "icu_cooldown_time": 600}
    with engine.begin() as connection:
        athlete = uuid.uuid7()
        connection.execute(
            text("insert into athlete (id, name) values (:id, 'Test Athlete')"), {"id": athlete}
        )
        add(
            connection,
            athlete,
            "bike",
            DAY,
            channels,
            measured=True,
            indoor=True,
            decoupling=4.8,
            **named,
        )

    report = run_check(engine, out=io.StringIO())

    assert report.with_lengths == 1
    assert (report.over_lengths.compared, report.over_lengths.within(1)) == (1, 1)
    assert report.under_defaults == Against(1, Counter({3: 1}), 1)
    # The same lengths on the grid.
    assert report.on_the_grid[10, 10] == report.over_lengths
    # Its 2,400 s between them are the least kept and steady, so it is measured there too.
    assert (report.steady_asked, report.steady_measured) == (1, 1)
    assert report.steady_over_lengths == report.over_lengths


def uneven() -> Channels:
    """Halves of 200 and 185 W, 7.5% apart, from the tenth minute on."""
    return ride(second_watts=185.0)


def with_a_dropout() -> Channels:
    """100 s of 2,400 with no heart rate: under a tenth, and flagged."""
    channels = ride()
    channels["heart_rate"][1500:1600] = [NAN] * 100
    return channels


@pytest.mark.db
@pytest.mark.parametrize("channels", [uneven(), with_a_dropout(), ride(49)])
def test_a_ride_not_steady_by_our_limits_is_asked_and_not_compared(
    engine: Engine, channels: Channels
) -> None:
    """The last keeps 39 minutes after the ten its record names. Each is compared where no limit
    is asked."""
    named: dict[str, Any] = {"icu_warmup_time": 600, "icu_cooldown_time": 0}
    with engine.begin() as connection:
        athlete = uuid.uuid7()
        connection.execute(
            text("insert into athlete (id, name) values (:id, 'Test Athlete')"), {"id": athlete}
        )
        add(
            connection,
            athlete,
            "bike",
            DAY,
            channels,
            measured=True,
            indoor=True,
            decoupling=4.8,
            **named,
        )

    report = run_check(engine, out=io.StringIO())

    assert report.over_lengths.compared == 1
    assert (report.steady_asked, report.steady_measured) == (1, 0)
    assert report.steady_over_lengths == Against()


@pytest.mark.db
def test_it_prints_counts_only(engine: Engine) -> None:
    store_rides(engine)
    out = io.StringIO()

    run_check(engine, out=out)

    printed = out.getvalue()
    assert printed == EXPECTED
    # Nothing of one ride: its name, its day, its samples, its decoupling or theirs.
    for value in (
        NAME,
        "2026",
        "200",
        "185",
        "140",
        "147",
        "134",
        "4.5",
        "4.7",
        "20.0",
        "3000",
        "525",
        "45",
        "625",
        "75",
    ):
        assert value not in printed


@pytest.mark.db
def test_without_a_ride_it_still_prints_every_line(engine: Engine) -> None:
    out = io.StringIO()

    report = run_check(engine, out=out)

    assert (report.rides, report.with_streams, report.with_theirs) == (0, 0, 0)
    printed = out.getvalue().splitlines()
    assert len(printed) == len(EXPECTED.splitlines())
    assert printed[-1] == EXPECTED.splitlines()[-1]


@pytest.mark.db
def test_without_a_value_of_theirs_ours_are_counted_all_the_same(engine: Engine) -> None:
    store_rides(engine, theirs=False)
    out = io.StringIO()

    report = run_check(engine, out=out)

    assert (report.rides, report.with_theirs, report.outcomes["measured"]) == (11, 0, 3)
    assert report.under_defaults == report.whole_recording == report.over_lengths == Against()
    assert report.with_lengths == 4
    assert (report.steady_asked, report.steady_measured) == (3, 2)
    assert report.steady_over_lengths == Against()
    assert report.on_the_grid == {lengths: Against() for lengths in GRID}
    assert out.getvalue().splitlines()[4:11] == EXPECTED.splitlines()[4:11]


@pytest.mark.db
def test_it_names_the_database_first_never_its_password(
    migrated_database: str, engine: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    store_rides(engine)

    assert main(settings=make_settings(database_url=migrated_database)) == 0

    printed = capsys.readouterr().out
    target = make_url(migrated_database)
    assert printed == f"Database: {target.database} on {target.host}\n" + EXPECTED
    assert f":{target.password}@" not in printed


@pytest.mark.db
def test_it_writes_nothing(engine: Engine) -> None:
    store_rides(engine)
    before = _everything(engine)

    run_check(engine, out=io.StringIO())

    assert len(before["activity"]) == 18
    assert _everything(engine) == before


@pytest.mark.db
def test_its_transaction_refuses_a_write(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    store_rides(engine)

    def writes(session: Session, _: uuid.UUID | None) -> DecouplingReport:
        session.execute(text("update activity set name = 'changed'"))
        return DecouplingReport()

    monkeypatch.setattr(decoupling_check, "measure", writes)

    with pytest.raises(InternalError, match="read-only transaction"):
        run_check(engine, out=io.StringIO())


@pytest.mark.db
@pytest.mark.fresh_schema
def test_it_runs_on_a_database_as_far_behind_as_migration_0006(
    migrated_database: str, engine: Engine
) -> None:
    # Downgraded for real, so a column named by any statement of the command that 0006 lacks
    # fails here.
    command.downgrade(alembic_config(migrated_database), "0006")
    store_rides(engine)
    out = io.StringIO()

    run_check(engine, out=out)

    assert out.getvalue() == EXPECTED
