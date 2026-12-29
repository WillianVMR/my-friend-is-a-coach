"""The table of the benchmark ride's series (step B2). Every series here is made up."""

from datetime import date
from typing import Any

import pytest
from alembic import command
from sqlalchemy import Engine, delete, func, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Athlete, BenchmarkSeries
from tests.conftest import alembic_config
from tests.db.test_plan import an_athlete

pytestmark = pytest.mark.db

STARTED = date(2026, 10, 5)


def a_series(athlete: Athlete, **values: Any) -> BenchmarkSeries:
    values = {
        "benchmark_id": "made_up",
        "ftp": 240,
        "steady_w": 168,
        "started_on": STARTED,
        **values,
    }
    return BenchmarkSeries(athlete_id=athlete.id, ride_sha256="ab" * 32, **values)


def test_the_table_takes_ended_series_beside_one_open_for_each_athlete_and_benchmark(
    engine: Engine,
) -> None:
    with Session(engine) as session, session.begin():
        one, other = an_athlete(session), an_athlete(session)
        session.add_all(
            [
                # Ended on the day it started, twice.
                a_series(one, ended_on=STARTED),
                a_series(one, ended_on=STARTED),
                a_series(one),
                a_series(one, benchmark_id="another_made_up"),
                a_series(other),
            ]
        )

    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(BenchmarkSeries)) == 5


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({"ftp": 0}, "ck_benchmark_series_ftp"),
        ({"steady_w": 0}, "ck_benchmark_series_steady_w"),
        ({"steady_w": None}, "steady_w"),
        ({"ended_on": date(2026, 10, 4)}, "ck_benchmark_series_ended_on"),
        # Beside the open one the test adds first.
        ({}, "uq_benchmark_series_open"),
    ],
)
def test_the_table_refuses(engine: Engine, values: dict[str, Any], constraint: str) -> None:
    with Session(engine) as session:
        athlete = an_athlete(session)
        session.add(a_series(athlete))
        session.flush()
        session.add(a_series(athlete, **values))
        with pytest.raises(IntegrityError, match=constraint):
            session.flush()


def test_a_series_goes_with_its_athlete(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        session.add(a_series(an_athlete(session)))
        session.flush()
        session.execute(delete(Athlete))
        assert session.scalar(select(func.count()).select_from(BenchmarkSeries)) == 0


@pytest.mark.fresh_schema
def test_the_downgrade_drops_the_table_and_the_upgrade_brings_it_back(
    migrated_database: str, engine: Engine
) -> None:
    config = alembic_config(migrated_database)
    command.downgrade(config, "0049")

    command.downgrade(config, "-1")
    assert "benchmark_series" not in inspect(engine).get_table_names()

    command.upgrade(config, "head")
    columns = {one["name"]: one for one in inspect(engine).get_columns("benchmark_series")}
    assert columns["steady_w"]["nullable"] is False
