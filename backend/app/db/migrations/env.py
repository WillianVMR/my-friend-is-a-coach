"""Alembic environment.

The database URL comes from the application settings. Tests pass their own
through `config.attributes["database_url"]`, and may pass a shorter lock
timeout through `config.attributes["lock_timeout_ms"]` (see `app/db/migrate.py`).
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool, text

from app.db import models  # noqa: F401  (registers every table on Base.metadata)
from app.db.base import Base
from app.db.migrate import connect_timeout_seconds, database_url, lock_timeout_ms

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Emit SQL to stdout instead of running it (`alembic upgrade head --sql`)."""
    context.configure(
        url=database_url(config),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    # The production container migrates before it serves; a database that never
    # answers must fail that start-up, not hang it.
    engine = create_engine(
        database_url(config),
        poolclass=pool.NullPool,
        connect_args={"connect_timeout": connect_timeout_seconds(config)},
    )
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            # A migration waits this long at most for a lock, then fails (spec 5.4, a
            # guard against one way a start can hang, R426). LOCAL, so it holds for
            # this transaction whatever a pooler in front of the database does with
            # sessions; a statement that merely runs long is not cut.
            connection.execute(text(f"SET LOCAL lock_timeout = '{lock_timeout_ms(config)}ms'"))
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
