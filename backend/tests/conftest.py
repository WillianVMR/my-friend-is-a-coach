import os
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from hypothesis import settings as hypothesis_settings
from pydantic import SecretStr
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url

from app import main
from app.ingestion import check, fit_check, garmin_check
from app.ingestion.garmin import Answer, GarminReads
from app.ingestion.intervals import IntervalsClient
from app.main import create_app
from app.settings import Settings

if TYPE_CHECKING:
    from tests.accounts import TwoAccounts

# The one Hypothesis profile, loaded for every run. Derandomized, so that the
# same examples are drawn on every run and CI cannot fail by chance; no
# database of examples, so nothing is kept between runs; no deadline, since a
# shared machine may be slow. The number of examples keeps the property tests
# to well under a minute.
hypothesis_settings.register_profile(
    "coach", derandomize=True, database=None, deadline=None, max_examples=100
)
hypothesis_settings.load_profile("coach")

TEST_SESSION_SECRET = "test-session-secret-0123456789-abcdefghijklmnop"

TEST_PASSWORD = "correct horse battery staple"
# Hashed with the cheapest Argon2id parameters so the suite stays fast.
TEST_PASSWORD_HASH = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash(TEST_PASSWORD)

# Nothing listens on port 1, so a test that touches the database by accident
# fails at once instead of passing against whatever happens to be running.
UNREACHABLE_DATABASE_URL = "postgresql+psycopg://coach:coach@127.0.0.1:1/unreachable"


class _IsolatedSettings(Settings):
    """Settings that take values only from the arguments they are given.

    Plain `Settings` also reads environment variables and the developer's .env,
    whichever way it is built. Tests must not: that file holds real secrets.
    """

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (init_settings,)


def make_settings(**overrides: object) -> Settings:
    """Build settings from explicit values only: no environment, no .env file."""
    values: dict[str, object] = {
        "database_url": UNREACHABLE_DATABASE_URL,
        "session_secret": TEST_SESSION_SECRET,
        "password_hash": TEST_PASSWORD_HASH,
        "session_cookie_secure": False,
    }
    values.update(overrides)
    return _IsolatedSettings.model_validate(values)


@pytest.fixture(autouse=True)
def _no_real_client_for_the_check_of_the_fit_reader(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test, in any package, may reach Intervals.icu through `app.ingestion.fit_check`."""

    def refuse(api_key: str) -> IntervalsClient:
        pytest.fail("a test of the FIT reader's check tried to connect to the real Intervals.icu")

    monkeypatch.setattr(fit_check, "connect_to_intervals", refuse)


@pytest.fixture(autouse=True)
def _no_real_way_out_for_the_check_of_the_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test may reach Intervals.icu through the check's own way there, with --env-file."""

    def refuse(api_key: str) -> IntervalsClient:
        pytest.fail("a test of the check tried to connect to the real Intervals.icu")

    monkeypatch.setattr(check, "connect_to_intervals", refuse)


@pytest.fixture(autouse=True)
def _no_real_way_out_for_the_check_of_garmin(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test may reach Intervals.icu, Garmin or the keychain through the check of Garmin."""

    def refuse_intervals(api_key: str) -> IntervalsClient:
        pytest.fail("a test of the check of Garmin tried to connect to the real Intervals.icu")

    def refuse_garmin(key: SecretStr) -> tuple[Answer, GarminReads | None]:
        pytest.fail("a test of the check of Garmin tried to ask the real Garmin for a token")

    def refuse_keychain() -> SecretStr | None:
        pytest.fail("a test of the check of Garmin tried to read the keychain")

    monkeypatch.setattr(garmin_check, "connect_to_intervals", refuse_intervals)
    monkeypatch.setattr(garmin_check, "open_garmin", refuse_garmin)
    monkeypatch.setattr(garmin_check, "garmin_key", refuse_keychain)


# What `create_app` hands the application to reach Garmin with, by its name in `app.main`.
_WAYS_TO_GARMIN = {name: vars(main)[name] for name in ("ask_for_a_token", "GarminReads")}


class GarminGuard:
    """Stands where an application would reach Garmin, and remembers who tried."""

    def __init__(self) -> None:
        # The names of the ways taken, never what was passed: that is a key or a token.
        self.reached: list[str] = []

    def refuse(self, name: str) -> Callable[..., NoReturn]:
        def refused(*args: object, **kwargs: object) -> NoReturn:
            self.reached.append(name)
            raise AssertionError("a test reached Garmin")

        return refused

    def check(self) -> None:
        """Fail if any was taken, since a job catches what its try raises."""
        assert self.reached == [], f"a test reached Garmin by {', '.join(self.reached)}"


@pytest.fixture(autouse=True)
def garmin_guard(monkeypatch: pytest.MonkeyPatch) -> Iterator[GarminGuard]:
    """No application a test makes, wherever it calls `create_app`, may reach Garmin.

    Its `ask_garmin` and `open_garmin` fail the call, and then the test, unless the test puts
    others there.
    """
    guard = GarminGuard()
    for name in _WAYS_TO_GARMIN:
        monkeypatch.setattr(main, name, guard.refuse(name))
    yield guard
    guard.check()


@pytest.fixture
def the_ways_to_garmin_as_shipped(
    garmin_guard: GarminGuard, monkeypatch: pytest.MonkeyPatch
) -> None:
    """For a test that looks at which they are, and calls neither."""
    for name, way in _WAYS_TO_GARMIN.items():
        monkeypatch.setattr(main, name, way)


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:
        yield test_client


# --- a real PostgreSQL, for tests marked `db` -------------------------------------------
#
# The server comes from `docker compose up -d db` locally and from a service
# container in CI. Set TEST_DATABASE_URL to use another one. The run drops and
# recreates the database once, migrates it the first time a test needs it, and
# empties every table before each test; a test marked `fresh_schema` gets a schema
# migrated for it alone.

BACKEND_DIR = Path(__file__).resolve().parents[1]
DEFAULT_TEST_DATABASE_URL = "postgresql+psycopg://coach:coach@localhost:5433/coach_test"


def alembic_config(database_url: str) -> Config:
    config = Config(BACKEND_DIR / "alembic.ini")
    config.attributes["database_url"] = database_url
    return config


@pytest.fixture(scope="session")
def test_database_url() -> str:
    """Drop and recreate the test database once per run; return its URL."""
    raw = os.environ.get("TEST_DATABASE_URL", DEFAULT_TEST_DATABASE_URL)
    url = make_url(make_settings(database_url=raw).database_url.get_secret_value())
    name = url.database or ""
    if not name.endswith("_test") or not name.replace("_", "").isalnum():
        raise RuntimeError(
            "TEST_DATABASE_URL must name a database ending in _test: "
            "the test run drops and recreates it."
        )

    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    admin.dispose()

    return url.render_as_string(hide_password=False)


class _SharedSchema:
    """The schema at head that the tests marked `db` share within one run.

    It is migrated the first time a test needs it and only emptied after that,
    which is much quicker than migrating for every test. `built` goes back to
    False when a test marked `fresh_schema` has had the schema to itself, and
    the next test that shares it migrates it again.
    """

    def __init__(self, database_url: str) -> None:
        self.database_url = database_url
        self.built = False
        self.head = ScriptDirectory.from_config(alembic_config(database_url)).get_current_head()
        self.empty_tables = ""

    def emptied(self) -> None:
        """Leave the schema at head with every table empty."""
        engine = create_engine(self.database_url)
        try:
            if self.built and self._at_head(engine):
                with engine.begin() as connection:
                    # A connection a test left in a transaction fails this
                    # loudly instead of waiting for ever.
                    connection.execute(text("SET LOCAL lock_timeout = '10s'"))
                    connection.execute(text(self.empty_tables))
                return
            self.built = False
            _reset_schema(self.database_url)
            command.upgrade(alembic_config(self.database_url), "head")
            with engine.connect() as connection:
                tables = connection.execute(
                    text(
                        "select quote_ident(tablename) from pg_tables "
                        "where schemaname = 'public' and tablename <> 'alembic_version' "
                        "order by tablename"
                    )
                ).scalars()
                self.empty_tables = f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"
            self.built = True
        finally:
            engine.dispose()

    def _at_head(self, engine: Engine) -> bool:
        # A cheap guard: a test that moved the schema without the marker and
        # left it below head gets it migrated again rather than shared.
        with engine.connect() as connection:
            version = connection.execute(text("select version_num from alembic_version")).all()
        return version == [(self.head,)]


@pytest.fixture(scope="session")
def _shared_schema(test_database_url: str) -> _SharedSchema:
    return _SharedSchema(test_database_url)


def _not_without_the_marker(*args: object, **kwargs: object) -> None:
    raise RuntimeError(
        "This test migrates the database: mark it `fresh_schema` so that it gets "
        "a schema of its own and the tests after it do not share what it changed."
    )


@pytest.fixture
def migrated_database(
    request: pytest.FixtureRequest,
    test_database_url: str,
    _shared_schema: _SharedSchema,
    monkeypatch: pytest.MonkeyPatch,
) -> str:
    """A schema at head with every table empty.

    A test marked `fresh_schema` gets one freshly migrated from an empty schema,
    which it may upgrade and downgrade; the next test that shares the schema
    migrates it again. Any other test shares the schema migrated once per run,
    emptied of every row before the test, and may not migrate.
    """
    if request.node.get_closest_marker("fresh_schema"):
        _shared_schema.built = False
        _reset_schema(test_database_url)
        command.upgrade(alembic_config(test_database_url), "head")
        return test_database_url

    _shared_schema.emptied()
    for name in ("upgrade", "downgrade", "stamp"):
        monkeypatch.setattr(command, name, _not_without_the_marker)
    return test_database_url


@pytest.fixture
def engine(migrated_database: str) -> Iterator[Engine]:
    engine = create_engine(migrated_database)
    yield engine
    engine.dispose()


@pytest.fixture
def make_two(migrated_database: str, engine: Engine) -> Iterator[Callable[..., TwoAccounts]]:
    """Makes the application with two accounts, its keywords settings; see `tests/accounts.py`."""
    # Imported here: it takes the owner's password from this module.
    from tests.accounts import SECOND_ACCOUNT, two_accounts

    made: list[TwoAccounts] = []

    def make(**settings: object) -> TwoAccounts:
        app = create_app(
            make_settings(database_url=migrated_database, accounts=SECOND_ACCOUNT, **settings)
        )
        made.append(two_accounts(app, engine))
        return made[-1]

    yield make
    for two in made:
        two.owner.close()
        two.second.close()
        two.app.state.engine.dispose()


@pytest.fixture
def two(make_two: Callable[..., TwoAccounts]) -> TwoAccounts:
    """The application with two accounts, each with its athlete; see `tests/accounts.py`."""
    return make_two()


def _reset_schema(database_url: str) -> None:
    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    engine.dispose()
