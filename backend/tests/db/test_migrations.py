import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine, inspect

from app.db.base import Base
from tests.db.conftest import alembic_config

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
