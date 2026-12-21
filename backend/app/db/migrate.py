"""The production container's start step: migrate, unless the database is ahead.

Run as `python -m app.db.migrate` before the server starts (Dockerfile, spec 5.4).
Two rules, built after two deploys of 2026-12-21 did not start (R426):

1. A database whose revision these scripts do not know is ahead of this code, which
   an older version meets when a newer one has migrated: it runs no migration, says
   so in one sentence, and exits 0, so the server starts on it as it is. This is
   what keeps a failed deploy from leaving the service unable to start.
2. A migration waits at most `LOCK_TIMEOUT_MS` for a lock (set in `migrations/env.py`).
   A blocked one fails, this exits non-zero, the container stops and the host keeps
   the version that was running. It guards against one way a start can hang; it is
   not known to be what happened on 2026-12-21.

Any other failure, reading the revision included, exits non-zero. The step says
where it is in fixed sentences on standard output (when it begins, the revisions it
read, when the migrations are done), so the host's log shows where a start stops.
Nothing printed here holds the database's address, a secret or an exception's text;
alembic's own log lines are as they always were.
"""

import sys
from collections.abc import Collection
from enum import Enum
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, pool, text

from app.settings import get_settings

# Spec 5.4, built after two deploys of 2026-12-21 did not open a port within the
# host's wait (R426), as a guard against one way a start can hang: why those two hung
# is not found. Thirty seconds is far longer than any lock our own requests hold, and
# far shorter than the host's wait for the port.
LOCK_TIMEOUT_MS = 30_000

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


class Start(Enum):
    MIGRATE = "migrate"
    SERVE_AS_IS = "serve as is"


def decide(database_revision: str | None, known_revisions: Collection[str]) -> Start:
    """Migrate an empty database or one at a revision these scripts know; else serve."""
    if database_revision is None or database_revision in known_revisions:
        return Start.MIGRATE
    return Start.SERVE_AS_IS


def database_url(config: Config) -> str:
    """The URL a test passes in `config.attributes`, or the application's."""
    url: str | None = config.attributes.get("database_url")
    return url or get_settings().database_url.get_secret_value()


def connect_timeout_seconds(config: Config) -> int:
    if config.attributes.get("database_url"):
        return 10
    return get_settings().database_connect_timeout_seconds


def lock_timeout_ms(config: Config) -> int:
    """`LOCK_TIMEOUT_MS`, or the shorter one a test passes in `config.attributes`."""
    return int(config.attributes.get("lock_timeout_ms", LOCK_TIMEOUT_MS))


def read_database_revision(config: Config) -> str | None:
    """The revision in `alembic_version`, or None when the database has none."""
    engine = create_engine(
        database_url(config),
        poolclass=pool.NullPool,
        connect_args={"connect_timeout": connect_timeout_seconds(config)},
    )
    try:
        with engine.connect() as connection:
            if not inspect(connection).has_table("alembic_version"):
                return None
            rows = connection.execute(text("select version_num from alembic_version")).all()
    finally:
        engine.dispose()
    if not rows:
        return None
    if len(rows) > 1:
        # Our history is one line; two heads in the database is not ours to settle.
        raise RuntimeError("alembic_version holds more than one revision")
    revision: str = rows[0][0]
    return revision


def main(config: Config | None = None) -> int:
    _say("The start step begins: it reads the database's revision next.")
    config = config or Config(ALEMBIC_INI)
    try:
        scripts = ScriptDirectory.from_config(config)
        head = scripts.get_current_head()
        known = {script.revision for script in scripts.walk_revisions()}
        revision = read_database_revision(config)
        if revision is None:
            _say(f"The database has no revision yet, and this code's head is {head}.")
        else:
            _say(f"The database is at revision {revision}, and this code's head is {head}.")
        if decide(revision, known) is Start.SERVE_AS_IS:
            print(
                f"The database is at revision {revision}, which this code does not know "
                f"(its head is {head}): the database is ahead of this code, so no "
                "migration runs and the server starts on it as it is.",
                flush=True,
            )
            return 0
        command.upgrade(config, "head")
    except Exception as error:
        # Its class and SQLSTATE only: the text of a connection error names the host.
        sqlstate = getattr(getattr(error, "orig", None), "sqlstate", None)
        code = f", SQLSTATE {sqlstate}" if isinstance(sqlstate, str) else ""
        print(
            f"The migrations at start failed ({type(error).__name__}{code}): "
            "the server does not start.",
            file=sys.stderr,
            flush=True,
        )
        return 1
    _say("The migrations are done: the server starts next.")
    return 0


def _say(sentence: str) -> None:
    print(sentence, flush=True)


if __name__ == "__main__":
    sys.exit(main())
