import uuid
from collections.abc import Sequence
from typing import get_args

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine, column, func, inspect, select, table, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import Base
from app.ingestion.garmin import Outcome
from app.words.languages import LANGUAGES
from tests.conftest import alembic_config
from tests.db.test_plan import a_change, a_stored_plan

# Every test here gets a schema migrated for it alone, the drift check included.
pytestmark = [pytest.mark.db, pytest.mark.fresh_schema]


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
        "sports": ("TEXT[]", False),
        "hr_weighting": ("DOUBLE PRECISION", True),
        "hot_from_c": ("SMALLINT", True),
        "altitude_from_m": ("SMALLINT", True),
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


def _store_activities_at_0009(engine: Engine) -> None:
    """Five activities as revision 0009 holds them: made-up values."""
    rows: dict[str, dict[str, float | None]] = {
        # A ride with a load of ours, worked out with Intervals.icu's FTP.
        "with a load": {"load": 61.5, "intervals_ftp": 231},
        # Intervals.icu recorded an FTP, and there is no load of ours.
        "without a load": {"load": None, "intervals_ftp": 231},
        "with neither": {"load": None, "intervals_ftp": None},
        # A load next to an FTP that is none. The pass never stored such a row,
        # and the upgrade must still work if one is there.
        "with a load and an FTP of zero": {"load": 61.5, "intervals_ftp": 0},
        "with a load and an FTP below zero": {"load": 61.5, "intervals_ftp": -5},
    }
    with engine.begin() as connection:
        athlete_id = uuid.uuid7()
        connection.execute(
            text("insert into athlete (id, name) values (:id, 'Test Athlete')"), {"id": athlete_id}
        )
        for name, values in rows.items():
            connection.execute(
                text(
                    "insert into activity (id, athlete_id, intervals_id, sport, type, start_time, "
                    "local_date, raw, load, intervals_ftp) values (:id, :athlete, :name, 'bike', "
                    "'VirtualRide', now(), current_date, '{}', :load, :intervals_ftp)"
                ),
                {"id": uuid.uuid7(), "athlete": athlete_id, "name": name, **values},
            )


def test_migration_0010_keeps_the_ftp_each_stored_load_was_worked_out_with(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0009")
    _store_activities_at_0009(engine)

    command.upgrade(alembic_config(migrated_database), "0010")

    with engine.connect() as connection:
        rows = connection.execute(
            text("select intervals_id, load, load_ftp, load_ftp_source from activity")
        ).all()
    stored = {row.intervals_id: (row.load, row.load_ftp, row.load_ftp_source) for row in rows}
    assert stored == {
        "with a load": (61.5, 231, "intervals"),
        "without a load": (None, None, None),
        "with neither": (None, None, None),
        # They keep their load, and get neither column: no FTP is behind it.
        "with a load and an FTP of zero": (61.5, None, None),
        "with a load and an FTP below zero": (61.5, None, None),
    }


def _activity_table(engine: Engine) -> tuple[object, ...]:
    inspector = inspect(engine)
    with engine.connect() as connection:
        rows = connection.execute(text("select * from activity order by id")).all()
    return (
        [
            (column["name"], str(column["type"]), column["nullable"])
            for column in inspector.get_columns("activity")
        ],
        sorted(
            (check["name"], check["sqltext"])
            for check in inspector.get_check_constraints("activity")
        ),
        [tuple(row) for row in rows],
    )


def test_downgrade_from_0010_leaves_the_activity_table_as_it_was(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0009")
    _store_activities_at_0009(engine)
    before = _activity_table(engine)

    command.upgrade(alembic_config(migrated_database), "0010")
    command.downgrade(alembic_config(migrated_database), "0009")

    assert _activity_table(engine) == before


def test_migration_0011_leaves_a_stored_sync_state_without_a_refusal(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0010")
    with engine.begin() as connection:
        athlete_id = uuid.uuid7()
        connection.execute(
            text("insert into athlete (id, name) values (:id, 'Test Athlete')"), {"id": athlete_id}
        )
        # A sync refused before the counts were kept: the sentence alone.
        connection.execute(
            text(
                "insert into sync_state (athlete_id, last_failed_at, last_error) "
                "values (:id, now(), 'A refusal from before 0011.')"
            ),
            {"id": athlete_id},
        )

    command.upgrade(alembic_config(migrated_database), "0011")

    with engine.connect() as connection:
        row = connection.execute(text("select last_error, last_refusal from sync_state")).one()
    assert (row.last_error, row.last_refusal) == ("A refusal from before 0011.", None)


def test_downgrade_from_0011_removes_the_refusal(migrated_database: str, engine: Engine) -> None:
    command.downgrade(alembic_config(migrated_database), "0010")

    columns = {column["name"] for column in inspect(engine).get_columns("sync_state")}
    assert "last_refusal" not in columns
    assert "last_error" in columns


PLANNING_TABLES = ["availability_override", "availability_window", "goal", "planning_setting"]


def _store_rows_at_0011(engine: Engine) -> None:
    """An athlete with a threshold and an activity, as revision 0011 holds them: made up."""
    with engine.begin() as connection:
        athlete_id = uuid.uuid7()
        connection.execute(
            text("insert into athlete (id, name) values (:id, 'Test Athlete')"), {"id": athlete_id}
        )
        connection.execute(
            text(
                "insert into threshold (id, athlete_id, sport, kind, value, source, valid_from, "
                "confirmed_at) values (:id, :athlete, 'bike', 'ftp', 250, 'manual', "
                "current_date, now())"
            ),
            {"id": uuid.uuid7(), "athlete": athlete_id},
        )
        connection.execute(
            text(
                "insert into activity (id, athlete_id, intervals_id, sport, type, start_time, "
                "local_date, raw) values (:id, :athlete, 'i100001', 'bike', 'VirtualRide', now(), "
                "current_date, '{}')"
            ),
            {"id": uuid.uuid7(), "athlete": athlete_id},
        )


def _stored_rows(engine: Engine) -> dict[str, int]:
    names = ["athlete", "threshold", "activity", *PLANNING_TABLES]
    present = set(inspect(engine).get_table_names())
    with engine.connect() as connection:
        return {
            name: connection.execute(select(func.count()).select_from(table(name))).scalar_one()
            for name in names
            if name in present
        }


def test_migration_0012_adds_the_planning_tables_empty_beside_stored_rows(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0011")
    _store_rows_at_0011(engine)

    command.upgrade(alembic_config(migrated_database), "head")

    assert _stored_rows(engine) == {
        "athlete": 1,
        "threshold": 1,
        "activity": 1,
        "availability_override": 0,
        "availability_window": 0,
        "goal": 0,
        "planning_setting": 0,
    }


def test_downgrade_from_0012_removes_the_planning_tables_and_upgrade_works_again(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0011")
    _store_rows_at_0011(engine)
    command.upgrade(alembic_config(migrated_database), "head")

    command.downgrade(alembic_config(migrated_database), "0011")

    assert _stored_rows(engine) == {"athlete": 1, "threshold": 1, "activity": 1}

    command.upgrade(alembic_config(migrated_database), "head")

    assert set(PLANNING_TABLES) <= set(inspect(engine).get_table_names())


def _planning_rows(engine: Engine) -> list[tuple[object, ...]]:
    with engine.connect() as connection:
        return [
            tuple(row)
            for row in connection.execute(
                text(
                    "select max_sessions_per_day, weekly_minutes_max, long_ride_day, rest_day, "
                    "easy_rides, created_at, updated_at from planning_setting"
                )
            )
        ]


def _store_a_planning_row_at_0012(engine: Engine) -> None:
    """An athlete with saved limits and preferences, as revision 0012 holds them: made up."""
    with engine.begin() as connection:
        athlete_id = uuid.uuid7()
        connection.execute(
            text("insert into athlete (id, name) values (:id, 'Test Athlete')"), {"id": athlete_id}
        )
        connection.execute(
            text(
                "insert into planning_setting (id, athlete_id, max_sessions_per_day, "
                "weekly_minutes_max, long_ride_day, rest_day, easy_rides) values "
                "(:id, :athlete, 1, 600, 'sat', 'mon', 'outdoor')"
            ),
            {"id": uuid.uuid7(), "athlete": athlete_id},
        )


def test_migration_0013_adds_an_empty_methodology_choice_and_changes_no_row(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0012")
    _store_a_planning_row_at_0012(engine)
    before = _planning_rows(engine)

    command.upgrade(alembic_config(migrated_database), "head")

    columns = {
        column["name"]: (column["type"].compile(dialect=engine.dialect), column["nullable"])
        for column in inspect(engine).get_columns("planning_setting")
    }
    assert columns["methodology_id"] == ("TEXT", True)
    # No foreign key: the methodologies are files, not rows.
    assert inspect(engine).get_foreign_keys("planning_setting") == [
        {
            "name": "fk_planning_setting_athlete_id_athlete",
            "constrained_columns": ["athlete_id"],
            "referred_schema": None,
            "referred_table": "athlete",
            "referred_columns": ["id"],
            "options": {"ondelete": "CASCADE"},
            "comment": None,
        }
    ]
    assert _planning_rows(engine) == before
    with engine.connect() as connection:
        assert connection.execute(
            text("select methodology_id from planning_setting")
        ).scalars().all() == [None]


def test_downgrade_from_0013_removes_the_choice_and_upgrade_works_again(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0012")
    _store_a_planning_row_at_0012(engine)
    before = _planning_rows(engine)
    command.upgrade(alembic_config(migrated_database), "head")
    with engine.begin() as connection:
        connection.execute(text("update planning_setting set methodology_id = 'made_up'"))

    command.downgrade(alembic_config(migrated_database), "0012")

    columns = {column["name"] for column in inspect(engine).get_columns("planning_setting")}
    assert "methodology_id" not in columns
    # Every other column as it was, `updated_at` among them: nothing touched it.
    assert [row[:5] for row in _planning_rows(engine)] == [row[:5] for row in before]

    command.upgrade(alembic_config(migrated_database), "head")

    assert "methodology_id" in {
        column["name"] for column in inspect(engine).get_columns("planning_setting")
    }


PLAN_TABLES = ["plan", "plan_phase", "plan_week", "planned_session"]


def _store_rows_at_0013(engine: Engine) -> None:
    """An athlete with saved planning settings and an activity, as revision 0013 holds
    them: made up."""
    _store_a_planning_row_at_0012(engine)
    with engine.begin() as connection:
        connection.execute(text("update planning_setting set methodology_id = 'made_up'"))
        connection.execute(
            text(
                "insert into activity (id, athlete_id, intervals_id, sport, type, start_time, "
                "local_date, raw) select :id, id, 'i100001', 'bike', 'VirtualRide', now(), "
                "current_date, '{}' from athlete"
            ),
            {"id": uuid.uuid7()},
        )


def _plan_rows(engine: Engine) -> dict[str, int]:
    names = ["athlete", "activity", "planning_setting", *PLAN_TABLES]
    present = set(inspect(engine).get_table_names())
    with engine.connect() as connection:
        return {
            name: connection.execute(select(func.count()).select_from(table(name))).scalar_one()
            for name in names
            if name in present
        }


def test_migration_0014_adds_the_plan_tables_empty_beside_stored_rows(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0013")
    _store_rows_at_0013(engine)
    before = _planning_rows(engine)

    command.upgrade(alembic_config(migrated_database), "0014")

    assert _plan_rows(engine) == {
        "athlete": 1,
        "activity": 1,
        "planning_setting": 1,
        "plan": 0,
        "plan_phase": 0,
        "plan_week": 0,
        "planned_session": 0,
    }
    assert _planning_rows(engine) == before


def test_downgrade_from_0014_removes_the_plan_tables_and_upgrade_works_again(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0013")
    _store_rows_at_0013(engine)
    command.upgrade(alembic_config(migrated_database), "0014")

    command.downgrade(alembic_config(migrated_database), "0013")

    assert not set(PLAN_TABLES) & set(inspect(engine).get_table_names())
    assert _plan_rows(engine) == {"athlete": 1, "activity": 1, "planning_setting": 1}

    command.upgrade(alembic_config(migrated_database), "0014")

    assert set(PLAN_TABLES) <= set(inspect(engine).get_table_names())


PUBLISHED_COLUMNS = {
    "remote_event_id": ("BIGINT", True),
    "published_hash": ("TEXT", True),
    "published_at": ("TIMESTAMP WITH TIME ZONE", True),
    "remote_seconds": ("INTEGER", True),
    "remote_load": ("INTEGER", True),
}


def _store_a_planned_session_at_0014(engine: Engine) -> None:
    """A plan of one week with one session, as revision 0014 holds them: made up."""
    with engine.begin() as connection:
        athlete_id, plan_id, week_id = uuid.uuid7(), uuid.uuid7(), uuid.uuid7()
        connection.execute(
            text("insert into athlete (id, name) values (:id, 'Test Athlete')"), {"id": athlete_id}
        )
        # 1 February 2027 is a Monday.
        connection.execute(
            text(
                "insert into plan (id, athlete_id, made_at, week_start, methodology_id, "
                "methodology_hash, parameters) values (:id, :athlete, now(), '2027-02-01', "
                "'made_up', :hash, '{}')"
            ),
            {"id": plan_id, "athlete": athlete_id, "hash": "0123456789abcdef" * 4},
        )
        connection.execute(
            text(
                "insert into plan_week (id, plan_id, week_start, phase, kind, planned_days, "
                "target_load, set_by) values (:id, :plan, '2027-02-01', 'base', 'build', 7, "
                "420, 'progression')"
            ),
            {"id": week_id, "plan": plan_id},
        )
        connection.execute(
            text(
                "insert into planned_session (id, plan_week_id, local_date, start_time, sport, "
                "environment, template_id, title, is_key, reason, category, steps, seconds, "
                "planned_load, time_in_zones, snapshot) values (:id, :week, '2027-02-03', "
                "'06:30', 'bike', 'trainer', 'made_up_easy', 'Made-up easy ride', false, 'fill', "
                "'low', '[]', 2700, 38.5, '{}', '{}')"
            ),
            {"id": uuid.uuid7(), "week": week_id},
        )


def _planned_session_rows(engine: Engine) -> list[tuple[object, ...]]:
    with engine.connect() as connection:
        return [
            tuple(row)
            for row in connection.execute(
                text(
                    "select id, plan_week_id, local_date, start_time, sport, environment, "
                    "template_id, level, title, is_key, reason, category, steps, seconds, "
                    "planned_load, time_in_zones, snapshot, created_at from planned_session"
                )
            )
        ]


def test_migration_0015_adds_the_published_columns_empty_and_changes_no_row(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0014")
    _store_a_planned_session_at_0014(engine)
    before = _planned_session_rows(engine)

    command.upgrade(alembic_config(migrated_database), "0015")

    columns = {
        column["name"]: (column["type"].compile(dialect=engine.dialect), column["nullable"])
        for column in inspect(engine).get_columns("planned_session")
    }
    assert {name: columns[name] for name in PUBLISHED_COLUMNS} == PUBLISHED_COLUMNS
    assert _planned_session_rows(engine) == before
    with engine.connect() as connection:
        assert connection.execute(
            text(
                "select remote_event_id, published_hash, published_at, remote_seconds, "
                "remote_load from planned_session"
            )
        ).all() == [(None, None, None, None, None)]


def test_downgrade_from_0015_removes_the_published_columns_and_upgrade_works_again(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0014")
    _store_a_planned_session_at_0014(engine)
    before = _planned_session_rows(engine)
    checks_before = {
        check["name"] for check in inspect(engine).get_check_constraints("planned_session")
    }
    command.upgrade(alembic_config(migrated_database), "0015")

    command.downgrade(alembic_config(migrated_database), "0014")

    inspector = inspect(engine)
    columns = {column["name"] for column in inspector.get_columns("planned_session")}
    assert not columns & PUBLISHED_COLUMNS.keys()
    assert {
        check["name"] for check in inspector.get_check_constraints("planned_session")
    } == checks_before
    assert _planned_session_rows(engine) == before

    command.upgrade(alembic_config(migrated_database), "0015")

    columns = {column["name"] for column in inspect(engine).get_columns("planned_session")}
    assert PUBLISHED_COLUMNS.keys() <= columns


def _athlete_rows(engine: Engine) -> list[tuple[object, ...]]:
    with engine.connect() as connection:
        return [
            tuple(row)
            for row in connection.execute(
                text(
                    "select id, name, timezone, intervals_athlete_id, created_at, updated_at "
                    "from athlete"
                )
            )
        ]


def _store_an_athlete_at_0015(engine: Engine) -> None:
    """An athlete as revision 0015 holds one: made up."""
    with engine.begin() as connection:
        connection.execute(
            text(
                "insert into athlete (id, name, timezone, intervals_athlete_id) "
                "values (:id, 'Test Athlete', 'Europe/Lisbon', 'i0001')"
            ),
            {"id": uuid.uuid7()},
        )


def test_migration_0016_gives_the_stored_athlete_the_bike_alone_and_changes_nothing_else(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0015")
    _store_an_athlete_at_0015(engine)
    before = _athlete_rows(engine)

    command.upgrade(alembic_config(migrated_database), "0016")

    assert _athlete_rows(engine) == before
    with engine.connect() as connection:
        assert connection.execute(text("select sports from athlete")).scalars().all() == [["bike"]]


def test_downgrade_from_0016_removes_the_sports_and_upgrade_works_again(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0015")
    _store_an_athlete_at_0015(engine)
    before = _athlete_rows(engine)
    checks_before = {check["name"] for check in inspect(engine).get_check_constraints("athlete")}
    command.upgrade(alembic_config(migrated_database), "0016")

    command.downgrade(alembic_config(migrated_database), "0015")

    inspector = inspect(engine)
    assert "sports" not in {column["name"] for column in inspector.get_columns("athlete")}
    assert {check["name"] for check in inspector.get_check_constraints("athlete")} == checks_before
    assert _athlete_rows(engine) == before

    command.upgrade(alembic_config(migrated_database), "0016")

    assert "sports" in {column["name"] for column in inspect(engine).get_columns("athlete")}


LONG_RUN_CHECKS = {
    "ck_planning_setting_long_run_day",
    "ck_planning_setting_long_run_not_rest",
    "ck_planning_setting_long_run_not_long_ride",
}


def test_migration_0017_adds_an_empty_long_run_day_and_changes_no_row(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0016")
    _store_a_planning_row_at_0012(engine)
    before = _planning_rows(engine)

    command.upgrade(alembic_config(migrated_database), "0017")

    inspector = inspect(engine)
    columns = {
        column["name"]: (column["type"].compile(dialect=engine.dialect), column["nullable"])
        for column in inspector.get_columns("planning_setting")
    }
    assert columns["long_run_day"] == ("TEXT", True)
    assert {
        check["name"] for check in inspector.get_check_constraints("planning_setting")
    } >= LONG_RUN_CHECKS
    assert _planning_rows(engine) == before
    with engine.connect() as connection:
        assert connection.execute(
            text("select long_run_day from planning_setting")
        ).scalars().all() == [None]


def test_downgrade_from_0017_removes_the_long_run_day_and_upgrade_works_again(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0016")
    _store_a_planning_row_at_0012(engine)
    before = _planning_rows(engine)
    checks_before = {
        check["name"] for check in inspect(engine).get_check_constraints("planning_setting")
    }
    command.upgrade(alembic_config(migrated_database), "0017")
    with engine.begin() as connection:
        connection.execute(text("update planning_setting set long_run_day = 'wed'"))

    command.downgrade(alembic_config(migrated_database), "0016")

    inspector = inspect(engine)
    assert "long_run_day" not in {
        column["name"] for column in inspector.get_columns("planning_setting")
    }
    assert {
        check["name"] for check in inspector.get_check_constraints("planning_setting")
    } == checks_before
    # Every other column as it was, `updated_at` among them: nothing touched it.
    assert _planning_rows(engine) == before

    command.upgrade(alembic_config(migrated_database), "0017")

    assert "long_run_day" in {
        column["name"] for column in inspect(engine).get_columns("planning_setting")
    }


def _store_activities_at_0017(engine: Engine) -> None:
    """Activities as revision 0017 holds them, with made-up payloads."""
    payloads = {
        "swim with both": '{"threshold_pace": 1.0869565217391304, "pace_load": 38.7}',
        "run with whole numbers": '{"threshold_pace": 4, "pace_load": 47}',
        "null": '{"threshold_pace": null, "pace_load": null}',
        "absent": "{}",
        "text": '{"threshold_pace": "1.2", "pace_load": "38"}',
        "true or false": '{"threshold_pace": true, "pace_load": false}',
        "a list or an object": '{"threshold_pace": [1.2], "pace_load": {"x": 1}}',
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
                    "local_date, raw) values (:id, :athlete, :name, 'swim', 'Swim', now(), "
                    "current_date, cast(:raw as jsonb))"
                ),
                {"id": uuid.uuid7(), "athlete": athlete_id, "name": name, "raw": payload},
            )


def test_migration_0018_takes_intervals_icus_threshold_pace_and_pace_load_from_the_payload(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0017")
    _store_activities_at_0017(engine)

    command.upgrade(alembic_config(migrated_database), "0018")

    with engine.connect() as connection:
        rows = connection.execute(
            text(
                "select intervals_id, intervals_threshold_pace, intervals_pace_load, load_pace, "
                "load_pace_source from activity"
            )
        ).all()
    stored = {row.intervals_id: tuple(row)[1:] for row in rows}
    # Only JSON numbers, as they were sent; no load of ours, so no pace behind one.
    assert stored == {
        "swim with both": (1.0869565217391304, 38.7, None, None),
        "run with whole numbers": (4.0, 47.0, None, None),
        "null": (None, None, None, None),
        "absent": (None, None, None, None),
        "text": (None, None, None, None),
        "true or false": (None, None, None, None),
        "a list or an object": (None, None, None, None),
    }


def test_downgrade_from_0018_leaves_the_activity_table_as_it_was(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0017")
    _store_activities_at_0017(engine)
    before = _activity_table(engine)

    command.upgrade(alembic_config(migrated_database), "0018")
    command.downgrade(alembic_config(migrated_database), "0017")

    assert _activity_table(engine) == before


def _add_a_session(engine: Engine, sport: str, environment: str) -> None:
    """One more made-up session in the week `_store_a_planned_session_at_0014` stored."""
    with engine.begin() as connection:
        week_id = connection.execute(text("select id from plan_week")).scalar_one()
        connection.execute(
            text(
                "insert into planned_session (id, plan_week_id, local_date, start_time, sport, "
                "environment, template_id, title, is_key, reason, category, steps, seconds, "
                "planned_load, time_in_zones, snapshot) values (:id, :week, '2027-02-04', "
                "'18:30', :sport, :environment, 'made_up_easy', 'Made-up easy session', false, "
                "'fill', 'low', '[]', 1800, 20.0, '{}', '{}')"
            ),
            {"id": uuid.uuid7(), "week": week_id, "sport": sport, "environment": environment},
        )


def _session_checks(engine: Engine) -> dict[str, str]:
    return {
        check["name"]: check["sqltext"]
        for check in inspect(engine).get_check_constraints("planned_session")
        if check["name"] in ("ck_planned_session_sport", "ck_planned_session_environment")
    }


def test_migration_0019_takes_every_sport_and_environment_and_changes_no_row(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0018")
    _store_a_planned_session_at_0014(engine)
    with pytest.raises(IntegrityError):
        _add_a_session(engine, "run", "treadmill")
    before = _planned_session_rows(engine)

    command.upgrade(alembic_config(migrated_database), "0019")

    assert _planned_session_rows(engine) == before
    for sport, environment in (
        ("run", "outdoor"),
        ("run", "treadmill"),
        ("swim", "pool"),
        ("swim", "open_water"),
    ):
        _add_a_session(engine, sport, environment)
    with pytest.raises(IntegrityError):
        _add_a_session(engine, "walk", "outdoor")
    with pytest.raises(IntegrityError):
        _add_a_session(engine, "run", "track")


def test_downgrade_from_0019_puts_the_bike_checks_back_and_upgrade_works_again(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0018")
    _store_a_planned_session_at_0014(engine)
    before = _planned_session_rows(engine)
    checks_before = _session_checks(engine)
    command.upgrade(alembic_config(migrated_database), "0019")

    command.downgrade(alembic_config(migrated_database), "0018")

    assert _session_checks(engine) == checks_before
    assert _planned_session_rows(engine) == before
    with pytest.raises(IntegrityError):
        _add_a_session(engine, "swim", "pool")

    command.upgrade(alembic_config(migrated_database), "0019")

    _add_a_session(engine, "swim", "pool")


def test_downgrade_from_0019_is_refused_while_a_run_is_stored(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0018")
    _store_a_planned_session_at_0014(engine)
    command.upgrade(alembic_config(migrated_database), "0019")
    _add_a_session(engine, "run", "outdoor")
    before = _planned_session_rows(engine)

    # A stored plan is never changed or deleted to make room for the old checks.
    with pytest.raises(IntegrityError):
        command.downgrade(alembic_config(migrated_database), "0018")

    assert _planned_session_rows(engine) == before


HEART_RATE_COLUMNS = (
    "intervals_hr_load",
    "intervals_lthr",
    "intervals_max_hr",
    "intervals_resting_hr",
    "hr_time",
    "load_lthr",
    "load_max_hr",
    "load_rest_hr",
    "load_hr_source",
)


def _store_activities_at_0019(engine: Engine) -> None:
    """Activities as revision 0019 holds them, with made-up payloads."""
    payloads = {
        "all four": (
            '{"hr_load": 91.2, "lthr": 161, "athlete_max_hr": 188, "icu_resting_hr": 48.5}'
        ),
        "a long tail": (
            '{"hr_load": 0.30000000000000004, "lthr": 160.0, "athlete_max_hr": 190, '
            '"icu_resting_hr": 50}'
        ),
        "null": '{"hr_load": null, "lthr": null, "athlete_max_hr": null, "icu_resting_hr": null}',
        "absent": "{}",
        "text": '{"hr_load": "91", "lthr": "161", "athlete_max_hr": "188", "icu_resting_hr": "48"}',
        "true or false": (
            '{"hr_load": true, "lthr": false, "athlete_max_hr": true, "icu_resting_hr": false}'
        ),
        "a list or an object": (
            '{"hr_load": [91], "lthr": {"x": 1}, "athlete_max_hr": [188], '
            '"icu_resting_hr": {"y": 2}}'
        ),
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
                    "local_date, raw, load, load_pace, load_pace_source) values (:id, :athlete, "
                    ":name, 'run', 'Run', now(), current_date, cast(:raw as jsonb), 52.5, 250, "
                    "'ours')"
                ),
                {"id": uuid.uuid7(), "athlete": athlete_id, "name": name, "raw": payload},
            )


def test_migration_0020_takes_intervals_icus_heart_rate_figures_from_the_payload(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0019")
    _store_activities_at_0019(engine)

    command.upgrade(alembic_config(migrated_database), "0020")

    with engine.connect() as connection:
        rows = connection.execute(
            text(
                f"select intervals_id, load, load_pace, load_pace_source, "  # noqa: S608
                f"{', '.join(HEART_RATE_COLUMNS)} from activity"
            )
        ).all()
        weighting = connection.execute(text("select hr_weighting from athlete")).scalar_one()
    stored = {row.intervals_id: tuple(row)[1:] for row in rows}
    # Only JSON numbers, as they were sent. No time at each heart rate before the
    # pass, no heart-rate load of ours, and every load as it was.
    kept = (52.5, 250.0, "ours")
    empty = (None,) * 5
    assert stored == {
        "all four": (*kept, 91.2, 161.0, 188.0, 48.5, *empty),
        "a long tail": (*kept, 0.30000000000000004, 160.0, 190.0, 50.0, *empty),
        "null": (*kept, None, None, None, None, *empty),
        "absent": (*kept, None, None, None, None, *empty),
        "text": (*kept, None, None, None, None, *empty),
        "true or false": (*kept, None, None, None, None, *empty),
        "a list or an object": (*kept, None, None, None, None, *empty),
    }
    assert weighting is None


def test_downgrade_from_0020_leaves_the_tables_as_they_were_and_upgrade_works_again(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0019")
    _store_activities_at_0019(engine)
    before = _activity_table(engine)
    athletes_before = _athlete_rows(engine)
    checks_before = {check["name"] for check in inspect(engine).get_check_constraints("athlete")}

    command.upgrade(alembic_config(migrated_database), "0020")
    command.downgrade(alembic_config(migrated_database), "0019")

    inspector = inspect(engine)
    assert _activity_table(engine) == before
    assert "hr_weighting" not in {column["name"] for column in inspector.get_columns("athlete")}
    assert {check["name"] for check in inspector.get_check_constraints("athlete")} == checks_before
    assert _athlete_rows(engine) == athletes_before

    command.upgrade(alembic_config(migrated_database), "0020")

    assert set(HEART_RATE_COLUMNS) <= {
        column["name"] for column in inspect(engine).get_columns("activity")
    }


def test_the_plan_tables_are_found_by_the_indexes_their_reads_use(engine: Engine) -> None:
    inspector = inspect(engine)

    assert {
        (index["name"], tuple(index["column_names"])) for index in inspector.get_indexes("plan")
    } == {
        ("ix_plan_athlete_id_made_at", ("athlete_id", "made_at", "id")),
        ("ix_plan_athlete_id_week_start", ("athlete_id", "week_start")),
    }
    assert {
        (index["name"], tuple(index["column_names"]))
        for index in inspector.get_indexes("planned_session")
    } == {("ix_planned_session_plan_week_id", ("plan_week_id",))}
    assert {
        (index["name"], tuple(index["column_names"]))
        for index in inspector.get_indexes("plan_change")
    } == {("ix_plan_change_plan_id_made_at", ("plan_id", "made_at"))}


# --- migration 0023: a session's origin, lock and status, and plan_change ---------------------

EDIT_COLUMNS = {
    "origin": ("TEXT", False),
    "locked": ("BOOLEAN", False),
    "status": ("TEXT", False),
}


def test_migration_0023_gives_a_stored_session_the_engine_no_lock_and_planned(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0022")
    _store_a_planned_session_at_0014(engine)
    before = _planned_session_rows(engine)

    command.upgrade(alembic_config(migrated_database), "0023")

    inspector = inspect(engine)
    columns = {
        column["name"]: (column["type"].compile(dialect=engine.dialect), column["nullable"])
        for column in inspector.get_columns("planned_session")
    }
    assert {name: columns[name] for name in EDIT_COLUMNS} == EDIT_COLUMNS
    assert _planned_session_rows(engine) == before
    with engine.connect() as connection:
        assert connection.execute(
            text("select origin, locked, status from planned_session")
        ).all() == [("engine", False, "planned")]
        assert connection.execute(text("select count(*) from plan_change")).scalar_one() == 0


def test_downgrade_from_0023_removes_them_and_upgrade_works_again(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0022")
    _store_a_planned_session_at_0014(engine)
    before = _planned_session_rows(engine)
    checks_before = {
        check["name"] for check in inspect(engine).get_check_constraints("planned_session")
    }
    command.upgrade(alembic_config(migrated_database), "0023")

    command.downgrade(alembic_config(migrated_database), "0022")

    inspector = inspect(engine)
    assert "plan_change" not in inspector.get_table_names()
    columns = {column["name"] for column in inspector.get_columns("planned_session")}
    assert not columns & EDIT_COLUMNS.keys()
    assert {
        check["name"] for check in inspector.get_check_constraints("planned_session")
    } == checks_before
    assert _planned_session_rows(engine) == before

    command.upgrade(alembic_config(migrated_database), "0023")

    inspector = inspect(engine)
    assert "plan_change" in inspector.get_table_names()
    assert EDIT_COLUMNS.keys() <= {
        column["name"] for column in inspector.get_columns("planned_session")
    }


def _plan_week_rows(engine: Engine) -> list[tuple[object, ...]]:
    with engine.connect() as connection:
        return [tuple(row) for row in connection.execute(text("select * from plan_week"))]


def _set_by(engine: Engine, value: str) -> None:
    """The stored week's target set by `value`: a made-up change to try the check."""
    with engine.begin() as connection:
        connection.execute(text("update plan_week set set_by = :value"), {"value": value})


def _plan_week_set_by_check(engine: Engine) -> str:
    return next(
        check["sqltext"]
        for check in inspect(engine).get_check_constraints("plan_week")
        if check["name"] == "ck_plan_week_set_by"
    )


def test_migration_0024_takes_a_target_set_in_a_brief_and_changes_no_row(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0023")
    _store_a_planned_session_at_0014(engine)
    with pytest.raises(IntegrityError):
        _set_by(engine, "brief")
    before = _plan_week_rows(engine)

    command.upgrade(alembic_config(migrated_database), "0024")

    assert _plan_week_rows(engine) == before
    _set_by(engine, "brief")
    with pytest.raises(IntegrityError):
        _set_by(engine, "chance")


def test_downgrade_from_0024_puts_the_check_of_0014_back_and_upgrade_works_again(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0023")
    _store_a_planned_session_at_0014(engine)
    before = _plan_week_rows(engine)
    check_before = _plan_week_set_by_check(engine)
    command.upgrade(alembic_config(migrated_database), "0024")

    command.downgrade(alembic_config(migrated_database), "0023")

    assert _plan_week_set_by_check(engine) == check_before
    assert _plan_week_rows(engine) == before
    with pytest.raises(IntegrityError):
        _set_by(engine, "brief")

    command.upgrade(alembic_config(migrated_database), "0024")

    _set_by(engine, "brief")


def test_downgrade_from_0024_is_refused_while_a_week_set_in_a_brief_is_stored(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0023")
    _store_a_planned_session_at_0014(engine)
    command.upgrade(alembic_config(migrated_database), "0024")
    _set_by(engine, "brief")
    before = _plan_week_rows(engine)

    # A stored plan is never changed or deleted to make room for the old check.
    with pytest.raises(IntegrityError):
        command.downgrade(alembic_config(migrated_database), "0023")

    assert _plan_week_rows(engine) == before


# --- migration 0025: the coach's conversations --------------------------------------------

CONVERSATION_TABLES = ("conversation", "conversation_message")


def test_migration_0025_adds_the_conversation_tables_empty_beside_stored_rows(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0024")
    with engine.begin() as connection:
        connection.execute(
            text("insert into athlete (id, name) values (:id, 'Test Athlete')"),
            {"id": uuid.uuid7()},
        )
    athletes_before = _athlete_rows(engine)

    command.upgrade(alembic_config(migrated_database), "0025")

    with engine.connect() as connection:
        for name in CONVERSATION_TABLES:
            count = connection.execute(text(f"select count(*) from {name}")).scalar_one()  # noqa: S608
            assert count == 0, name
    assert _athlete_rows(engine) == athletes_before


def test_downgrade_from_0025_removes_the_conversation_tables_and_upgrade_works_again(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0024")
    tables_before = set(inspect(engine).get_table_names())

    command.upgrade(alembic_config(migrated_database), "0025")
    command.downgrade(alembic_config(migrated_database), "0024")

    assert set(inspect(engine).get_table_names()) == tables_before

    command.upgrade(alembic_config(migrated_database), "0025")

    assert set(CONVERSATION_TABLES) <= set(inspect(engine).get_table_names())


def test_the_conversation_tables_are_found_by_the_keys_their_reads_use(engine: Engine) -> None:
    inspector = inspect(engine)

    assert {
        (index["name"], tuple(index["column_names"]))
        for index in inspector.get_indexes("conversation")
    } == {("ix_conversation_athlete_id_started_at", ("athlete_id", "started_at", "id"))}
    assert {
        (unique["name"], tuple(unique["column_names"]))
        for unique in inspector.get_unique_constraints("conversation_message")
    } == {
        ("uq_conversation_message_conversation_id_seq", ("conversation_id", "seq")),
        ("uq_conversation_message_conversation_id_client_id", ("conversation_id", "client_id")),
    }


def test_migration_0025_lets_a_conversation_start_untitled_and_holds_a_title_to_60(
    engine: Engine,
) -> None:
    checks = {
        check["name"]: check["sqltext"]
        for check in inspect(engine).get_check_constraints("conversation")
    }

    assert checks["ck_conversation_title"] == "char_length(title) <= 60"


# --- migration 0026: a triathlon's format and legs, room for the athlete's split ----------

GOAL_CHECKS_0026 = {
    "ck_goal_format",
    "ck_goal_swim_m",
    "ck_goal_bike_m",
    "ck_goal_run_m",
    "ck_goal_triathlon_format",
    "ck_goal_legs",
}


def _goal_rows(engine: Engine) -> list[tuple[object, ...]]:
    with engine.connect() as connection:
        return [
            tuple(row)
            for row in connection.execute(
                text(
                    "select id, athlete_id, type, name, discipline, sports, event_date, "
                    "distance_m, duration_s, target_s, priority, status, created_at, updated_at "
                    "from goal order by id"
                )
            )
        ]


def _store_a_cycling_event_at_0025(engine: Engine) -> uuid.UUID:
    """An athlete with a cycling event, as revision 0025 holds one: made up."""
    athlete_id = uuid.uuid7()
    with engine.begin() as connection:
        connection.execute(
            text("insert into athlete (id, name) values (:id, 'Test Athlete')"), {"id": athlete_id}
        )
        connection.execute(
            text(
                "insert into goal (id, athlete_id, type, name, discipline, sports, event_date, "
                "distance_m, duration_s, priority, status) values (:id, :athlete, 'event', "
                "'Made-up Gran Fondo', 'cycling', '{bike}', '2027-05-16', 120000, 19800, 'A', "
                "'active')"
            ),
            {"id": uuid.uuid7(), "athlete": athlete_id},
        )
    return athlete_id


def test_migration_0026_adds_the_format_legs_and_split_empty_and_changes_no_row(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0025")
    _store_a_cycling_event_at_0025(engine)
    _store_a_planning_row_at_0012(engine)
    goals_before = _goal_rows(engine)
    planning_before = _planning_rows(engine)

    command.upgrade(alembic_config(migrated_database), "0026")

    inspector = inspect(engine)
    goal_columns = {
        column["name"]: (column["type"].compile(dialect=engine.dialect), column["nullable"])
        for column in inspector.get_columns("goal")
    }
    assert {name: goal_columns[name] for name in ("format", "swim_m", "bike_m", "run_m")} == {
        "format": ("TEXT", True),
        "swim_m": ("INTEGER", True),
        "bike_m": ("INTEGER", True),
        "run_m": ("INTEGER", True),
    }
    split = {
        column["name"]: (column["type"].compile(dialect=engine.dialect), column["nullable"])
        for column in inspector.get_columns("planning_setting")
    }["split"]
    assert split == ("JSONB", True)
    assert {check["name"] for check in inspector.get_check_constraints("goal")} >= GOAL_CHECKS_0026
    assert "ck_planning_setting_split" in {
        check["name"] for check in inspector.get_check_constraints("planning_setting")
    }
    # The cycling event is as it was, `updated_at` among its columns, with no format or legs.
    assert _goal_rows(engine) == goals_before
    assert _planning_rows(engine) == planning_before
    with engine.connect() as connection:
        assert connection.execute(text("select format, swim_m, bike_m, run_m from goal")).all() == [
            (None, None, None, None)
        ]
        assert connection.execute(text("select split from planning_setting")).scalars().all() == [
            None
        ]


def _a_goal(engine: Engine, athlete_id: uuid.UUID, columns: str, values: str) -> None:
    """Insert a made-up goal with `columns` set to `values` beside an event's other fields."""
    # Every value is a test's own made-up literal.
    statement = (
        "insert into goal (id, athlete_id, type, name, sports, event_date, distance_m, "  # noqa: S608
        f"priority, status, {columns}) values (:id, :athlete, 'event', 'Made-up', "
        f"'{{bike}}', '2027-05-16', 51500, 'A', 'active', {values})"
    )
    with engine.begin() as connection:
        connection.execute(text(statement), {"id": uuid.uuid7(), "athlete": athlete_id})


@pytest.mark.parametrize(
    ("columns", "values", "constraint"),
    [
        # A cycling event with a format (and legs, so that only the format is at fault),
        # or with legs alone.
        (
            "discipline, format, swim_m, bike_m, run_m",
            "'cycling', 'olympic', 1500, 40000, 10000",
            "ck_goal_triathlon_format",
        ),
        (
            "discipline, swim_m, bike_m, run_m",
            "'cycling', 1500, 40000, 10000",
            "ck_goal_legs",
        ),
        # A triathlon with no format.
        ("discipline", "'triathlon'", "ck_goal_triathlon_format"),
        # A triathlon with a leg missing.
        (
            "discipline, format, swim_m, bike_m",
            "'triathlon', 'olympic', 1500, 40000",
            "ck_goal_legs",
        ),
        # A leg of 0.
        (
            "discipline, format, swim_m, bike_m, run_m",
            "'triathlon', 'custom', 0, 40000, 10000",
            "ck_goal_swim_m",
        ),
        (
            "discipline, format, swim_m, bike_m, run_m",
            "'triathlon', 'custom', 1500, 0, 10000",
            "ck_goal_bike_m",
        ),
        (
            "discipline, format, swim_m, bike_m, run_m",
            "'triathlon', 'custom', 1500, 40000, 0",
            "ck_goal_run_m",
        ),
        (
            "discipline, format, swim_m, bike_m, run_m",
            "'triathlon', 'ironman', 1500, 40000, 10000",
            "ck_goal_format",
        ),
    ],
)
def test_migration_0026_refuses_what_is_no_triathlon_or_no_single_sport_event(
    engine: Engine, columns: str, values: str, constraint: str
) -> None:
    athlete_id = _store_a_cycling_event_at_0025(engine)

    with pytest.raises(IntegrityError) as refused:
        _a_goal(engine, athlete_id, columns, values)

    assert constraint in str(refused.value)


def test_migration_0026_takes_a_triathlon_with_its_three_legs_and_a_goal_with_no_discipline(
    engine: Engine,
) -> None:
    athlete_id = _store_a_cycling_event_at_0025(engine)

    _a_goal(
        engine,
        athlete_id,
        "discipline, format, swim_m, bike_m, run_m",
        "'triathlon', 'olympic', 1500, 40000, 10000",
    )
    # A marker, whose discipline is null, with no format and no legs; since 0030 it
    # names its threshold and has a day and a block.
    with engine.begin() as connection:
        connection.execute(
            text(
                "insert into goal (id, athlete_id, type, name, sports, event_date, marker, "
                "focus_weeks, status) values (:id, :athlete, 'marker', '', '{bike}', "
                "'2027-02-21', 'ftp', 8, 'active')"
            ),
            {"id": uuid.uuid7(), "athlete": athlete_id},
        )

    with engine.connect() as connection:
        assert connection.execute(text("select count(*) from goal")).scalar_one() == 3


@pytest.mark.parametrize("split", ["'[]'", "'50'", "'\"bike\"'"])
def test_migration_0026_holds_the_split_to_an_object(engine: Engine, split: str) -> None:
    _store_a_planning_row_at_0012(engine)

    with pytest.raises(IntegrityError) as refused, engine.begin() as connection:
        connection.execute(text(f"update planning_setting set split = {split}::jsonb"))  # noqa: S608

    assert "ck_planning_setting_split" in str(refused.value)


def test_downgrade_from_0026_removes_them_and_upgrade_works_again(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0025")
    _store_a_cycling_event_at_0025(engine)
    _store_a_planning_row_at_0012(engine)
    goals_before = _goal_rows(engine)
    planning_before = _planning_rows(engine)
    goal_checks_before = {check["name"] for check in inspect(engine).get_check_constraints("goal")}
    planning_checks_before = {
        check["name"] for check in inspect(engine).get_check_constraints("planning_setting")
    }
    command.upgrade(alembic_config(migrated_database), "0026")
    with engine.begin() as connection:
        connection.execute(text("""update planning_setting set split = '{"bike": 100}'"""))

    command.downgrade(alembic_config(migrated_database), "0025")

    inspector = inspect(engine)
    assert not {"format", "swim_m", "bike_m", "run_m"} & {
        column["name"] for column in inspector.get_columns("goal")
    }
    assert "split" not in {column["name"] for column in inspector.get_columns("planning_setting")}
    assert {check["name"] for check in inspector.get_check_constraints("goal")} == (
        goal_checks_before
    )
    assert {check["name"] for check in inspector.get_check_constraints("planning_setting")} == (
        planning_checks_before
    )
    assert _goal_rows(engine) == goals_before
    assert _planning_rows(engine) == planning_before

    command.upgrade(alembic_config(migrated_database), "0026")

    assert {"format", "swim_m", "bike_m", "run_m"} <= {
        column["name"] for column in inspect(engine).get_columns("goal")
    }


# --- migration 0027: a B event's lighter days ----------------------------------------------


def _store_a_b_event_at_0026(engine: Engine) -> uuid.UUID:
    """An athlete with a B cycling event, as revision 0026 holds one: made up."""
    athlete_id = uuid.uuid7()
    with engine.begin() as connection:
        connection.execute(
            text("insert into athlete (id, name) values (:id, 'Test Athlete')"), {"id": athlete_id}
        )
        connection.execute(
            text(
                "insert into goal (id, athlete_id, type, name, discipline, sports, event_date, "
                "distance_m, priority, status) values (:id, :athlete, 'event', "
                "'Made-up Criterium', 'cycling', '{bike}', '2027-04-11', 60000, 'B', 'active')"
            ),
            {"id": uuid.uuid7(), "athlete": athlete_id},
        )
    return athlete_id


def _goal_rows_0026(engine: Engine) -> list[tuple[object, ...]]:
    """Every column of `goal` as revision 0026 has them."""
    with engine.connect() as connection:
        return [
            tuple(row)
            for row in connection.execute(
                text(
                    "select id, athlete_id, type, name, discipline, sports, format, swim_m, "
                    "bike_m, run_m, event_date, distance_m, duration_s, target_s, priority, "
                    "status, created_at, updated_at from goal order by id"
                )
            )
        ]


def test_migration_0027_adds_the_lighter_days_empty_and_changes_no_row(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0026")
    _store_a_b_event_at_0026(engine)
    before = _goal_rows_0026(engine)

    command.upgrade(alembic_config(migrated_database), "0027")

    inspector = inspect(engine)
    columns = {
        column["name"]: (column["type"].compile(dialect=engine.dialect), column["nullable"])
        for column in inspector.get_columns("goal")
    }
    assert columns["light_days"] == ("SMALLINT", True)
    assert "ck_goal_light_days" in {
        check["name"] for check in inspector.get_check_constraints("goal")
    }
    # The B event is as it was, `updated_at` among its columns, with no lighter days stored.
    assert _goal_rows_0026(engine) == before
    with engine.connect() as connection:
        assert connection.execute(text("select light_days from goal")).scalars().all() == [None]


@pytest.mark.parametrize(
    ("priority", "light_days"),
    [("B", 2), ("B", 6), ("A", 3), ("C", 4)],
)
def test_migration_0027_holds_the_lighter_days_to_3_to_5_on_a_b_event(
    engine: Engine, priority: str, light_days: int
) -> None:
    _store_a_b_event_at_0026(engine)

    with pytest.raises(IntegrityError) as refused, engine.begin() as connection:
        connection.execute(
            text("update goal set priority = :priority, light_days = :light_days"),
            {"priority": priority, "light_days": light_days},
        )

    assert "ck_goal_light_days" in str(refused.value)


@pytest.mark.parametrize(("priority", "light_days"), [("B", 3), ("B", 5), ("A", None)])
def test_migration_0027_takes_3_to_5_on_a_b_event_and_none_on_another(
    engine: Engine, priority: str, light_days: int | None
) -> None:
    _store_a_b_event_at_0026(engine)

    with engine.begin() as connection:
        connection.execute(
            text("update goal set priority = :priority, light_days = :light_days"),
            {"priority": priority, "light_days": light_days},
        )

    with engine.connect() as connection:
        assert connection.execute(text("select priority, light_days from goal")).one() == (
            priority,
            light_days,
        )


def test_downgrade_from_0027_removes_the_lighter_days_and_upgrade_works_again(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0026")
    _store_a_b_event_at_0026(engine)
    before = _goal_rows_0026(engine)
    checks_before = {check["name"] for check in inspect(engine).get_check_constraints("goal")}
    command.upgrade(alembic_config(migrated_database), "0027")
    with engine.begin() as connection:
        connection.execute(text("update goal set light_days = 4"))

    command.downgrade(alembic_config(migrated_database), "0026")

    inspector = inspect(engine)
    assert "light_days" not in {column["name"] for column in inspector.get_columns("goal")}
    assert {check["name"] for check in inspector.get_check_constraints("goal")} == checks_before
    assert _goal_rows_0026(engine) == before

    command.upgrade(alembic_config(migrated_database), "0027")

    assert "light_days" in {column["name"] for column in inspect(engine).get_columns("goal")}


# --- migration 0028: the athlete's double threshold days ----------------------------------


def test_migration_0028_adds_empty_double_days_and_changes_no_row(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0027")
    _store_a_planning_row_at_0012(engine)
    before = _planning_rows(engine)

    command.upgrade(alembic_config(migrated_database), "0028")

    assert _planning_rows(engine) == before
    with engine.connect() as connection:
        assert connection.execute(text("select double_days from planning_setting")).all() == [([],)]
    assert "ck_planning_setting_double_days" in {
        check["name"] for check in inspect(engine).get_check_constraints("planning_setting")
    }


@pytest.mark.parametrize("days", ["'{}'", """'{"tue": true}'""", "'\"tue\"'", "'null'"])
def test_migration_0028_holds_the_double_days_to_an_array(engine: Engine, days: str) -> None:
    _store_a_planning_row_at_0012(engine)

    with pytest.raises(IntegrityError) as refused, engine.begin() as connection:
        connection.execute(text(f"update planning_setting set double_days = {days}::jsonb"))  # noqa: S608

    assert "ck_planning_setting_double_days" in str(refused.value)


def test_downgrade_from_0028_removes_them_and_upgrade_works_again(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0027")
    _store_a_planning_row_at_0012(engine)
    planning_before = _planning_rows(engine)
    checks_before = {
        check["name"] for check in inspect(engine).get_check_constraints("planning_setting")
    }
    command.upgrade(alembic_config(migrated_database), "0028")
    with engine.begin() as connection:
        connection.execute(text("""update planning_setting set double_days = '["tue", "thu"]'"""))

    command.downgrade(alembic_config(migrated_database), "0027")

    inspector = inspect(engine)
    assert "double_days" not in {
        column["name"] for column in inspector.get_columns("planning_setting")
    }
    assert {check["name"] for check in inspector.get_check_constraints("planning_setting")} == (
        checks_before
    )
    assert _planning_rows(engine) == planning_before

    command.upgrade(alembic_config(migrated_database), "0028")

    assert "double_days" in {
        column["name"] for column in inspect(engine).get_columns("planning_setting")
    }


# --- migration 0030: a marker goal -----------------------------------------------------------

GOAL_CHECKS_0030 = {
    "ck_goal_marker",
    "ck_goal_marker_type",
    "ck_goal_marker_goal",
    "ck_goal_focus_weeks",
    "ck_goal_target_value",
}


def _goal_rows_0029(engine: Engine) -> list[tuple[object, ...]]:
    """Every column of `goal` as revision 0029 has them."""
    with engine.connect() as connection:
        return [
            tuple(row)
            for row in connection.execute(
                text(
                    "select id, athlete_id, type, name, discipline, sports, format, swim_m, "
                    "bike_m, run_m, event_date, distance_m, duration_s, target_s, priority, "
                    "light_days, status, created_at, updated_at from goal order by id"
                )
            )
        ]


def _store_a_marker_goal(engine: Engine, athlete_id: uuid.UUID) -> None:
    """A marker goal to raise the bike's FTP, as revision 0030 holds one: made up."""
    with engine.begin() as connection:
        connection.execute(
            text(
                "insert into goal (id, athlete_id, type, name, sports, event_date, marker, "
                "target_value, focus_weeks, status) values (:id, :athlete, 'marker', '', "
                "'{bike}', '2027-02-21', 'ftp', 265, 8, 'active')"
            ),
            {"id": uuid.uuid7(), "athlete": athlete_id},
        )


def test_migration_0030_adds_the_marker_target_and_block_empty_and_changes_no_row(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0029")
    _store_a_b_event_at_0026(engine)
    before = _goal_rows_0029(engine)

    command.upgrade(alembic_config(migrated_database), "0030")

    inspector = inspect(engine)
    columns = {
        column["name"]: (column["type"].compile(dialect=engine.dialect), column["nullable"])
        for column in inspector.get_columns("goal")
    }
    assert columns["marker"] == ("TEXT", True)
    assert columns["target_value"] == ("DOUBLE PRECISION", True)
    assert columns["focus_weeks"] == ("SMALLINT", True)
    assert {check["name"] for check in inspector.get_check_constraints("goal")} >= GOAL_CHECKS_0030
    # The B event is as it was, `updated_at` among its columns, with none of the three stored.
    assert _goal_rows_0029(engine) == before
    with engine.connect() as connection:
        assert connection.execute(
            text("select marker, target_value, focus_weeks from goal")
        ).all() == [(None, None, None)]


def test_downgrade_from_0030_removes_them_and_upgrade_works_again(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0029")
    _store_a_b_event_at_0026(engine)
    before = _goal_rows_0029(engine)
    checks_before = {check["name"] for check in inspect(engine).get_check_constraints("goal")}
    command.upgrade(alembic_config(migrated_database), "0030")

    command.downgrade(alembic_config(migrated_database), "0029")

    inspector = inspect(engine)
    assert {"marker", "target_value", "focus_weeks"}.isdisjoint(
        column["name"] for column in inspector.get_columns("goal")
    )
    assert {check["name"] for check in inspector.get_check_constraints("goal")} == checks_before
    assert _goal_rows_0029(engine) == before

    command.upgrade(alembic_config(migrated_database), "0030")

    assert "marker" in {column["name"] for column in inspect(engine).get_columns("goal")}


def test_downgrade_from_0030_is_refused_while_a_marker_goal_is_stored(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0029")
    athlete_id = _store_a_b_event_at_0026(engine)
    command.upgrade(alembic_config(migrated_database), "0030")
    _store_a_marker_goal(engine, athlete_id)
    before = _goal_rows_0029(engine)

    # A goal is never deleted to make room for the old schema.
    with pytest.raises(IntegrityError):
        command.downgrade(alembic_config(migrated_database), "0029")

    assert _goal_rows_0029(engine) == before
    with engine.connect() as connection:
        assert connection.execute(
            text("select marker, target_value, focus_weeks from goal where type = 'marker'")
        ).all() == [("ftp", 265.0, 8)]


# --- migration 0031: a phase's focus ----------------------------------------------------------

PLAN_PHASE_CHECKS_0031 = {"ck_plan_phase_focus", "ck_plan_phase_focus_base"}


def _store_a_plan_with_a_base_phase_at_0030(engine: Engine) -> uuid.UUID:
    """A plan with one base phase, as revision 0030 holds them: made up. Its id."""
    with engine.begin() as connection:
        athlete_id, plan_id = uuid.uuid7(), uuid.uuid7()
        connection.execute(
            text("insert into athlete (id, name) values (:id, 'Test Athlete')"), {"id": athlete_id}
        )
        # 1 February 2027 is a Monday.
        connection.execute(
            text(
                "insert into plan (id, athlete_id, made_at, week_start, methodology_id, "
                "methodology_hash, parameters) values (:id, :athlete, now(), '2027-02-01', "
                "'made_up', :hash, '{}')"
            ),
            {"id": plan_id, "athlete": athlete_id, "hash": "0123456789abcdef" * 4},
        )
        connection.execute(
            text(
                "insert into plan_phase (id, plan_id, name, first_day, last_day) values "
                "(:id, :plan, 'base', '2027-02-01', '2027-03-28')"
            ),
            {"id": uuid.uuid7(), "plan": plan_id},
        )
    return plan_id


def _plan_phase_rows_0030(engine: Engine) -> list[tuple[object, ...]]:
    """Every column of `plan_phase` as revision 0030 has them."""
    with engine.connect() as connection:
        return [
            tuple(row)
            for row in connection.execute(
                text(
                    "select id, plan_id, name, first_day, last_day, no_week_case, "
                    "no_week_broken, created_at from plan_phase order by id"
                )
            )
        ]


def _add_phase(engine: Engine, plan_id: uuid.UUID, name: str, focus: str | None) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                "insert into plan_phase (id, plan_id, name, first_day, last_day, focus) values "
                "(:id, :plan, :name, '2027-03-29', '2027-04-25', :focus)"
            ),
            {"id": uuid.uuid7(), "plan": plan_id, "name": name, "focus": focus},
        )


def test_migration_0031_adds_the_focus_empty_and_changes_no_row(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0030")
    _store_a_plan_with_a_base_phase_at_0030(engine)
    before = _plan_phase_rows_0030(engine)

    command.upgrade(alembic_config(migrated_database), "0031")

    inspector = inspect(engine)
    columns = {
        column["name"]: (column["type"].compile(dialect=engine.dialect), column["nullable"])
        for column in inspector.get_columns("plan_phase")
    }
    assert columns["focus"] == ("TEXT", True)
    checks = {check["name"] for check in inspector.get_check_constraints("plan_phase")}
    assert checks >= PLAN_PHASE_CHECKS_0031
    assert _plan_phase_rows_0030(engine) == before
    with engine.connect() as connection:
        assert connection.execute(text("select focus from plan_phase")).all() == [(None,)]


@pytest.mark.parametrize("focus", ["bike", "run", "swim"])
def test_since_0031_a_base_phase_holds_a_sports_focus(
    migrated_database: str, engine: Engine, focus: str
) -> None:
    command.downgrade(alembic_config(migrated_database), "0030")
    plan_id = _store_a_plan_with_a_base_phase_at_0030(engine)
    command.upgrade(alembic_config(migrated_database), "0031")

    _add_phase(engine, plan_id, "base", focus)

    with engine.connect() as connection:
        assert connection.execute(
            text("select focus from plan_phase where focus is not null")
        ).all() == [(focus,)]


@pytest.mark.parametrize(
    ("name", "focus", "check"),
    [
        ("build", "bike", "ck_plan_phase_focus_base"),
        ("taper", "run", "ck_plan_phase_focus_base"),
        ("base", "ski", "ck_plan_phase_focus"),
        ("base", "Bike", "ck_plan_phase_focus"),
    ],
)
def test_since_0031_a_focus_off_a_base_or_that_is_no_sport_is_refused(
    migrated_database: str, engine: Engine, name: str, focus: str, check: str
) -> None:
    command.downgrade(alembic_config(migrated_database), "0030")
    plan_id = _store_a_plan_with_a_base_phase_at_0030(engine)
    command.upgrade(alembic_config(migrated_database), "0031")

    with pytest.raises(IntegrityError, match=check):
        _add_phase(engine, plan_id, name, focus)


def test_downgrade_from_0031_removes_the_focus_and_upgrade_works_again(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0030")
    plan_id = _store_a_plan_with_a_base_phase_at_0030(engine)
    checks_before = {check["name"] for check in inspect(engine).get_check_constraints("plan_phase")}
    command.upgrade(alembic_config(migrated_database), "0031")
    _add_phase(engine, plan_id, "base", "bike")
    before = _plan_phase_rows_0030(engine)

    # A stored focus is lost with the column, and nothing is refused.
    command.downgrade(alembic_config(migrated_database), "0030")

    inspector = inspect(engine)
    assert "focus" not in {column["name"] for column in inspector.get_columns("plan_phase")}
    assert {check["name"] for check in inspector.get_check_constraints("plan_phase")} == (
        checks_before
    )
    assert _plan_phase_rows_0030(engine) == before

    command.upgrade(alembic_config(migrated_database), "0031")

    assert "focus" in {column["name"] for column in inspect(engine).get_columns("plan_phase")}


# --- migration 0032: a focus on a build phase too ---------------------------------------------

PLAN_PHASE_CHECKS_0032 = {"ck_plan_phase_focus", "ck_plan_phase_focus_phase"}


def _plan_phase_rows_0031(engine: Engine) -> list[tuple[object, ...]]:
    """Every column of `plan_phase` as revisions 0031 and 0032 have them."""
    with engine.connect() as connection:
        return [
            tuple(row)
            for row in connection.execute(
                text(
                    "select id, plan_id, name, first_day, last_day, no_week_case, "
                    "no_week_broken, focus, created_at from plan_phase order by id"
                )
            )
        ]


def _a_plan_at_0031_with_a_base_focus(migrated_database: str, engine: Engine) -> uuid.UUID:
    """A plan at revision 0031 with a plain base phase and a base phase with the bike's
    focus: made up. Its id."""
    command.downgrade(alembic_config(migrated_database), "0030")
    plan_id = _store_a_plan_with_a_base_phase_at_0030(engine)
    command.upgrade(alembic_config(migrated_database), "0031")
    _add_phase(engine, plan_id, "base", "bike")
    return plan_id


def test_migration_0032_swaps_the_check_and_changes_no_row(
    migrated_database: str, engine: Engine
) -> None:
    _a_plan_at_0031_with_a_base_focus(migrated_database, engine)
    before = _plan_phase_rows_0031(engine)

    command.upgrade(alembic_config(migrated_database), "0032")

    checks = {check["name"] for check in inspect(engine).get_check_constraints("plan_phase")}
    assert checks >= PLAN_PHASE_CHECKS_0032
    assert "ck_plan_phase_focus_base" not in checks
    assert _plan_phase_rows_0031(engine) == before


@pytest.mark.parametrize(("name", "focus"), [("base", "run"), ("build", "bike"), ("build", "swim")])
def test_since_0032_a_base_or_a_build_phase_holds_a_sports_focus(
    migrated_database: str, engine: Engine, name: str, focus: str
) -> None:
    command.downgrade(alembic_config(migrated_database), "0030")
    plan_id = _store_a_plan_with_a_base_phase_at_0030(engine)
    command.upgrade(alembic_config(migrated_database), "0032")

    _add_phase(engine, plan_id, name, focus)

    with engine.connect() as connection:
        assert connection.execute(
            text("select name, focus from plan_phase where focus is not null")
        ).all() == [(name, focus)]


@pytest.mark.parametrize(
    ("name", "focus", "check"),
    [
        ("peak", "bike", "ck_plan_phase_focus_phase"),
        ("taper", "run", "ck_plan_phase_focus_phase"),
        ("build", "ski", "ck_plan_phase_focus"),
        ("base", "Bike", "ck_plan_phase_focus"),
    ],
)
def test_since_0032_a_focus_on_a_peak_or_a_taper_or_that_is_no_sport_is_refused(
    migrated_database: str, engine: Engine, name: str, focus: str, check: str
) -> None:
    command.downgrade(alembic_config(migrated_database), "0030")
    plan_id = _store_a_plan_with_a_base_phase_at_0030(engine)
    command.upgrade(alembic_config(migrated_database), "0032")

    with pytest.raises(IntegrityError, match=check):
        _add_phase(engine, plan_id, name, focus)


def test_downgrade_from_0032_puts_the_old_check_back_and_upgrade_works_again(
    migrated_database: str, engine: Engine
) -> None:
    _a_plan_at_0031_with_a_base_focus(migrated_database, engine)
    checks_before = {check["name"] for check in inspect(engine).get_check_constraints("plan_phase")}
    command.upgrade(alembic_config(migrated_database), "0032")
    before = _plan_phase_rows_0031(engine)

    # A focus on a base phase holds under the old check too.
    command.downgrade(alembic_config(migrated_database), "0031")

    checks = {check["name"] for check in inspect(engine).get_check_constraints("plan_phase")}
    assert checks == checks_before
    assert _plan_phase_rows_0031(engine) == before

    command.upgrade(alembic_config(migrated_database), "0032")

    checks = {check["name"] for check in inspect(engine).get_check_constraints("plan_phase")}
    assert checks >= PLAN_PHASE_CHECKS_0032


def test_downgrade_from_0032_is_refused_while_a_build_phase_holds_a_focus(
    migrated_database: str, engine: Engine
) -> None:
    plan_id = _a_plan_at_0031_with_a_base_focus(migrated_database, engine)
    command.upgrade(alembic_config(migrated_database), "0032")
    with engine.begin() as connection:
        connection.execute(
            text(
                "insert into plan_phase (id, plan_id, name, first_day, last_day, focus) values "
                "(:id, :plan, 'build', '2027-04-26', '2027-05-23', 'bike')"
            ),
            {"id": uuid.uuid7(), "plan": plan_id},
        )
    before = _plan_phase_rows_0031(engine)

    # A stored plan is never altered to make room for the old schema.
    with pytest.raises(IntegrityError, match="ck_plan_phase_focus_base"):
        command.downgrade(alembic_config(migrated_database), "0031")

    assert _plan_phase_rows_0031(engine) == before
    checks = {check["name"] for check in inspect(engine).get_check_constraints("plan_phase")}
    assert checks >= PLAN_PHASE_CHECKS_0032


# --- migration 0036: why a drafted change was made, and the engine drafts one -------------


def _store_a_change_at_head(engine: Engine, **values: object) -> None:
    with Session(engine) as session, session.begin():
        session.add(a_change(a_stored_plan(session), **values))


def _plan_change_rows(engine: Engine) -> list[tuple[object, ...]]:
    with engine.connect() as connection:
        return list(
            connection.execute(text("select id, drafted_by from plan_change order by id")).all()
        )


def test_downgrade_from_0036_drops_the_reasons_and_upgrade_works_again(
    migrated_database: str, engine: Engine
) -> None:
    _store_a_change_at_head(engine, drafted_by="coach", why="Made-up reason.")
    before = _plan_change_rows(engine)

    command.downgrade(alembic_config(migrated_database), "0035")

    columns = {column["name"] for column in inspect(engine).get_columns("plan_change")}
    assert "why" not in columns
    assert _plan_change_rows(engine) == before

    command.upgrade(alembic_config(migrated_database), "0036")

    with engine.connect() as connection:
        assert connection.execute(text("select why from plan_change")).scalar_one() is None


def test_downgrade_from_0036_is_refused_while_a_change_the_engine_drafted_is_stored(
    migrated_database: str, engine: Engine
) -> None:
    _store_a_change_at_head(engine, drafted_by="engine", why="Made-up rule's sentence.")
    before = _plan_change_rows(engine)

    # A stored change is never altered to make room for the old schema.
    with pytest.raises(RuntimeError, match="the engine drafted"):
        command.downgrade(alembic_config(migrated_database), "0035")

    assert _plan_change_rows(engine) == before


def _store_runs_at_0036(engine: Engine) -> None:
    """Runs as revision 0036 holds them, with made-up payloads."""
    payloads = {
        "a number": '{"gap": 3.0769}',
        "a whole number": '{"gap": 4}',
        "null": '{"gap": null}',
        "absent": "{}",
        "text": '{"gap": "3.1"}',
        "true or false": '{"gap": true}',
        "a list or an object": '{"gap": [3.1]}',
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
                    "local_date, raw, model_version) values (:id, :athlete, :name, 'run', 'Run', "
                    "now(), current_date, cast(:raw as jsonb), 3)"
                ),
                {"id": uuid.uuid7(), "athlete": athlete_id, "name": name, "raw": payload},
            )


def test_migration_0037_takes_intervals_icus_gap_from_the_payload_and_no_factor(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0036")
    _store_runs_at_0036(engine)

    command.upgrade(alembic_config(migrated_database), "0037")

    with engine.connect() as connection:
        rows = connection.execute(
            text("select intervals_id, intervals_gap, grade_factor, model_version from activity")
        ).all()
    stored = {row.intervals_id: tuple(row)[1:] for row in rows}
    # Only JSON numbers, as they were sent. No factor: the pass sets it, once the
    # new formula version makes every activity due again.
    assert stored == {
        "a number": (3.0769, None, 3),
        "a whole number": (4.0, None, 3),
        "null": (None, None, 3),
        "absent": (None, None, 3),
        "text": (None, None, 3),
        "true or false": (None, None, 3),
        "a list or an object": (None, None, 3),
    }


def test_downgrade_from_0037_leaves_the_activity_table_as_it_was_and_upgrade_works_again(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0036")
    _store_runs_at_0036(engine)
    before = _activity_table(engine)

    command.upgrade(alembic_config(migrated_database), "0037")
    command.downgrade(alembic_config(migrated_database), "0036")

    assert _activity_table(engine) == before

    command.upgrade(alembic_config(migrated_database), "0037")

    assert {"intervals_gap", "grade_factor"} <= {
        column["name"] for column in inspect(engine).get_columns("activity")
    }


def _store_swims_at_0036(engine: Engine) -> None:
    """Pool swims as revision 0036 holds them, with made-up payloads."""
    pool_lengths = {
        "metres": '{"pool_length": 25}',
        "yards": '{"pool_length": 22.86}',
        "null": '{"pool_length": null}',
        "absent": "{}",
        "text": '{"pool_length": "25m"}',
        "true": '{"pool_length": true}',
    }
    with engine.begin() as connection:
        athlete_id = uuid.uuid7()
        connection.execute(
            text("insert into athlete (id, name) values (:id, 'Test Athlete')"), {"id": athlete_id}
        )
        for name, payload in pool_lengths.items():
            connection.execute(
                text(
                    "insert into activity (id, athlete_id, intervals_id, sport, type, start_time, "
                    "local_date, raw) values (:id, :athlete, :name, 'swim', 'Swim', now(), "
                    "current_date, cast(:raw as jsonb))"
                ),
                {"id": uuid.uuid7(), "athlete": athlete_id, "name": name, "raw": payload},
            )


def test_migration_0038_takes_the_pool_length_from_the_payload_and_leaves_laps_to_fetch(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0036")
    _store_swims_at_0036(engine)

    command.upgrade(alembic_config(migrated_database), "0038")

    with engine.connect() as connection:
        rows = connection.execute(
            text("select intervals_id, pool_length_m, laps_fetched_at, laps_error from activity")
        ).all()
        laps = connection.execute(text("select count(*) from activity_lap")).scalar_one()
    # Only JSON numbers, as they were sent; every swim's laps still to fetch.
    assert {row.intervals_id: tuple(row)[1:] for row in rows} == {
        "metres": (25.0, None, None),
        "yards": (22.86, None, None),
        "null": (None, None, None),
        "absent": (None, None, None),
        "text": (None, None, None),
        "true": (None, None, None),
    }
    assert laps == 0


def test_downgrade_from_0038_leaves_the_activity_table_as_it_was(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0036")
    _store_swims_at_0036(engine)
    before = _activity_table(engine)

    command.upgrade(alembic_config(migrated_database), "0038")
    command.downgrade(alembic_config(migrated_database), "0036")

    assert _activity_table(engine) == before
    assert "activity_lap" not in inspect(engine).get_table_names()


def test_a_lap_is_one_of_three_kinds_and_holds_its_place_once(engine: Engine) -> None:
    _store_swims_at_0036(engine)
    with engine.connect() as connection:
        activity_id = connection.execute(
            text("select id from activity where intervals_id = 'metres'")
        ).scalar_one()

    def add(position: int, kind: str) -> None:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "insert into activity_lap (id, activity_id, position, kind) "
                    "values (:id, :activity, :position, :kind)"
                ),
                {"id": uuid.uuid7(), "activity": activity_id, "position": position, "kind": kind},
            )

    for position, kind in enumerate(("work", "recovery", "other")):
        add(position, kind)
    for position, kind in ((3, "rest"), (1, "work"), (-1, "work")):
        with pytest.raises(IntegrityError):
            add(position, kind)
    with engine.begin() as connection:
        connection.execute(text("delete from activity"))
        assert connection.execute(text("select count(*) from activity_lap")).scalar_one() == 0


def test_migration_0039_adds_an_empty_race_leg_published_and_downgrade_removes_it(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0038")
    assert "race_leg_published" not in inspect(engine).get_table_names()

    command.upgrade(alembic_config(migrated_database), "0039")

    with engine.connect() as connection:
        assert connection.execute(text("select count(*) from race_leg_published")).scalar_one() == 0
    command.downgrade(alembic_config(migrated_database), "0038")
    assert "race_leg_published" not in inspect(engine).get_table_names()
    command.upgrade(alembic_config(migrated_database), "head")


def test_a_race_leg_sent_outlives_its_goal_and_holds_its_place_once(engine: Engine) -> None:
    """No foreign key to the goal: a goal deleted leaves the rows its legs' removal needs.
    The athlete's row takes them with it."""
    athlete_id, goal_id = uuid.uuid7(), uuid.uuid7()
    with engine.begin() as connection:
        connection.execute(
            text("insert into athlete (id, name) values (:id, 'Test Athlete')"), {"id": athlete_id}
        )
        connection.execute(
            text(
                "insert into goal (id, athlete_id, type, name, discipline, sports, event_date, "
                "distance_m, priority, status) values (:id, :athlete, 'event', 'Made-up 10K', "
                "'running', array['run'], '2027-01-17', 10000, 'C', 'active')"
            ),
            {"id": goal_id, "athlete": athlete_id},
        )

    def add(leg: int, sport: str = "run") -> None:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "insert into race_leg_published (id, athlete_id, goal_id, leg, "
                    "remote_event_id, external_id, day, sport, event_name, name, "
                    "published_hash, published_at) values (:id, :athlete, :goal, :leg, 5001, "
                    "'made-up', '2027-01-17', :sport, 'Made-up 10K', 'Made-up 10K · Run', "
                    "'0', now())"
                ),
                {
                    "id": uuid.uuid7(),
                    "athlete": athlete_id,
                    "goal": goal_id,
                    "leg": leg,
                    "sport": sport,
                },
            )

    add(1)
    for leg, sport in ((1, "run"), (0, "run"), (2, "row")):
        with pytest.raises(IntegrityError):
            add(leg, sport)
    with engine.begin() as connection:
        connection.execute(text("delete from goal"))
        assert connection.execute(text("select count(*) from race_leg_published")).scalar_one() == 1
        connection.execute(text("delete from athlete"))
        assert connection.execute(text("select count(*) from race_leg_published")).scalar_one() == 0


def test_migration_0041_adds_an_empty_key_to_each_account_and_downgrade_removes_it(
    migrated_database: str, engine: Engine
) -> None:
    def columns() -> set[str]:
        return {column["name"] for column in inspect(engine).get_columns("account")}

    added = {"intervals_key_sealed", "intervals_key_set_at"}
    command.downgrade(alembic_config(migrated_database), "0040")
    before = columns()
    assert not added & before
    # As the version of the code before this one writes a row.
    insert = text("insert into account (id, name, password_hash) values (:id, :name, 'made-up')")
    with engine.begin() as connection:
        connection.execute(insert, {"id": uuid.uuid7(), "name": "alice"})

    command.upgrade(alembic_config(migrated_database), "0041")

    assert columns() == before | added
    with engine.begin() as connection:
        connection.execute(insert, {"id": uuid.uuid7(), "name": "bruno"})
        rows = connection.execute(
            text("select intervals_key_sealed, intervals_key_set_at from account")
        ).all()
    assert [tuple(row) for row in rows] == [(None, None), (None, None)]

    command.downgrade(alembic_config(migrated_database), "0040")
    assert columns() == before
    with engine.connect() as connection:
        assert connection.execute(text("select count(*) from account")).scalar_one() == 2


@pytest.mark.parametrize(
    "half", ["intervals_key_sealed = '\\x01'::bytea", "intervals_key_set_at = now()"]
)
def test_a_stored_key_and_its_time_are_both_there_or_neither(engine: Engine, half: str) -> None:
    with engine.begin() as connection:
        connection.execute(
            text("insert into account (id, name, password_hash) values (:id, 'alice', 'made-up')"),
            {"id": uuid.uuid7()},
        )

    with (
        pytest.raises(IntegrityError, match="ck_account_intervals_key_with_time"),
        engine.begin() as connection,
    ):
        connection.execute(text(f"update account set {half}"))  # noqa: S608


def test_migration_0042_adds_an_empty_language_to_each_account_and_downgrade_removes_it(
    migrated_database: str, engine: Engine
) -> None:
    def columns() -> set[str]:
        return {column["name"] for column in inspect(engine).get_columns("account")}

    command.downgrade(alembic_config(migrated_database), "0041")
    before = columns()
    assert "language" not in before
    # As the version of the code before this one writes a row.
    insert = text("insert into account (id, name, password_hash) values (:id, :name, 'made-up')")
    with engine.begin() as connection:
        connection.execute(insert, {"id": uuid.uuid7(), "name": "alice"})

    command.upgrade(alembic_config(migrated_database), "0042")

    assert columns() == before | {"language"}
    with engine.begin() as connection:
        connection.execute(insert, {"id": uuid.uuid7(), "name": "bruno"})
        assert connection.execute(text("select language from account")).scalars().all() == [
            None,
            None,
        ]
        connection.execute(text("update account set language = 'pt'"))

    command.downgrade(alembic_config(migrated_database), "0041")
    assert columns() == before
    with engine.connect() as connection:
        assert connection.execute(text("select count(*) from account")).scalar_one() == 2


def test_an_accounts_language_is_one_of_the_three(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(
            text("insert into account (id, name, password_hash) values (:id, 'alice', 'made-up')"),
            {"id": uuid.uuid7()},
        )
        for language in LANGUAGES:
            connection.execute(text("update account set language = :one"), {"one": language})

    for refused in ("fr", "PT", ""):
        with (
            pytest.raises(IntegrityError, match="ck_account_language"),
            engine.begin() as connection,
        ):
            connection.execute(text("update account set language = :one"), {"one": refused})


def test_migration_0043_adds_an_empty_garmin_try_and_downgrade_removes_it(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0042")
    before = set(inspect(engine).get_table_names())
    assert "garmin_try" not in before

    command.upgrade(alembic_config(migrated_database), "0043")

    assert set(inspect(engine).get_table_names()) == before | {"garmin_try"}
    columns = {
        column["name"]: (column["type"].compile(dialect=engine.dialect), column["nullable"])
        for column in inspect(engine).get_columns("garmin_try")
    }
    assert columns == {
        "id": ("UUID", False),
        "account_id": ("UUID", False),
        "tried_at": ("TIMESTAMP WITH TIME ZONE", False),
        "outcome": ("TEXT", True),
        "status_code": ("INTEGER", True),
    }
    assert [index["column_names"] for index in inspect(engine).get_indexes("garmin_try")] == [
        ["account_id", "tried_at"]
    ]
    with engine.connect() as connection:
        assert connection.execute(text("select count(*) from garmin_try")).scalar_one() == 0

    command.downgrade(alembic_config(migrated_database), "0042")
    assert set(inspect(engine).get_table_names()) == before


def test_a_garmin_try_holds_a_known_outcome_and_a_real_status_and_goes_with_its_account(
    engine: Engine,
) -> None:
    account_id = uuid.uuid7()
    with engine.begin() as connection:
        connection.execute(
            text("insert into account (id, name, password_hash) values (:id, 'alice', 'made-up')"),
            {"id": account_id},
        )

    def add(outcome: str | None, status_code: int | None) -> None:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "insert into garmin_try (id, account_id, tried_at, outcome, status_code) "
                    "values (:id, :account, now(), :outcome, :status)"
                ),
                {
                    "id": uuid.uuid7(),
                    "account": account_id,
                    "outcome": outcome,
                    "status": status_code,
                },
            )

    outcomes = get_args(Outcome.__value__)
    assert len(outcomes) == 6
    for outcome in (None, *outcomes):
        add(outcome, None)
    for status_code in (100, 599):
        add("other", status_code)

    for refused in ("let in", ""):
        with pytest.raises(IntegrityError, match="ck_garmin_try_outcome"):
            add(refused, 200)
    for refused_status in (99, 600):
        with pytest.raises(IntegrityError, match="ck_garmin_try_status_code"):
            add("other", refused_status)

    with engine.begin() as connection:
        assert connection.execute(text("select count(*) from garmin_try")).scalar_one() == 9
        connection.execute(text("delete from account"))
        assert connection.execute(text("select count(*) from garmin_try")).scalar_one() == 0


# --- migration 0044: where an activity came from ----------------------------------------------


def _add_an_activity(engine: Engine, columns: str, values: str) -> None:
    """One activity for the one athlete there is, with these columns beside the usual ones."""
    with engine.begin() as connection:
        connection.execute(
            text(
                f"insert into activity (id, athlete_id, sport, type, start_time, local_date, raw, "  # noqa: S608
                f"{columns}) select :id, id, 'bike', 'Ride', now(), current_date, '{{}}', {values} "
                "from athlete"
            ),
            {"id": uuid.uuid7()},
        )


def test_every_activity_of_before_is_of_intervals(migrated_database: str, engine: Engine) -> None:
    command.downgrade(alembic_config(migrated_database), "0043")
    _store_activities_at_0009(engine)
    read = text("select id, intervals_id, load, updated_at from activity order by id")
    with engine.connect() as connection:
        before = connection.execute(read).all()

    command.upgrade(alembic_config(migrated_database), "0044")

    # The version before this one names no origin, and still stores during a deploy.
    with engine.connect() as connection:
        assert connection.execute(read).all() == before
    _add_an_activity(engine, "intervals_id", "'stored by the version before'")
    with engine.connect() as connection:
        origins = connection.execute(text("select origin, origin_id from activity")).all()
    assert origins == [("intervals", None)] * 6


def test_downgrade_from_0044_leaves_the_activity_table_as_it_was_and_upgrade_works_again(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0043")
    _store_activities_at_0009(engine)
    before = _activity_table(engine)

    command.upgrade(alembic_config(migrated_database), "0044")
    command.downgrade(alembic_config(migrated_database), "0043")

    assert _activity_table(engine) == before
    command.upgrade(alembic_config(migrated_database), "0044")


def test_going_back_is_refused_while_an_upload_is_stored(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0043")
    _store_activities_at_0009(engine)
    command.upgrade(alembic_config(migrated_database), "0044")
    _add_an_activity(engine, "origin, origin_id", "'file', 'a-made-up-file:1'")
    before = _activity_table(engine)

    # An upload is never deleted to make room for the old schema.
    with pytest.raises(IntegrityError):
        command.downgrade(alembic_config(migrated_database), "0043")

    assert _activity_table(engine) == before


# --- migration 0045: an activity may come from Garmin -----------------------------------------


def test_an_activity_may_come_from_garmin_and_every_other_keeps_its_origin(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0043")
    _store_activities_at_0009(engine)
    command.upgrade(alembic_config(migrated_database), "0044")
    _add_an_activity(engine, "origin, origin_id", "'file', 'a-made-up-file:1'")
    with pytest.raises(IntegrityError, match="ck_activity_origin"):
        _add_an_activity(engine, "origin, origin_id", "'garmin', '12:1'")
    read = text("select id, origin, intervals_id, origin_id, updated_at from activity order by id")
    with engine.connect() as connection:
        before = connection.execute(read).all()

    command.upgrade(alembic_config(migrated_database), "0045")

    with engine.connect() as connection:
        assert connection.execute(read).all() == before
    _add_an_activity(engine, "origin, origin_id", "'garmin', '12:1'")


def test_migration_0045_adds_an_empty_garmin_unread_and_downgrade_removes_it(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0044")
    before = set(inspect(engine).get_table_names())
    activities = _activity_table(engine)
    assert "garmin_unread" not in before

    command.upgrade(alembic_config(migrated_database), "0045")

    assert set(inspect(engine).get_table_names()) == before | {"garmin_unread"}
    columns = {
        column["name"]: (column["type"].compile(dialect=engine.dialect), column["nullable"])
        for column in inspect(engine).get_columns("garmin_unread")
    }
    assert columns == {
        "id": ("UUID", False),
        "athlete_id": ("UUID", False),
        "garmin_id": ("BIGINT", False),
        "reason": ("TEXT", False),
        "tried_at": ("TIMESTAMP WITH TIME ZONE", False),
    }
    with engine.connect() as connection:
        assert connection.execute(text("select count(*) from garmin_unread")).scalar_one() == 0

    command.downgrade(alembic_config(migrated_database), "0044")
    assert set(inspect(engine).get_table_names()) == before
    assert _activity_table(engine) == activities


def test_going_back_is_refused_while_a_garmin_workout_is_stored(
    migrated_database: str, engine: Engine
) -> None:
    _store_an_athlete(engine)
    _add_an_activity(engine, "origin, origin_id, deleted_at", "'garmin', '12:1', now()")
    before = _activity_table(engine)

    # Hidden or not, it is never erased to make room for the old schema.
    with pytest.raises(IntegrityError, match="ck_activity_origin"):
        command.downgrade(alembic_config(migrated_database), "0044")

    assert _activity_table(engine) == before
    assert "garmin_unread" in inspect(engine).get_table_names()


def test_garmin_unread_holds_a_workout_once_for_an_athlete_and_goes_with_the_athlete(
    engine: Engine,
) -> None:
    first, second = _store_an_athlete(engine), _store_an_athlete(engine)

    def add(athlete_id: uuid.UUID, garmin_id: int, reason: str) -> None:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "insert into garmin_unread (id, athlete_id, garmin_id, reason, tried_at) "
                    "values (:id, :athlete, :garmin, :reason, now())"
                ),
                {
                    "id": uuid.uuid7(),
                    "athlete": athlete_id,
                    "garmin": garmin_id,
                    "reason": reason,
                },
            )

    # Garmin's numbers are past 32 bits.
    add(first, 2**40, "no_file")
    add(second, 2**40, "no_file")
    with pytest.raises(IntegrityError, match="uq_garmin_unread_athlete_id_garmin_id"):
        add(first, 2**40, "damaged")
    with pytest.raises(IntegrityError, match="ck_garmin_unread_reason"):
        add(first, 1, "something else")

    with engine.begin() as connection:
        connection.execute(text("delete from athlete where id = :id"), {"id": first})
        left = connection.execute(text("select athlete_id from garmin_unread")).scalars().all()
    assert left == [second]


def _add_a_wellness_day(engine: Engine, athlete_id: uuid.UUID, day: str) -> uuid.UUID:
    """A day as a version that knows nothing of `from_garmin` writes it."""
    day_id = uuid.uuid7()
    with engine.begin() as connection:
        connection.execute(
            text(
                "insert into wellness_day (id, athlete_id, local_date, resting_hr) "
                "values (:id, :athlete, cast(:day as date), 51)"
            ),
            {"id": day_id, "athlete": athlete_id, "day": day},
        )
    return day_id


def test_migration_0045_marks_no_wellness_day_as_garmins_and_downgrade_keeps_the_values(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), "0044")
    athlete_id = _store_an_athlete(engine)
    _add_a_wellness_day(engine, athlete_id, "2026-03-01")
    before = [column["name"] for column in inspect(engine).get_columns("wellness_day")]
    assert "from_garmin" not in before
    read = text("select local_date, resting_hr, updated_at from wellness_day order by local_date")
    with engine.connect() as connection:
        stored = connection.execute(read).all()

    command.upgrade(alembic_config(migrated_database), "0045")

    # The version before writes on, naming no mark.
    _add_a_wellness_day(engine, athlete_id, "2026-03-02")
    [added] = [
        column
        for column in inspect(engine).get_columns("wellness_day")
        if column["name"] not in before
    ]
    assert (added["name"], added["type"].compile(dialect=engine.dialect), added["nullable"]) == (
        "from_garmin",
        "TEXT[]",
        False,
    )
    with engine.connect() as connection:
        assert connection.execute(read).all()[:1] == stored
        marks = connection.execute(text("select from_garmin from wellness_day")).scalars().all()
    assert marks == [[], []]
    with engine.begin() as connection:
        connection.execute(text("update wellness_day set from_garmin = '{resting_hr}'"))

    command.downgrade(alembic_config(migrated_database), "0044")

    assert [column["name"] for column in inspect(engine).get_columns("wellness_day")] == before
    with engine.connect() as connection:
        assert [row.resting_hr for row in connection.execute(read)] == [51, 51]


def test_only_the_four_daily_values_can_be_marked_as_garmins(engine: Engine) -> None:
    day_id = _add_a_wellness_day(engine, _store_an_athlete(engine), "2026-03-01")

    def mark(names: Sequence[str | None]) -> None:
        with engine.begin() as connection:
            connection.execute(
                text("update wellness_day set from_garmin = :names where id = :id"),
                {"names": list(names), "id": day_id},
            )

    mark(["resting_hr", "hrv", "sleep_seconds", "sleep_score"])
    for refused in (["intervals_fitness"], ["hrv", "weight"], [None]):
        with pytest.raises(IntegrityError, match="ck_wellness_day_from_garmin"):
            mark(refused)


def _store_an_athlete(engine: Engine) -> uuid.UUID:
    athlete_id = uuid.uuid7()
    with engine.begin() as connection:
        connection.execute(
            text("insert into athlete (id, name) values (:id, 'Test Athlete')"), {"id": athlete_id}
        )
    return athlete_id


# --- the time at each power and at each speed --------------------------------------------------

BEFORE_ZONE_TIMES, ZONE_TIMES = "0045", "0046"


def test_the_zone_times_arrive_empty_and_the_downgrade_drops_them(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), BEFORE_ZONE_TIMES)
    _store_activities_at_0009(engine)
    before = _activity_table(engine)

    command.upgrade(alembic_config(migrated_database), ZONE_TIMES)

    columns = {
        column["name"]: (column["type"].compile(dialect=engine.dialect), column["nullable"])
        for column in inspect(engine).get_columns("activity")
    }
    assert columns["power_time"] == columns["speed_time"] == ("BYTEA", True)
    # The pass fills them, once the new formula version makes every activity due again.
    with engine.connect() as connection:
        times = connection.execute(text("select power_time, speed_time from activity")).all()
    assert times == [(None, None)] * 5

    command.downgrade(alembic_config(migrated_database), BEFORE_ZONE_TIMES)

    assert _activity_table(engine) == before


# --- what is stored of a session's conditions ---------------------------------------------------

BEFORE_CONDITIONS, CONDITIONS = "0047", "0048"
CONDITION_COLUMNS = ("average_temp", "average_weather_temp", "average_altitude")


def _store_activities_at_0047(engine: Engine) -> dict[str, float | None]:
    """Activities as revision 0047 holds them, with made-up payloads: for each of the three
    fields one activity a payload, that field alone in it. What each is to be filled with."""
    payloads: dict[str, tuple[str, float | None]] = {
        "a number": ("21.734", 21.734),
        "a whole number": ("24", 24.0),
        "below zero": ("-3.5", -3.5),
        "null": ("null", None),
        "text": ('"21.7"', None),
        "true or false": ("true", None),
        "a list": ("[21.7]", None),
    }
    athlete_id = _store_an_athlete(engine)
    filled: dict[str, float | None] = {"absent": None}
    rows = [{"name": "absent", "raw": "{}"}]
    for field in CONDITION_COLUMNS:
        for name, (value, expected) in payloads.items():
            filled[f"{field}: {name}"] = expected
            rows.append({"name": f"{field}: {name}", "raw": f'{{"{field}": {value}}}'})
    with engine.begin() as connection:
        for row in rows:
            connection.execute(
                text(
                    "insert into activity (id, athlete_id, intervals_id, sport, type, start_time, "
                    "local_date, raw, model_version) values (:id, :athlete, :name, 'run', 'Run', "
                    "now(), current_date, cast(:raw as jsonb), 3)"
                ),
                {"id": uuid.uuid7(), "athlete": athlete_id, **row},
            )
    return filled


def test_migration_0048_takes_the_three_numbers_from_the_payload(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), BEFORE_CONDITIONS)
    filled = _store_activities_at_0047(engine)

    command.upgrade(alembic_config(migrated_database), CONDITIONS)

    columns = {
        column["name"]: (column["type"].compile(dialect=engine.dialect), column["nullable"])
        for column in inspect(engine).get_columns("activity")
    }
    assert {columns[name] for name in CONDITION_COLUMNS} == {("DOUBLE PRECISION", True)}
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                "select intervals_id, model_version, average_temp, average_weather_temp, "
                "average_altitude from activity"
            )
        ).all()
        said = connection.execute(text("select count(*) from activity_conditions")).scalar_one()
    # Only a JSON number, as it was sent, and in its own column. No activity is due again.
    assert {row.intervals_id: tuple(row)[1:] for row in rows} == {
        name: (3, *(value if name.startswith(f"{field}:") else None for field in CONDITION_COLUMNS))
        for name, value in filled.items()
    }
    assert said == 0


def test_downgrade_from_0048_drops_the_columns_and_what_the_athlete_said(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), BEFORE_CONDITIONS)
    _store_activities_at_0047(engine)
    before = _activity_table(engine)
    command.upgrade(alembic_config(migrated_database), CONDITIONS)
    with engine.begin() as connection:
        connection.execute(
            text(
                "insert into activity_conditions (activity_id, hot, said_at) "
                "select id, true, now() from activity"
            )
        )

    command.downgrade(alembic_config(migrated_database), BEFORE_CONDITIONS)

    assert _activity_table(engine) == before
    assert "activity_conditions" not in inspect(engine).get_table_names()

    # It works again, and what was said is gone.
    command.upgrade(alembic_config(migrated_database), CONDITIONS)
    with engine.connect() as connection:
        said = connection.execute(text("select count(*) from activity_conditions")).scalar_one()
    assert said == 0


# --- what was taken, beside a check-in ---------------------------------------------------------

BEFORE_FUEL, FUEL = "0048", "0049"


def test_what_was_taken_arrives_empty_and_the_downgrade_keeps_the_ratings_alone(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), BEFORE_FUEL)
    _store_activities_at_0009(engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                "insert into activity_check_in (activity_id, effort, feel, reasons, answered_at) "
                "select id, 6, 'good', '{heat}', '2026-11-21 18:00+00' from activity"
            )
        )

    def answers() -> list[dict[str, object]]:
        with engine.connect() as connection:
            rows = connection.execute(
                text("select * from activity_check_in order by activity_id")
            ).mappings()
            return [dict(row) for row in rows]

    before = answers()
    assert len(before) == 5

    command.upgrade(alembic_config(migrated_database), FUEL)

    columns = {
        column["name"]: (column["type"].compile(dialect=engine.dialect), column["nullable"])
        for column in inspect(engine).get_columns("activity_check_in")
    }
    assert columns["carbs_g"] == columns["gut"] == ("SMALLINT", True)
    assert answers() == [one | {"carbs_g": None, "gut": None} for one in before]

    with engine.begin() as connection:
        connection.execute(text("update activity_check_in set carbs_g = 80, gut = 2"))
        # One is then of what was taken alone, one of an effort alone and one of a feel alone.
        for one, effort, feel in (
            (before[0], None, None),
            (before[1], 6, None),
            (before[2], None, "good"),
        ):
            connection.execute(
                text(
                    "update activity_check_in set effort = :effort, feel = :feel "
                    "where activity_id = :id"
                ),
                {"id": one["activity_id"], "effort": effort, "feel": feel},
            )
    command.downgrade(alembic_config(migrated_database), BEFORE_FUEL)

    assert answers() == [before[1] | {"feel": None}, before[2] | {"effort": None}, *before[3:]]


CONDITIONS_LINES = "0051"
BEFORE_CONDITIONS_LINES = "0050"


def test_migration_0051_adds_two_empty_numbers_and_its_downgrade_takes_them_back(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), BEFORE_CONDITIONS_LINES)
    _store_an_athlete(engine)
    before = _athlete_rows(engine)
    columns = {column["name"] for column in inspect(engine).get_columns("athlete")}
    checks = {check["name"] for check in inspect(engine).get_check_constraints("athlete")}

    command.upgrade(alembic_config(migrated_database), CONDITIONS_LINES)

    with engine.connect() as connection:
        numbers = connection.execute(text("select hot_from_c, altitude_from_m from athlete")).one()
    assert tuple(numbers) == (None, None)
    assert _athlete_rows(engine) == before
    assert {check["name"] for check in inspect(engine).get_check_constraints("athlete")} == {
        *checks,
        "ck_athlete_hot_from_c",
        "ck_athlete_altitude_from_m",
    }

    command.downgrade(alembic_config(migrated_database), BEFORE_CONDITIONS_LINES)

    assert {column["name"] for column in inspect(engine).get_columns("athlete")} == columns
    assert {check["name"] for check in inspect(engine).get_check_constraints("athlete")} == checks
    assert _athlete_rows(engine) == before


# --- migration 0052: the tables of Garmin's fetch ---------------------------------------------

BEFORE_GARMIN_FETCH, GARMIN_FETCH = "0051", "0052"
FETCH_COUNTS = (
    "listed",
    "here_already",
    "from_garmin",
    "unread",
    "waiting",
    "added",
    "days_filled",
)


def _unread_check(engine: Engine) -> str:
    (check,) = inspect(engine).get_check_constraints("garmin_unread")
    return str(check["sqltext"])


def _add_unread(engine: Engine, athlete_id: uuid.UUID, garmin_id: int, reason: str) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                "insert into garmin_unread (id, athlete_id, garmin_id, reason, tried_at) "
                "values (:id, :athlete, :garmin, :reason, now())"
            ),
            {"id": uuid.uuid7(), "athlete": athlete_id, "garmin": garmin_id, "reason": reason},
        )


def _store_an_account(engine: Engine) -> uuid.UUID:
    account_id = uuid.uuid7()
    with engine.begin() as connection:
        connection.execute(
            text("insert into account (id, name, password_hash) values (:id, 'alice', 'made-up')"),
            {"id": account_id},
        )
    return account_id


def test_migration_0052_adds_the_two_empty_tables_of_the_fetch_and_downgrade_removes_them(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), BEFORE_GARMIN_FETCH)
    before = set(inspect(engine).get_table_names())
    assert not before & {"garmin_connection", "garmin_fetch"}

    command.upgrade(alembic_config(migrated_database), GARMIN_FETCH)

    assert set(inspect(engine).get_table_names()) == before | {"garmin_connection", "garmin_fetch"}

    def columns(name: str) -> dict[str, tuple[str, bool]]:
        return {
            column["name"]: (column["type"].compile(dialect=engine.dialect), column["nullable"])
            for column in inspect(engine).get_columns(name)
        }

    assert columns("garmin_connection") == {
        "account_id": ("UUID", False),
        "token_sealed": ("BYTEA", False),
        "expires_at": ("TIMESTAMP WITH TIME ZONE", False),
        "set_at": ("TIMESTAMP WITH TIME ZONE", False),
    }
    assert inspect(engine).get_pk_constraint("garmin_connection")["constrained_columns"] == [
        "account_id"
    ]
    assert columns("garmin_fetch") == {
        "id": ("UUID", False),
        "account_id": ("UUID", False),
        "began_at": ("TIMESTAMP WITH TIME ZONE", False),
        "ended_at": ("TIMESTAMP WITH TIME ZONE", True),
        "ended": ("TEXT", True),
        **dict.fromkeys(FETCH_COUNTS, ("INTEGER", False)),
        "stopped_at": ("BIGINT", True),
    }
    assert [index["column_names"] for index in inspect(engine).get_indexes("garmin_fetch")] == [
        ["account_id", "began_at"]
    ]
    with engine.connect() as connection:
        for name in ("garmin_connection", "garmin_fetch"):
            assert connection.scalar(select(func.count()).select_from(table(name))) == 0

    command.downgrade(alembic_config(migrated_database), BEFORE_GARMIN_FETCH)
    assert set(inspect(engine).get_table_names()) == before


def test_a_garmin_fetch_holds_a_known_end_and_no_count_below_zero(engine: Engine) -> None:
    account_id = _store_an_account(engine)

    def add(**values: object) -> None:
        row = {"id": uuid.uuid7(), "account_id": account_id, "began_at": func.now(), **values}
        fetches = table("garmin_fetch", *(column(name) for name in row))
        with engine.begin() as connection:
            connection.execute(fetches.insert().values(row))

    add()
    with engine.connect() as connection:
        begun = connection.execute(text("select * from garmin_fetch")).mappings().one()
    assert {name: begun[name] for name in FETCH_COUNTS} == dict.fromkeys(FETCH_COUNTS, 0)
    assert begun["ended_at"] is begun["ended"] is begun["stopped_at"] is None

    for ended in (
        "done",
        "busy",
        "out_of_time",
        "rate_limited",
        "unauthorized",
        "unreachable",
        "other",
    ):
        add(ended=ended)
    # Garmin's numbers are past 32 bits.
    add(stopped_at=2**40)

    for refused in ("stopped", ""):
        with pytest.raises(IntegrityError, match="ck_garmin_fetch_ended"):
            add(ended=refused)
    for name in FETCH_COUNTS:
        with pytest.raises(IntegrityError, match=f"ck_garmin_fetch_{name}"):
            add(**{name: -1})


def test_a_garmin_token_and_the_fetches_go_with_their_account(engine: Engine) -> None:
    account_id = _store_an_account(engine)
    keep = text(
        "insert into garmin_connection (account_id, token_sealed, expires_at, set_at) "
        "values (:account, 'made-up', now(), now())"
    )
    with engine.begin() as connection:
        connection.execute(keep, {"account": account_id})
        connection.execute(
            text(
                "insert into garmin_fetch (id, account_id, began_at) values (:id, :account, now())"
            ),
            {"id": uuid.uuid7(), "account": account_id},
        )
    with (
        pytest.raises(IntegrityError, match="pk_garmin_connection"),
        engine.begin() as connection,
    ):
        connection.execute(keep, {"account": account_id})

    with engine.begin() as connection:
        connection.execute(text("delete from account"))
        for name in ("garmin_connection", "garmin_fetch"):
            assert connection.scalar(select(func.count()).select_from(table(name))) == 0


def test_two_more_reasons_leave_a_workout_unread_and_the_downgrade_forgets_only_those(
    migrated_database: str, engine: Engine
) -> None:
    command.downgrade(alembic_config(migrated_database), BEFORE_GARMIN_FETCH)
    check = _unread_check(engine)
    athlete_id = _store_an_athlete(engine)
    _add_unread(engine, athlete_id, 1, "damaged")
    for reason in ("reader_fault", "not_answered"):
        with pytest.raises(IntegrityError, match="ck_garmin_unread_reason"):
            _add_unread(engine, athlete_id, 2, reason)

    command.upgrade(alembic_config(migrated_database), GARMIN_FETCH)

    _add_unread(engine, athlete_id, 2, "reader_fault")
    _add_unread(engine, athlete_id, 3, "not_answered")
    _add_unread(engine, athlete_id, 4, "in_the_future")
    with pytest.raises(IntegrityError, match="ck_garmin_unread_reason"):
        _add_unread(engine, athlete_id, 5, "something else")

    command.downgrade(alembic_config(migrated_database), BEFORE_GARMIN_FETCH)

    with engine.connect() as connection:
        left = connection.execute(
            text("select garmin_id, reason from garmin_unread order by garmin_id")
        ).all()
    assert [tuple(row) for row in left] == [(1, "damaged"), (4, "in_the_future")]
    assert _unread_check(engine) == check
