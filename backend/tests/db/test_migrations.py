import uuid

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine, inspect, text

from app.db.base import Base
from tests.conftest import alembic_config

pytestmark = pytest.mark.db


def test_upgrade_creates_the_athlete_table(engine: Engine) -> None:
    columns = {
        column["name"]: (column["type"].compile(dialect=engine.dialect), column["nullable"])
        for column in inspect(engine).get_columns("athlete")
    }

    assert columns == {
        "id": ("UUID", False),
        "name": ("TEXT", False),
        "timezone": ("TEXT", False),
        "intervals_athlete_id": ("TEXT", True),
        "created_at": ("TIMESTAMP WITH TIME ZONE", False),
        "updated_at": ("TIMESTAMP WITH TIME ZONE", False),
    }


def test_athlete_keys(engine: Engine) -> None:
    inspector = inspect(engine)

    assert inspector.get_pk_constraint("athlete")["constrained_columns"] == ["id"]
    assert [
        constraint["column_names"] for constraint in inspector.get_unique_constraints("athlete")
    ] == [["intervals_athlete_id"]]


def test_downgrade_to_base_removes_every_application_table(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "base")

    assert inspect(engine).get_table_names() == ["alembic_version"]


def test_models_and_migrations_describe_the_same_schema(engine: Engine) -> None:
    # Fails when a model changes without a migration, or the other way round.
    with engine.connect() as connection:
        context = MigrationContext.configure(
            connection, opts={"compare_type": True, "compare_server_default": True}
        )
        differences = compare_metadata(context, Base.metadata)

    assert differences == []


def test_migration_0005_takes_each_ride_ftp_from_its_stored_payload(
    migrated_database: str, engine: Engine
) -> None:
    # The activities already in the database were stored before the column
    # existed, and their payloads hold the FTP Intervals.icu used.
    command.downgrade(alembic_config(migrated_database), "0004")
    payloads = {
        "with": '{"icu_ftp": 250}',
        "null": '{"icu_ftp": null}',
        "absent": "{}",
        "not a number": '{"icu_ftp": "n/a"}',
    }
    with engine.begin() as connection:
        athlete_id = uuid.uuid7()
        connection.execute(
            text("insert into athlete (id, name) values (:id, 'Test Athlete')"), {"id": athlete_id}
        )
        for name, payload in payloads.items():
            connection.execute(
                text(
                    "insert into activity (id, athlete_id, intervals_id, sport, type, start_time, "
                    "local_date, raw) values (:id, :athlete, :name, 'bike', 'VirtualRide', now(), "
                    "current_date, cast(:raw as jsonb))"
                ),
                {"id": uuid.uuid7(), "athlete": athlete_id, "name": name, "raw": payload},
            )

    command.upgrade(alembic_config(migrated_database), "head")

    with engine.connect() as connection:
        rows = connection.execute(text("select intervals_id, intervals_ftp from activity")).all()
    stored = {row.intervals_id: row.intervals_ftp for row in rows}
    assert stored == {"with": 250, "null": None, "absent": None, "not a number": None}
