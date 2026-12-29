"""The counts of what the rule of the climbs finds, on made-up rides and runs."""

import io
import uuid
from itertools import accumulate

import pytest
from alembic import command
from sqlalchemy import Engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import InternalError
from sqlalchemy.orm import Session

from app.athlete import climbs_check
from app.athlete.climbs_check import Report, main, run_check
from tests.athlete.test_grade_check import add_run
from tests.conftest import alembic_config, make_settings

pytestmark = pytest.mark.db


def road(*legs: tuple[int, float], speed: float = 5.0) -> dict[str, list[float]]:
    """Legs of (metres, slope) from 100 m up, sampled once a second at `speed`."""
    slopes = [slope for metres, slope in legs for _ in range(round(metres / speed))]
    altitude = list(accumulate((speed * slope for slope in slopes), initial=100.0))
    seconds = [float(second) for second in range(len(altitude))]
    return {
        "time": seconds,
        "distance": [speed * second for second in seconds],
        "altitude": altitude,
    }


def store_rides(engine: Engine) -> None:
    with engine.begin() as connection:
        athlete = uuid.uuid7()
        connection.execute(
            text("insert into athlete (id, name) values (:id, 'Test Athlete')"), {"id": athlete}
        )

        def add(
            channels: dict[str, list[float]],
            sport: str = "bike",
            *,
            indoor: bool = False,
            deleted: bool = False,
        ) -> None:
            add_run(
                connection,
                athlete,
                raw={},
                channels=channels,
                sport=sport,
                indoor=indoor,
                deleted=deleted,
            )

        # Two with a dip, of an eighth and of near a quarter of the gain (see `EXPECTED`).
        add(road((1200, 0.05), (200, -0.05), (1000, 0.05)))
        add(road((3000, 0.05), (300, -0.13), (1000, 0.10)))
        # One of 6 km at 10%.
        add(road((6000, 0.10)))
        # One of 600 m at 30%, in 40 s.
        add(road((600, 0.30), speed=15.0))
        # Flat; no altitude; an altitude of another length; no recording at all.
        flat = road((3000, 0.0))
        add(flat)
        add({"time": flat["time"], "distance": flat["distance"]})
        add({**flat, "altitude": [100.0]})
        add({})
        # Not looked at: indoors, gone from Intervals.icu, a swim.
        add(road((1000, 0.05)), indoor=True)
        add(road((1000, 0.05)), deleted=True)
        add(road((1000, 0.05)), "swim")
        # A run of 1.5 km at 6%.
        add(road((1500, 0.06)), "run")


# A grid height is rounded off by 150 / 11 m times the change of slope (`test_ascents.py`).
#
# The first ride: its first top reads 160 - 1.364 and the foot of its dip 150 + 1.364, 7.27 m
# lower, of 57.95 gained: 12.5%, made up again 380 m on, within a third of 1,200. Two climbs
# by a tenth; one of 2,400 m by a fifth and by 30%, at (110 - 1.364) / 2,400 = 4.5%.
#
# The second: 250 - 2.455 down to 211 + 3.136, 33.4 m of 146.9 gained: 22.7%, made up again
# within a third of the 3 km. One climb by 30%; by less, two: 3 km at 146.9 / 3,000 = 4.9%,
# and the last 990 m, the foot being lowest one point after the change, at just under 10%.
#
# The third is 6 km at just under 10%, the fourth 600 m at 30% x (1 - 27.3 / 600) = 28.6%.
# The run reads 1.5 km at 5.9%.
EXPECTED = """\
Outdoor rides that count and have a recording: 7
  with a road and its altitude: 5
  with at least one climb: 4
  climbs: 5
    by length: 500 m to 1 km: 2, 1 to 2 km: 0, 2 to 5 km: 2, 5 km and over: 1
    by gradient: 3 to 5%: 2, 5 to 8%: 0, 8 to 12%: 2, 12% and over: 1
    steeper than 25%: 1
    under a minute on the clock: 1
  climbs with a dip of up to 10% of the gain: 6
  climbs with a dip of up to 20% of the gain (as built): 5
  climbs with a dip of up to 30% of the gain: 4
Outdoor runs that count and have a recording: 1
  with a road and its altitude: 1
  with at least one climb: 1
  climbs: 1
    by length: 500 m to 1 km: 0, 1 to 2 km: 1, 2 to 5 km: 0, 5 km and over: 0
    by gradient: 3 to 5%: 0, 5 to 8%: 1, 8 to 12%: 0, 12% and over: 0
    steeper than 25%: 0
    under a minute on the clock: 0
  climbs with a dip of up to 10% of the gain: 1
  climbs with a dip of up to 20% of the gain (as built): 1
  climbs with a dip of up to 30% of the gain: 1
"""


def test_it_prints_counts_only(engine: Engine) -> None:
    store_rides(engine)
    out = io.StringIO()

    run_check(engine, out=out)

    assert out.getvalue() == EXPECTED


@pytest.mark.parametrize(
    ("value", "band"), [(500, 0), (999.9, 0), (1000, 1), (4999, 2), (5000, 3), (9000, 3)]
)
def test_a_band_holds_its_lower_edge(value: float, band: int) -> None:
    assert climbs_check._band(value, climbs_check.LENGTH_EDGES) == band


def test_it_names_the_database_first_never_its_password(
    migrated_database: str, engine: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    store_rides(engine)

    assert main(settings=make_settings(database_url=migrated_database)) == 0

    target = make_url(migrated_database)
    assert capsys.readouterr().out == f"Database: {target.database} on {target.host}\n" + EXPECTED


def test_it_counts_nothing_with_no_athlete(engine: Engine) -> None:
    report = run_check(engine, out=io.StringIO())

    assert [(one.looked_at, one.climbs) for one in report.values()] == [(0, 0), (0, 0)]


def _everything(engine: Engine) -> tuple[object, ...]:
    with engine.connect() as connection:
        return tuple(
            tuple(connection.execute(text(f"select * from {table} order by id")).all())  # noqa: S608
            for table in ("athlete", "activity", "activity_stream")
        )


def test_it_writes_nothing(engine: Engine) -> None:
    store_rides(engine)
    before = _everything(engine)

    run_check(engine, out=io.StringIO())

    assert _everything(engine) == before


def test_its_transaction_refuses_a_write(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    store_rides(engine)

    def writes(session: Session, _: uuid.UUID | None) -> Report:
        session.execute(text("update activity set name = 'changed'"))
        return {}

    monkeypatch.setattr(climbs_check, "measure", writes)

    with pytest.raises(InternalError, match="read-only transaction"):
        run_check(engine, out=io.StringIO())


@pytest.mark.fresh_schema
def test_it_runs_on_a_database_as_far_behind_as_migration_0006(
    migrated_database: str, engine: Engine
) -> None:
    # Downgraded for real, so a column the command names that 0006 lacks fails here.
    command.downgrade(alembic_config(migrated_database), "0006")
    store_rides(engine)
    out = io.StringIO()

    run_check(engine, out=out)

    assert out.getvalue() == EXPECTED
