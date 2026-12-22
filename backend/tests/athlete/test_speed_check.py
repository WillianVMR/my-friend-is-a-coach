"""The measurement of critical speed against Intervals.icu's threshold pace, on made-up runs."""

import io
import json
import uuid
from datetime import date, timedelta
from typing import Any

import pytest
from alembic import command
from sqlalchemy import Engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import InternalError
from sqlalchemy.orm import Session

from app.athlete import speed_check
from app.athlete.critical_speed import WAYS
from app.athlete.speed_check import SpeedReport, main, run_check
from app.ingestion.encoding import encode_samples
from tests.conftest import alembic_config, make_settings

pytestmark = pytest.mark.db

LAST = date(2026, 6, 30)
SECONDS = [float(s) for s in range(1201)]


def even(speed: float, seconds: list[float] = SECONDS) -> list[float]:
    return [speed * s for s in seconds]


FLAT = {"time": SECONDS, "distance": even(4.0), "altitude": [100.0] * len(SECONDS)}
# 3 m/s up a steady 10% slope: worth 3 x 5.968214 / 3.6 = 4.9735 m/s on the flat.
CLIMB = {"time": SECONDS, "distance": even(3.0), "altitude": [100.0 + 0.3 * s for s in SECONDS]}


def add_run(
    connection: Any,
    athlete: uuid.UUID,
    day: date,
    channels: dict[str, list[float]],
    *,
    threshold: object = None,
    sport: str = "run",
    indoor: bool = False,
    deleted: bool = False,
    canonical: bool = True,
) -> None:
    """One made-up activity in columns every revision since 0006 has, and its streams."""
    activity = uuid.uuid7()
    raw: dict[str, object] = {"start_date_local": f"{day.isoformat()}T07:00:00"}
    if threshold is not None:
        raw["threshold_pace"] = threshold
    connection.execute(
        text(
            "insert into activity (id, athlete_id, intervals_id, sport, type, start_time, "
            "local_date, moving_seconds, distance_m, indoor, raw, deleted_at, is_canonical) "
            "values (:id, :athlete, :name, :sport, 'Run', now(), :day, 1200, 4800, :indoor, "
            "cast(:raw as jsonb), case when :deleted then now() end, :canonical)"
        ),
        {
            "id": activity,
            "athlete": athlete,
            "name": f"i{activity.int % 10**9}",
            "sport": sport,
            "day": day,
            "indoor": indoor,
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


def store_runs(engine: Engine) -> None:
    def days_before(n: int) -> date:
        return LAST - timedelta(days=n)

    fallen = even(3.0)
    fallen[300] -= 100.0
    holed = [s for s in SECONDS if not 300 < s < 361]
    with engine.begin() as connection:
        athlete = uuid.uuid7()
        connection.execute(
            text("insert into athlete (id, name) values (:id, 'Test Athlete')"), {"id": athlete}
        )
        # Flat and even at 4 m/s: a pace of 250 s/km, Intervals.icu's 4 m/s.
        add_run(connection, athlete, days_before(10), FLAT, threshold=4.0)
        # Up a hill: not flat enough as recorded; 201 s/km flat-equivalent.
        add_run(connection, athlete, days_before(5), CLIMB, threshold=4.0)
        # Indoors, on the last day: its threshold pace where a pace in s/km would lie.
        add_run(connection, athlete, LAST, FLAT, threshold=250, indoor=True)
        # Refused: a distance that falls, a hole of a minute, a single sample.
        add_run(connection, athlete, days_before(200), {"time": SECONDS, "distance": fallen})
        add_run(
            connection, athlete, days_before(200), {"time": holed, "distance": even(3.0, holed)}
        )
        add_run(connection, athlete, days_before(200), {"time": [0.0], "distance": [0.0]})
        # Under three minutes; without altitude, long before the year; no streams.
        short = [float(s) for s in range(101)]
        add_run(
            connection,
            athlete,
            days_before(200),
            {"time": short, "distance": even(3.0, short), "altitude": [100.0] * 101},
        )
        add_run(connection, athlete, days_before(400), {"time": SECONDS, "distance": even(4.0)})
        add_run(connection, athlete, days_before(300), {})
        # None counts: a ride, a run gone from Intervals.icu and a copy set aside.
        add_run(connection, athlete, LAST, CLIMB, sport="bike", threshold=5.0)
        add_run(connection, athlete, LAST, CLIMB, deleted=True, threshold=5.0)
        add_run(connection, athlete, LAST, CLIMB, canonical=False, threshold=5.0)


EXPECTED = """\
Runs that count: 9
  not indoors: 8
  of those, with a time and a distance stream: 7
  of those, refused: too few samples: 1, a distance that falls: 1, a hole: 1
  with efforts of 3 minutes or longer: 3
    of those, with flat-equivalent efforts: 2
    of those, flat enough: 1
    of those, holding a value at each duration, as recorded: {recorded_at}
    of those, holding a value at each duration, flat-equivalent: {flat_at}
Days assessed, ending on the latest day of a run: 365
  runs with efforts on one of them: 2
Recorded efforts of runs flat enough (grade factor 0.98 to 1.02):
  a fit stands on 11 of 365 days
  days without a fit, under the first reason that applies: {no_fit}
  Intervals.icu's threshold pace of the day's latest run: a speed 10, not where a speed lies 1, none 0
  (theirs - ours) / theirs, ours faster above 0: {recorded}
  verdicts against theirs to the whole second: faster: 0, in_line: 10, slower: 0
Flat-equivalent efforts of every outdoor run:
  a fit stands on 11 of 365 days
  days without a fit, under the first reason that applies: {no_fit}
  Intervals.icu's threshold pace of the day's latest run: a speed 10, not where a speed lies 1, none 0
  (theirs - ours) / theirs, ours faster above 0: {flat}
  verdicts against theirs to the whole second: faster: 5, in_line: 5, slower: 0
"""  # noqa: E501

NAMES = (
    "below -10%",
    "-10% to -8%",
    "-8% to -6%",
    "-6% to -4%",
    "-4% to -2%",
    "-2% to +0%",
    "+0% to +2%",
    "+2% to +4%",
    "+4% to +6%",
    "+6% to +8%",
    "+8% to +10%",
    "+10% and above",
)


DURATIONS = (180, 240, 300, 360, 420, 480, 600, 720, 900, 1200, 1500, 1800)
TO_TWENTY = DURATIONS[:10]
WHY = {
    "no_efforts": "no run with efforts in its 90 days",
    "too_few_durations": "fewer than 3 durations",
    "shortest_too_long": "the shortest longer than 360 s",
    "longest_too_short": "the longest shorter than 900 s",
    "not_above_zero": "a critical speed of zero or less",
}


def at(counts: dict[int, int]) -> str:
    return ", ".join(f"{d} s: {counts.get(d, 0)}" for d in DURATIONS)


def why(counts: dict[str, int]) -> str:
    return ", ".join(f"{name}: {counts.get(case, 0)}" for case, name in WHY.items())


def bands(counts: dict[str, int]) -> str:
    return ", ".join(f"{name}: {counts.get(name, 0)}" for name in NAMES)


def expected() -> str:
    """What the runs of `store_runs` print, worked out by hand.

    Of the runs with efforts, the flat run, the climb and the run without altitude
    reach 20 minutes; the last has no flat-equivalent form and lies before the year.
    The other 354 days have no run with efforts in their 90 days. The flat run
    holds the fit from its day, ten days before the last, to the last: 11 days.
    As recorded only it is flat enough: 250 s/km against Intervals.icu's
    250, on the 5 days the flat run is the latest and the 5 the climb is; on the last
    day the latest run is the indoor one, whose threshold is no speed. Flat-equivalent,
    the climb's efforts are the best from its day: 201 s/km against 250,
    (250 - 201) / 250 = 19.6% faster, on 5 days.
    """
    return EXPECTED.format(
        recorded_at=at(dict.fromkeys(TO_TWENTY, 3)),
        flat_at=at(dict.fromkeys(TO_TWENTY, 2)),
        no_fit=why({"no_efforts": 354}),
        recorded=bands({"+0% to +2%": 10}),
        flat=bands({"+0% to +2%": 5, "+10% and above": 5}),
    )


def test_it_prints_counts_and_aggregates_only(engine: Engine) -> None:
    store_runs(engine)
    out = io.StringIO()

    run_check(engine, out=out)

    assert out.getvalue() == expected()


def test_without_runs_it_assesses_no_day(engine: Engine) -> None:
    out = io.StringIO()

    report = run_check(engine, out=out)

    assert (report.runs, report.days) == (0, 0)
    assert "a fit stands on 0 of 0 days" in out.getvalue()


def test_it_names_the_database_first_never_its_password(
    migrated_database: str, engine: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    store_runs(engine)

    assert main(settings=make_settings(database_url=migrated_database)) == 0

    printed = capsys.readouterr().out
    target = make_url(migrated_database)
    assert printed == f"Database: {target.database} on {target.host}\n" + expected()
    assert f":{target.password}@" not in printed


def _everything(engine: Engine) -> tuple[object, ...]:
    with engine.connect() as connection:
        return tuple(
            tuple(connection.execute(text(f"select * from {table} order by id")).all())  # noqa: S608
            for table in ("athlete", "activity", "activity_stream", "activity_curve")
        )


def test_it_writes_nothing(engine: Engine) -> None:
    store_runs(engine)
    before = _everything(engine)

    run_check(engine, out=io.StringIO())

    assert _everything(engine) == before


def test_its_transaction_refuses_a_write(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    store_runs(engine)

    def writes(session: Session, _: uuid.UUID | None) -> SpeedReport:
        session.execute(text("update activity set name = 'changed'"))
        return SpeedReport()

    monkeypatch.setattr(speed_check, "measure", writes)

    with pytest.raises(InternalError, match="read-only transaction"):
        run_check(engine, out=io.StringIO())


@pytest.mark.fresh_schema
def test_it_runs_on_a_database_as_far_behind_as_migration_0006(
    migrated_database: str, engine: Engine
) -> None:
    # The local copy it is run on was at 0006. Downgraded for real, so a column
    # named by any statement of the command that 0006 lacks fails here.
    command.downgrade(alembic_config(migrated_database), "0006")
    store_runs(engine)
    out = io.StringIO()

    run_check(engine, out=out)

    assert out.getvalue() == expected()


def store_one_per_reason(engine: Engine) -> None:
    """Flat runs, each alone in the 90 days after its day, so each gives one reason."""

    def flat(seconds: int, moving: int | None = None) -> dict[str, list[float]]:
        time = [float(s) for s in range(seconds + 1)]
        # At 3 m/s until `moving` seconds, then standing still with the watch on.
        distance = [3.0 * min(s, moving if moving is not None else s) for s in time]
        return {"time": time, "distance": distance, "altitude": [100.0] * len(time)}

    with engine.begin() as connection:
        athlete = uuid.uuid7()
        connection.execute(
            text("insert into athlete (id, name) values (:id, 'Test Athlete')"), {"id": athlete}
        )
        # Under four minutes: one duration, 180 s.
        add_run(connection, athlete, LAST - timedelta(days=300), flat(200))
        # Under fifteen minutes: seven durations, from 180 to 600 s.
        add_run(connection, athlete, LAST - timedelta(days=200), flat(700))
        # Three minutes run, then twelve standing: the same distance at every duration.
        add_run(connection, athlete, LAST - timedelta(days=100), flat(900, moving=180))
        # Twenty minutes: a fit, from its day to the last.
        add_run(connection, athlete, LAST - timedelta(days=10), flat(1200), threshold=4.0)
        add_run(connection, athlete, LAST, {}, indoor=True)


def test_each_day_without_a_fit_is_counted_under_its_first_reason(engine: Engine) -> None:
    store_one_per_reason(engine)
    out = io.StringIO()

    report = run_check(engine, out=out)

    # 64 days before the first run, and 10 after the 90 days of each of the next two.
    expected = {
        "no_efforts": 64 + 10 + 10,
        "too_few_durations": 90,
        "longest_too_short": 90,
        "not_above_zero": 90,
    }
    durations = {180: 4, 240: 3, 300: 3, 360: 3, 420: 3, 480: 3, 600: 3, 720: 2, 900: 2, 1200: 1}
    for way in WAYS:
        counts = report.ways[way]
        assert dict(counts.no_fit) == expected
        # A day with a fit is counted under no reason: 365 days in all.
        assert counts.days_with_fit == 11
        assert counts.days_with_fit + sum(counts.no_fit.values()) == 365
    assert dict(report.recorded_at) == durations
    assert dict(report.flat_at) == durations
    assert report.efforts_in_days == 4
    printed = out.getvalue()
    assert f"days without a fit, under the first reason that applies: {why(expected)}" in printed
    assert f"holding a value at each duration, as recorded: {at(durations)}" in printed
