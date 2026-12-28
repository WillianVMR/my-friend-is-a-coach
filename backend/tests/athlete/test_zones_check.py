"""The measurement of the time in each zone, on made-up recordings."""

import io
import json
import uuid
from datetime import date, timedelta
from typing import Any

import pytest
from alembic import command
from sqlalchemy import Engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import InternalError
from sqlalchemy.orm import Session

from app.adaptation.intensity import ZoneSeconds
from app.athlete import zones_check
from app.athlete.zones_check import ZonesReport, compare_weeks, main, run_check
from app.ingestion.encoding import encode_samples
from tests.conftest import alembic_config, make_settings

# A Monday, and the Mondays of the weeks after it.
FIRST = date(2026, 5, 4)

NAN = float("nan")


def week(n: int, weekday: int = 0) -> date:
    return FIRST + timedelta(weeks=n, days=weekday)


# The comparison of weeks, which needs no database.


def low_and_high(low: float, high: float) -> ZoneSeconds:
    return ZoneSeconds(low=low, moderate=0.0, high=high)


def test_a_week_adds_up_its_activities_before_its_shares() -> None:
    """Sunday is in Monday's week: 100 s of 400 high against 200 of 400, 25 points.

    Activity by activity the differences would be 0 and 50 points.
    """
    compared = compare_weeks(
        [
            (week(0), low_and_high(200, 0), low_and_high(200, 0)),
            (week(0, 6), low_and_high(100, 100), low_and_high(0, 200)),
        ]
    )

    assert (compared.activities, compared.weeks, compared.left_out) == (2, 1, 0)
    assert compared.high.points == [25.0]
    assert compared.low.points == [-25.0]


@pytest.mark.parametrize(
    ("points", "band"),
    [(0, 0), (0.9, 0), (1, 1), (1.9, 1), (2, 2), (4.9, 2), (5, 3), (9.9, 3), (10, 4), (60, 4)],
)
@pytest.mark.parametrize("sign", [1, -1])
def test_each_band_holds_its_lower_edge(points: float, band: int, sign: int) -> None:
    """In a week of 1000 s, `points` points are 10 x `points` seconds."""
    moved = sign * points * 10
    compared = compare_weeks(
        [(week(0), low_and_high(500, 500), low_and_high(500 - moved, 500 + moved))]
    )

    assert compared.high.bands == [int(i == band) for i in range(5)]
    assert compared.low.bands == compared.high.bands


def test_a_week_in_which_a_view_counts_no_time_is_left_out() -> None:
    nothing = low_and_high(0, 0)

    compared = compare_weeks(
        [
            (week(0), nothing, low_and_high(100, 0)),
            (week(1), low_and_high(100, 0), nothing),
            (week(2), low_and_high(100, 0), low_and_high(100, 0)),
        ]
    )

    assert (compared.weeks, compared.left_out) == (1, 2)
    assert sum(compared.high.bands) == 1


def test_a_median_of_fewer_than_three_weeks_is_not_given() -> None:
    """The median of one week would be that week's own difference."""
    pairs = [
        (week(n), low_and_high(100, 0), low_and_high(100 - moved, moved))
        for n, moved in enumerate((3, 8, 4))
    ]

    assert compare_weeks(pairs[:2]).high.median is None
    assert compare_weeks(pairs).high.median == pytest.approx(4.0)
    assert compare_weeks(pairs).low.median == pytest.approx(-4.0)


# The command, on activities in the test database.


def then(first: float, second: float) -> list[float]:
    """200 seconds at one sample a second: 100 at one value, then 100 at another."""
    return [first] * 100 + [second] * 101


SECONDS = [float(s) for s in range(201)]
# Every 5 seconds, with a minute missing in the middle.
UNEVEN = [5.0 * n for n in range(20)] + [155.0 + 5.0 * n for n in range(20)]
SPIKE = [100.0] * 39 + [2500.0]
AT_3 = [3.0 * s for s in SECONDS]
FLAT = [100.0] * len(SECONDS)
# A steady 10% slope: 3 m/s up it is worth 4.97 on the flat.
CLIMB = [100.0 + 0.3 * s for s in SECONDS]

NAME = "An invented name"


def add(
    connection: Any,
    athlete: uuid.UUID,
    sport: str,
    day: date,
    channels: dict[str, list[float]],
    *,
    measured: bool | None = None,
    indoor: bool | None = False,
    deleted: bool = False,
    canonical: bool = True,
    **raw: object,
) -> None:
    """One made-up activity in columns every revision since 0006 has, and its streams."""
    activity = uuid.uuid7()
    connection.execute(
        text(
            "insert into activity (id, athlete_id, intervals_id, sport, type, name, start_time, "
            "local_date, moving_seconds, indoor, measured_power, raw, deleted_at, is_canonical) "
            "values (:id, :athlete, :intervals_id, :sport, 'Made up', :name, now(), :day, 200, "
            ":indoor, :measured, cast(:raw as jsonb), case when :deleted then now() end, "
            ":canonical)"
        ),
        {
            "id": activity,
            "athlete": athlete,
            "intervals_id": f"i{activity.int % 10**9}",
            "sport": sport,
            "name": NAME,
            "day": day,
            "indoor": indoor,
            "measured": measured,
            "raw": json.dumps(raw),
            "deleted": deleted,
            "canonical": canonical,
        },
    )
    for channel, samples in channels.items():
        connection.execute(
            text(
                "insert into activity_stream (id, activity_id, channel, sample_count, data) "
                "values (:id, :activity, :channel, :count, :data)"
            ),
            {
                "id": uuid.uuid7(),
                "activity": activity,
                "channel": channel,
                "count": len(samples),
                "data": encode_samples(samples),
            },
        )


def store_training(engine: Engine) -> None:
    with engine.begin() as connection:
        athlete = uuid.uuid7()
        connection.execute(
            text("insert into athlete (id, name) values (:id, 'Test Athlete')"), {"id": athlete}
        )

        def ride(day: date, channels: dict[str, list[float]], **more: Any) -> None:
            add(connection, athlete, "bike", day, channels, **{"measured": True, **more})

        def run(day: date, channels: dict[str, list[float]], **more: Any) -> None:
            add(connection, athlete, "run", day, channels, **more)

        easy_then_hard = then(100.0, 300.0)
        # Three rides that power counts. The heart rate of the first is high
        # throughout, that of the second for its second half; the third has no LTHR.
        ride(
            week(0),
            {"time": SECONDS, "power": easy_then_hard, "heart_rate": [170.0] * 201},
            icu_ftp=200,
            lthr=160,
            icu_zone_times=[{"id": "Z1", "secs": 100}],
        )
        ride(
            week(1, 6),
            {"time": SECONDS, "power": easy_then_hard, "heart_rate": then(120.0, 165.0)},
            icu_ftp=200,
            lthr=160,
            icu_zone_times=[{"id": "Z1", "secs": 100}],
        )
        ride(
            week(2),
            {"time": SECONDS, "power": then(300.0, 100.0), "heart_rate": [130.0] * 201},
            icu_ftp=200,
            icu_zone_times=[],
        )
        # Left out: no streams; no power; an estimate; an FTP that is no number, and
        # none, the first of the two at uneven steps with a pause and a spike.
        ride(week(3), {}, icu_ftp=200, lthr=160)
        ride(week(3), {"time": SECONDS}, measured=False, icu_ftp=200)
        ride(week(3), {"time": SECONDS, "power": easy_then_hard}, measured=False, icu_ftp=200)
        ride(week(3), {"time": UNEVEN, "power": SPIKE}, icu_ftp="200")
        ride(week(3), {"time": UNEVEN, "power": [100.0] * 40})
        # Nothing usable in its power, nor in its heart rate; one pause.
        paused = [s if s < 100 else s + 60 for s in SECONDS]
        ride(
            week(3),
            {"time": paused, "power": [NAN] * 201, "heart_rate": [20.0] * 201},
            icu_ftp=200,
            lthr=160,
        )

        # Three runs that pace counts: on the flat, up a hill, and indoors.
        moving = {"time": SECONDS, "distance": AT_3, "speed": [3.0] * 201}
        run(
            week(0),
            {**moving, "altitude": FLAT, "heart_rate": [100.0] * 201},
            threshold_pace=4,
            lthr=160,
            icu_hr_zone_times=[1, 2, 3],
        )
        run(
            week(1),
            {**moving, "altitude": CLIMB, "heart_rate": [150.0] * 201},
            indoor=None,
            threshold_pace=4.0,
            lthr=160,
            icu_zone_times={"Z1": 100},
        )
        run(
            week(2),
            {
                "time": SECONDS,
                "speed": then(3.0, 5.0),
                "altitude": FLAT,
                "heart_rate": [150.0] * 201,
            },
            indoor=True,
            threshold_pace=4.0,
            lthr=160,
        )
        # Left out: no streams; no speed, twice; a threshold in seconds per km; every
        # speed above the ceiling.
        run(week(3), {}, threshold_pace=4.0)
        run(week(3), {"time": SECONDS}, threshold_pace=4.0)
        run(week(3), {"time": SECONDS, "distance": AT_3}, threshold_pace=4.0)
        run(week(3), {**moving, "altitude": FLAT}, threshold_pace=250)
        run(week(3), {"time": SECONDS, "speed": [20.0] * 201}, threshold_pace=4.0)

        # A swim that heart rate counts, and training of another sport without an LTHR.
        heart = {"time": SECONDS, "heart_rate": [120.0] * 201}
        add(connection, athlete, "swim", week(0), heart, lthr=155.5)
        add(connection, athlete, "other", week(0), heart, lthr=None)

        # None counts: a ride gone from Intervals.icu, and a copy set aside.
        gone = {"time": SECONDS, "power": easy_then_hard}
        ride(week(0), gone, icu_ftp=200, deleted=True, icu_zone_times=[1])
        ride(week(0), gone, icu_ftp=200, canonical=False, icu_zone_times=[1])


# Worked out by hand.
#
# Power, FTP 200: low to 150 W, moderate to 200, high above. As recorded each ride is
# 100 s low and 100 high of 200. In the first ride the k-th second after the change
# averages 100 + 20k W over 10 s and 100 + 200k/30 over 30.
#   10 s: 2 more low (120, 140), 3 moderate (160 to 200), so 95 high: high -2.5, low +1.
#   30 s: 7 more low (to 147), 8 moderate (153 to 200), so 85 high: high -7.5, low +3.5.
# The third ride falls from 300: 300 - 20k and 300 - 200k/30.
#   10 s: 4 high (280 to 220), 3 moderate (200 to 160), so 93 low: high +2, low -3.5.
#   30 s: 14 high (293 to 207), 8 moderate (200 to 153), so 78 low: high +7, low -11.
# The fourth week holds only rides that power does not count: none is compared.
#
# Pace, 4 m/s: low to 3.52, moderate to 4, high above. The hill makes 200 s of low
# high: 100 points. Indoors the k-th second averages 3 + 2k/30: 7 more low (to 3.47),
# 8 moderate (3.53 to 4): high -7.5, low +3.5; the other two runs do not change.
#
# Heart rate, LTHR 160: low under 144, high from 160. The first ride is 100% high
# against power's 42.5: +57.5; the second 50 against 42.5: +7.5. The runs, with the
# hill's slope counted: 0 against 0, 0 against 100, 0 against 50.
EXPECTED = """\
Activities that count: 19 (rides 9, runs 8, swims 1, other sports 1)
1. What each view can count, on Intervals.icu's thresholds. An activity left out is under the first reason that applies.
  Rides counted by power: 3 of 9
  Rides left out by power: no recording: 1, no power stream: 1, power not measured: 1, no FTP on the activity: 2, no time that counts: 1
  Runs counted by pace: 3 of 8
  Runs left out by pace: no recording: 1, no speed stream: 2, no threshold pace on the activity: 1, no time that counts: 1
  Rides counted by heart rate: 2 of 9
  Rides left out by heart rate: no recording: 1, no heart-rate stream: 4, no LTHR on the activity: 1, no time that counts: 1
  Runs counted by heart rate: 3 of 8
  Runs left out by heart rate: no recording: 1, no heart-rate stream: 4, no LTHR on the activity: 0, no time that counts: 0
  Swims counted by heart rate: 1 of 1
  Swims left out by heart rate: no recording: 0, no heart-rate stream: 0, no LTHR on the activity: 0, no time that counts: 0
  Other sports counted by heart rate: 0 of 1
  Other sports left out by heart rate: no recording: 0, no heart-rate stream: 0, no LTHR on the activity: 1, no time that counts: 0
2. Power averaged over a window, against power as recorded. Differences are in points of a week's counted time, averaged less recorded.
  Rides compared: 3, in 3 weeks; weeks left out because a side counts no time: 0
  Weeks by how far the high share moves, 10 s average: under 1: 0, 1 to 2: 0, 2 to 5: 3, 5 to 10: 0, 10 or more: 0; median -2.5
  Weeks by how far the low share moves, 10 s average: under 1: 0, 1 to 2: 2, 2 to 5: 1, 5 to 10: 0, 10 or more: 0; median +1.0
  Weeks by how far the high share moves, 30 s average: under 1: 0, 1 to 2: 0, 2 to 5: 0, 5 to 10: 3, 10 or more: 0; median -7.5
  Weeks by how far the low share moves, 30 s average: under 1: 0, 1 to 2: 0, 2 to 5: 2, 5 to 10: 0, 10 or more: 1; median +3.5
3. How rides with measured power are recorded.
  Rides with a time and a measured power stream: 6
  Of those, recorded at uneven steps: 2
  Of those, holding a power spike: 1
  Of those, holding a pause (a step over 10 s): 3
4. Pace of runs, against pace as recorded. Differences are in points of a week's counted time, the other way less recorded.
  Runs with no speed stream, those with no recording included: 3 of 8
  Runs not indoors with an altitude profile: 3
  Runs compared, grade-adjusted: 2, in 2 weeks; weeks left out because a side counts no time: 0
  Weeks by how far the high share moves, grade-adjusted: under 1: 1, 1 to 2: 0, 2 to 5: 0, 5 to 10: 0, 10 or more: 1; median not said, under 3 weeks
  Weeks by how far the low share moves, grade-adjusted: under 1: 1, 1 to 2: 0, 2 to 5: 0, 5 to 10: 0, 10 or more: 1; median not said, under 3 weeks
  Runs compared, 30 s average: 3, in 3 weeks; weeks left out because a side counts no time: 0
  Weeks by how far the high share moves, 30 s average: under 1: 2, 1 to 2: 0, 2 to 5: 0, 5 to 10: 1, 10 or more: 0; median +0.0
  Weeks by how far the low share moves, 30 s average: under 1: 2, 1 to 2: 0, 2 to 5: 1, 5 to 10: 0, 10 or more: 0; median +0.0
5. Heart rate against the other view, over the activities both count. Differences are in points of a week's counted time, heart rate less the other view.
  Rides compared, heart rate against power (30 s average): 2, in 2 weeks; weeks left out because a side counts no time: 0
  Weeks by how far the high share differs, heart rate against power: under 1: 0, 1 to 2: 0, 2 to 5: 0, 5 to 10: 1, 10 or more: 1; median not said, under 3 weeks
  Runs compared, heart rate against pace (as recorded, grade-adjusted where there is a profile): 3, in 3 weeks; weeks left out because a side counts no time: 0
  Weeks by how far the high share differs, heart rate against pace: under 1: 1, 1 to 2: 0, 2 to 5: 0, 5 to 10: 0, 10 or more: 2; median -50.0
6. Intervals.icu's own zone times in the stored record. The three names are guesses: nothing in this repository has seen them.
  Activities whose record holds icu_zone_times as a list: 3 of 19 (rides 3, runs 0, swims 0, other sports 0); of those, an empty list: 1
  Activities whose record holds icu_hr_zone_times as a list: 1 of 19 (rides 0, runs 1, swims 0, other sports 0); of those, an empty list: 0
  Activities whose record holds pace_zone_times as a list: 0 of 19 (rides 0, runs 0, swims 0, other sports 0); of those, an empty list: 0
Finished: every line above was printed, and nothing was written to the database.
"""  # noqa: E501


@pytest.mark.db
def test_it_prints_counts_only(engine: Engine) -> None:
    store_training(engine)
    out = io.StringIO()

    run_check(engine, out=out)

    printed = out.getvalue()
    assert printed == EXPECTED
    # Nothing of one activity: its name, its day, its thresholds, its samples.
    for value in (NAME, "2026", "200", "160", "155.5", "100", "300", "170", "165", "2500"):
        assert value not in printed


@pytest.mark.db
def test_without_activities_it_still_prints_every_line(engine: Engine) -> None:
    out = io.StringIO()

    report = run_check(engine, out=out)

    assert sum(report.activities.values()) == 0
    printed = out.getvalue().splitlines()
    assert len(printed) == len(EXPECTED.splitlines())
    assert printed[-1] == EXPECTED.splitlines()[-1]


@pytest.mark.db
def test_it_names_the_database_first_never_its_password(
    migrated_database: str, engine: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    store_training(engine)

    assert main(settings=make_settings(database_url=migrated_database)) == 0

    printed = capsys.readouterr().out
    target = make_url(migrated_database)
    assert printed == f"Database: {target.database} on {target.host}\n" + EXPECTED
    assert f":{target.password}@" not in printed


def _everything(engine: Engine) -> dict[str, list[str]]:
    """Every row of every table, in an order of its own."""
    with engine.connect() as connection:
        return {
            table: sorted(
                repr(tuple(row))
                for row in connection.execute(text(f'select * from "{table}"'))  # noqa: S608
            )
            for table in inspect(engine).get_table_names()
        }


@pytest.mark.db
def test_it_writes_nothing(engine: Engine) -> None:
    store_training(engine)
    before = _everything(engine)

    run_check(engine, out=io.StringIO())

    assert len(before["activity"]) == 21
    assert _everything(engine) == before


@pytest.mark.db
def test_its_transaction_refuses_a_write(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    store_training(engine)

    def writes(session: Session, _: uuid.UUID | None) -> ZonesReport:
        session.execute(text("update activity set name = 'changed'"))
        return ZonesReport()

    monkeypatch.setattr(zones_check, "measure", writes)

    with pytest.raises(InternalError, match="read-only transaction"):
        run_check(engine, out=io.StringIO())


@pytest.mark.db
@pytest.mark.fresh_schema
def test_it_runs_on_a_database_as_far_behind_as_migration_0006(
    migrated_database: str, engine: Engine
) -> None:
    # The local copy it is run on may be at 0006. Downgraded for real, so a column
    # named by any statement of the command that 0006 lacks fails here.
    command.downgrade(alembic_config(migrated_database), "0006")
    store_training(engine)
    out = io.StringIO()

    run_check(engine, out=out)

    assert out.getvalue() == EXPECTED
