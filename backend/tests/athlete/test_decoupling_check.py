"""The measurement of a steady ride's decoupling, on made-up rides in the test database."""

import io
import math
import uuid
from datetime import date

import pytest
from alembic import command
from sqlalchemy import Engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import InternalError
from sqlalchemy.orm import Session

from app.athlete import decoupling_check
from app.athlete.decoupling_check import Against, DecouplingReport, main, run_check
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
            )

        # Measured. 4.76 under the defaults.
        store(ride(), 4.5)
        # -4.48, of 140 bpm then 134; theirs of the other sign.
        store(ride(second_bpm=134.0), 1.0)
        # 80 minutes, 4.76, with no value of theirs.
        store(ride(80))
        # Holes: a tenth and more with no heart rate, one stretch of it, which is a dropout too.
        holed = ride()
        holed["heart_rate"][1500:1800] = [NAN] * 300
        store(holed, "4.5")
        # Holes: a gap, 100 s in which the distance went on for 800 m.
        gone_on = ride()
        gone_on["time"] = [one if one < 2000 else one + 100 for one in gone_on["time"]]
        gone_on["distance"] = [8.0 * one for one in gone_on["time"]]
        store(gone_on)
        # Too short: 45 minutes, so 35 kept.
        store(ride(45), 20.0)
        # Not steady: the halves 7.5% apart.
        store(ride(second_watts=185.0))
        # No heart rate, and none that is a reading.
        store({"time": ride()["time"], "power": ride()["power"]}, 4.0)
        store({**ride(), "heart_rate": [20.0] * 3000})
        # No streams, though theirs is there; and a power of another length.
        store({}, 3.0)
        store({**ride(), "power": [200.0]})

        # None of these is one of the rides.
        store(ride(), 4.5, indoor=False)
        store(ride(), 4.5, indoor=None)
        store(ride(), 4.5, measured=False)
        store(ride(), 4.5, measured=None)
        store(ride(), 4.5, sport="run")
        store(ride(), 4.5, deleted=True)
        store(ride(), 4.5, canonical=False)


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
EXPECTED = """\
1. The rides on the trainer with measured power that count.
  Rides: 11
  Of those, with a time and a power stream: 9
  Of those rides, whose record holds decoupling as a number: 5. The name is a guess: nothing in this repository has seen it.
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


@pytest.mark.db
def test_it_prints_counts_only(engine: Engine) -> None:
    store_rides(engine)
    out = io.StringIO()

    run_check(engine, out=out)

    printed = out.getvalue()
    assert printed == EXPECTED
    # Nothing of one ride: its name, its day, its samples, its decoupling or theirs.
    for value in (NAME, "2026", "200", "185", "140", "147", "134", "4.5", "4.7", "20.0", "3000"):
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
    assert report.under_defaults == report.whole_recording == Against()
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
