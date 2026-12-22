"""The measurement of the grade factor against Intervals.icu's gap, on made-up runs."""

import io
import json
import uuid
from typing import Any

import pytest
from alembic import command
from sqlalchemy import Engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import InternalError
from sqlalchemy.orm import Session

from app.athlete import grade_check
from app.athlete.grade_check import GradeReport, main, run_check
from app.ingestion.encoding import encode_samples
from tests.conftest import alembic_config, make_settings

pytestmark = pytest.mark.db

# Ten minutes at 3 m/s up a steady 10% slope, and the same on the flat.
SECONDS = list(range(601))
DISTANCE = [3.0 * s for s in SECONDS]
CLIMB = [100.0 + 0.3 * s for s in SECONDS]
FLAT = [100.0] * len(SECONDS)
DESCENT = [300.0 - 0.3 * s for s in SECONDS]
UP_010 = 5.968214 / 3.6
DOWN_010 = 2.151706 / 3.6


def add_run(
    connection: Any,
    athlete: uuid.UUID,
    *,
    raw: dict[str, Any],
    channels: dict[str, list[float]],
    sport: str = "run",
    indoor: bool = False,
    deleted: bool = False,
    threshold: float | None = None,
    pace_load: float | None = None,
) -> None:
    """One made-up activity in columns every revision since 0006 has, and its streams.

    Intervals.icu's threshold pace and load from pace go into the payload, where
    the command reads them.
    """
    activity = uuid.uuid7()
    raw = {
        **raw,
        **({} if threshold is None else {"threshold_pace": threshold}),
        **({} if pace_load is None else {"pace_load": pace_load}),
    }
    connection.execute(
        text(
            "insert into activity (id, athlete_id, intervals_id, sport, type, start_time, "
            "local_date, moving_seconds, distance_m, indoor, raw, deleted_at) values (:id, "
            ":athlete, :name, :sport, 'Run', now(), current_date, 600, 1800, :indoor, "
            "cast(:raw as jsonb), case when :deleted then now() end)"
        ),
        {
            "id": activity,
            "athlete": athlete,
            "name": f"i{activity.int % 10**9}",
            "sport": sport,
            "indoor": indoor,
            "raw": json.dumps(raw),
            "deleted": deleted,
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
    climb = {"time": [float(s) for s in SECONDS], "distance": DISTANCE, "altitude": CLIMB}
    flat = {**climb, "altitude": FLAT}
    descent = {**climb, "altitude": DESCENT}
    with engine.begin() as connection:
        athlete = uuid.uuid7()
        connection.execute(
            text("insert into athlete (id, name) values (:id, 'Test Athlete')"), {"id": athlete}
        )
        # Up the hill, Intervals.icu's gap the climb's speed on the flat, and its
        # pace load worked out on that speed: 1/6 h x (3 x UP_010 / 4)^2 x 100.
        add_run(
            connection,
            athlete,
            raw={"gap": 3.0 * UP_010},
            channels=climb,
            threshold=4.0,
            pace_load=100 / 6 * (3.0 * UP_010 / 4.0) ** 2,
        )
        # On the flat, Intervals.icu's gap 4% faster than ours, and no pace load.
        add_run(connection, athlete, raw={"gap": 3.12}, channels=flat)
        # On the flat, its pace load worked out on the recorded distance: 9.375.
        add_run(
            connection, athlete, raw={"gap": "n/a"}, channels=flat, threshold=4.0, pace_load=9.375
        )
        # Down the hill, Intervals.icu's gap the descent's speed on the flat by the
        # curve: counting a descent as the flat, or half, ours is faster.
        add_run(connection, athlete, raw={"gap": 3.0 * DOWN_010}, channels=descent)
        # Indoors: counted among the runs, not measured.
        add_run(connection, athlete, raw={"gap": 3.0}, channels=flat, indoor=True)
        # No altitude, and no streams at all.
        add_run(connection, athlete, raw={}, channels={"time": climb["time"], "distance": DISTANCE})
        add_run(connection, athlete, raw={"gap": 3.0}, channels={})
        # Neither counts: a ride, and a run gone from Intervals.icu.
        add_run(connection, athlete, raw={"gap": 3.0}, channels=climb, sport="bike")
        add_run(connection, athlete, raw={"gap": 3.0}, channels=climb, deleted=True)


# The climb's gap, read as m/s, is 1.66 times its recorded speed: beyond where a
# speed would lie; read as minutes per km, 1000 / (60 x 4.97) = 3.35 m/s, it lies
# where those would. The two flat runs' are where a speed would.
EXPECTED = """\
Runs that count: 7
  not indoors: 6
  of those, with streams: 5
  of those, with altitude and distance: 4
Runs with a gap in the payload: 5
  with a moving time and a distance: 5; lying where a speed in m/s would: 3, seconds per km would: 0, minutes per km would: 1
Grade-adjusted pace, ours against Intervals.icu's gap read in metres per second:
{agreement}Grade factors by band:
{bands}Runs with Intervals.icu's pace load and threshold pace: 2
  the formula on the recorded distance agrees: 1 of 2 (50%)
  the formula on the distance x Intervals.icu's own factor agrees: 1 of 1 (100%)
"""  # noqa: E501


def expected() -> str:
    """What the runs of `store_runs` print, worked out by hand.

    Compared: the climb (ours over theirs 1), the flat run (3 / 3.12 = 0.962) and
    the descent: 1 by the curve; 1 / DOWN_010 = 1.673 counted as the flat;
    (DOWN_010 + 1) / 2 / DOWN_010 = 1.337 counted as half. The median is 1 in every
    variant. Factors: the climb above 1.10, the two flat runs at 1, the descent
    0.598 by the curve, 1 as the flat, 0.799 as half.
    """
    agreement = {
        "curve": "within 2% 2 of 3 (66%), within 5% 3 of 3 (100%)",
        "flat": "within 2% 1 of 3 (33%), within 5% 2 of 3 (66%)",
        "half": "within 2% 1 of 3 (33%), within 5% 2 of 3 (66%)",
    }
    bands = {"curve": (1, 2), "flat": (0, 3), "half": (1, 2)}
    windows = (20, 50, 100)
    return EXPECTED.format(
        agreement="".join(
            f"  {d}, {w} m: {agreement[d]}, median of ours over theirs 1.000\n"
            for d in agreement
            for w in windows
        ),
        bands="".join(
            f"  {d}, {w} m: below 0.98: {bands[d][0]}, 0.98 to 1.02: {bands[d][1]}, "
            "1.02 to 1.05: 0, 1.05 to 1.10: 0, above 1.10: 1\n"
            for d in bands
            for w in windows
        ),
    )


def test_it_prints_counts_and_aggregates_only(engine: Engine) -> None:
    store_runs(engine)
    out = io.StringIO()

    run_check(engine, out=out)

    assert out.getvalue() == expected()


def test_it_names_the_database_first_never_its_password(
    migrated_database: str, engine: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    store_runs(engine)

    assert main(settings=make_settings(database_url=migrated_database)) == 0

    printed = capsys.readouterr().out
    target = make_url(migrated_database)
    assert printed == f"Database: {target.database} on {target.host}\n" + expected()
    # The test database's password is also part of its name: the whole printed
    # line is checked above, and the URL's credentials are not there.
    assert f":{target.password}@" not in printed


def _everything(engine: Engine) -> tuple[object, ...]:
    with engine.connect() as connection:
        return tuple(
            tuple(connection.execute(text(f"select * from {table} order by id")).all())  # noqa: S608
            for table in ("athlete", "activity", "activity_stream")
        )


def test_it_writes_nothing(engine: Engine) -> None:
    store_runs(engine)
    before = _everything(engine)

    run_check(engine, out=io.StringIO())

    assert _everything(engine) == before


def test_its_transaction_refuses_a_write(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    store_runs(engine)

    def writes(session: Session, _: uuid.UUID | None) -> GradeReport:
        session.execute(text("update activity set name = 'changed'"))
        return GradeReport()

    monkeypatch.setattr(grade_check, "measure", writes)

    with pytest.raises(InternalError, match="read-only transaction"):
        run_check(engine, out=io.StringIO())


@pytest.mark.fresh_schema
def test_it_runs_on_a_database_as_far_behind_as_migration_0006(
    migrated_database: str, engine: Engine
) -> None:
    # The local copy it is run on was at 0006: the activity table there has none
    # of the columns 0018, 0020 and 0037 added. Downgraded for real, so a column
    # named by any statement of the command that 0006 lacks fails here.
    command.downgrade(alembic_config(migrated_database), "0006")
    store_runs(engine)
    out = io.StringIO()

    run_check(engine, out=out)

    assert out.getvalue() == expected()
