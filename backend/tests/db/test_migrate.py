"""The start step and the migrations' lock timeout (spec 5.4, R426).

The tests that migrate are marked `db` and `fresh_schema` one by one; the others need
no database.
"""

import re
import time
from pathlib import Path

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.exc import OperationalError

from app.db.migrate import LOCK_TIMEOUT_MS, Start, decide, main
from tests.conftest import UNREACHABLE_DATABASE_URL, alembic_config

DOCKERFILE = Path(__file__).resolve().parents[3] / "Dockerfile"
SCRIPTS = ScriptDirectory.from_config(alembic_config(UNREACHABLE_DATABASE_URL))
HEAD = SCRIPTS.get_current_head()
KNOWN = {script.revision for script in SCRIPTS.walk_revisions()}

# Short enough to keep the tests quick, long enough for a slow machine to start the
# migration before it gives up.
SHORT_LOCK_TIMEOUT_MS = 500

# The lines that say where the start step is, so the host's log shows where one stops.
BEGINS = "The start step begins: it reads the database's revision next."
NO_REVISION = f"The database has no revision yet, and this code's head is {HEAD}."
DONE = "The migrations are done: the server starts next."


def _at(revision: str | None) -> str:
    return f"The database is at revision {revision}, and this code's head is {HEAD}."


# --- the decision, no database ---------------------------------------------------------


def test_an_empty_database_is_migrated() -> None:
    assert decide(None, KNOWN) is Start.MIGRATE


def test_a_database_at_a_known_revision_is_migrated() -> None:
    assert decide("0001", KNOWN) is Start.MIGRATE


def test_a_database_at_head_is_migrated_which_runs_nothing() -> None:
    assert decide(HEAD, KNOWN) is Start.MIGRATE


def test_a_database_at_a_revision_these_scripts_do_not_know_is_served_as_is() -> None:
    assert decide("9999", KNOWN) is Start.SERVE_AS_IS


def test_the_lock_timeout_is_thirty_seconds() -> None:
    assert LOCK_TIMEOUT_MS == 30_000


def test_a_database_that_cannot_be_read_stops_the_start(
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Nothing listens there: reading the revision fails, which is never "serve anyway".
    assert main(alembic_config(UNREACHABLE_DATABASE_URL)) == 1

    printed = capsys.readouterr()
    # It began, and stopped before it read a revision.
    assert printed.out == f"{BEGINS}\n"
    assert printed.err == (
        "The migrations at start failed (OperationalError): the server does not start.\n"
    )
    assert "127.0.0.1" not in printed.err


def test_the_image_runs_the_start_step_before_the_server() -> None:
    commands = [line for line in DOCKERFILE.read_text().splitlines() if line.startswith("CMD ")]
    production = commands[-1]

    assert re.search(r"python -m app\.db\.migrate && exec uvicorn app\.main:create_app", production)
    assert "alembic upgrade" not in production
    assert "--no-proxy-headers" in production
    assert "${PORT:-8000}" in production


# --- with PostgreSQL --------------------------------------------------------------------


def _version(engine: Engine) -> list[str]:
    with engine.connect() as connection:
        return list(connection.execute(text("select version_num from alembic_version")).scalars())


@pytest.mark.db
@pytest.mark.fresh_schema
def test_a_migration_that_cannot_get_its_lock_fails_within_the_timeout(
    migrated_database: str, engine: Engine
) -> None:
    # The revisions are named, not "-1" and "head", so that a later migration, which may
    # need no lock on `athlete`, never takes the place of the one this test is about:
    # 0039, a table with a foreign key to `athlete`. The key needs a lock on `athlete`
    # that conflicts with the one a write to it holds until its transaction ends; a
    # second connection holds one, open.
    command.downgrade(alembic_config(migrated_database), "0038")
    before = _version(engine)
    config = alembic_config(migrated_database)
    config.attributes["lock_timeout_ms"] = SHORT_LOCK_TIMEOUT_MS

    blocker = create_engine(migrated_database)
    try:
        with blocker.connect() as holding:
            holding.execute(text("LOCK TABLE athlete IN ROW EXCLUSIVE MODE"))
            started = time.monotonic()
            with pytest.raises(OperationalError) as raised:
                command.upgrade(config, "0039")
            waited = time.monotonic() - started
            holding.rollback()
    finally:
        blocker.dispose()

    assert getattr(raised.value.orig, "sqlstate", None) == "55P03"  # lock_not_available
    assert waited < 5
    assert _version(engine) == before
    assert "race_leg_published" not in inspect(engine).get_table_names()


@pytest.mark.db
@pytest.mark.fresh_schema
def test_the_start_step_fails_when_a_migration_cannot_get_its_lock(
    migrated_database: str, engine: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    # Named for the reason above: the start step goes to head, and 0039, which needs the
    # lock, is the first to run whatever comes after it.
    command.downgrade(alembic_config(migrated_database), "0038")
    before = _version(engine)
    config = alembic_config(migrated_database)
    config.attributes["lock_timeout_ms"] = SHORT_LOCK_TIMEOUT_MS

    blocker = create_engine(migrated_database)
    try:
        with blocker.connect() as holding:
            holding.execute(text("LOCK TABLE athlete IN ROW EXCLUSIVE MODE"))
            exit_status = main(config)
            holding.rollback()
    finally:
        blocker.dispose()

    assert exit_status == 1
    printed = capsys.readouterr()
    assert printed.out.splitlines() == [BEGINS, _at(before[0])]
    # Alembic's own log lines come first, on the same stream.
    assert printed.err.splitlines()[-1] == (
        "The migrations at start failed (OperationalError, SQLSTATE 55P03): "
        "the server does not start."
    )
    assert _version(engine) == before


@pytest.mark.db
@pytest.mark.fresh_schema
def test_the_start_step_serves_a_database_ahead_of_this_code_as_it_is(
    migrated_database: str, engine: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    with engine.begin() as connection:
        connection.execute(text("update alembic_version set version_num = '9999'"))
    tables = sorted(inspect(engine).get_table_names())

    assert main(alembic_config(migrated_database)) == 0

    assert capsys.readouterr().out.splitlines() == [
        BEGINS,
        _at("9999"),
        "The database is at revision 9999, which this code does not know "
        f"(its head is {HEAD}): the database is ahead of this code, so no migration "
        "runs and the server starts on it as it is.",
    ]
    assert _version(engine) == ["9999"]
    assert sorted(inspect(engine).get_table_names()) == tables


@pytest.mark.db
@pytest.mark.fresh_schema
def test_the_start_step_migrates_an_empty_database_to_head(
    migrated_database: str, engine: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))

    assert main(alembic_config(migrated_database)) == 0

    assert capsys.readouterr().out.splitlines() == [BEGINS, NO_REVISION, DONE]

    assert _version(engine) == [HEAD]
    assert "race_leg_published" in inspect(engine).get_table_names()


@pytest.mark.db
@pytest.mark.fresh_schema
def test_the_start_step_on_a_database_at_head_changes_nothing(
    migrated_database: str, engine: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    tables = sorted(inspect(engine).get_table_names())

    assert main(alembic_config(migrated_database)) == 0

    assert capsys.readouterr().out.splitlines() == [BEGINS, _at(HEAD), DONE]
    assert _version(engine) == [HEAD]
    assert sorted(inspect(engine).get_table_names()) == tables


@pytest.mark.db
@pytest.mark.fresh_schema
def test_the_start_step_brings_a_database_behind_up_to_head(
    migrated_database: str, engine: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    command.downgrade(alembic_config(migrated_database), "-1")
    before = _version(engine)

    assert main(alembic_config(migrated_database)) == 0

    assert capsys.readouterr().out.splitlines() == [BEGINS, _at(before[0]), DONE]

    assert _version(engine) == [HEAD]
