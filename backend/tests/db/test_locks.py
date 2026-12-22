"""The locks are an athlete's own: one athlete's work never refuses or waits for another's."""

import uuid

import pytest
from sqlalchemy import Engine

from app.db.locks import try_lock, wait_for_lock

pytestmark = pytest.mark.db

MINE, THEIRS = uuid.uuid7(), uuid.uuid7()


def test_a_lock_is_refused_to_the_same_work_of_the_same_athlete_alone(engine: Engine) -> None:
    with engine.connect() as one, engine.connect() as other:
        assert try_lock(one, "made-up-work", MINE)

        assert not try_lock(other, "made-up-work", MINE)
        assert try_lock(other, "made-up-work", THEIRS)
        assert try_lock(other, "other-work", MINE)
        assert try_lock(other, "made-up-work", None)


def test_waiting_for_a_lock_does_not_wait_for_another_athletes(engine: Engine) -> None:
    with engine.connect() as one, engine.connect() as other:
        wait_for_lock(one, "made-up-work", MINE)
        # It would wait for ever for the first athlete's: this fails it instead.
        other.exec_driver_sql("set local lock_timeout = '5s'")

        wait_for_lock(other, "made-up-work", THEIRS)

        assert not try_lock(one, "made-up-work", THEIRS)


def test_a_lock_ends_with_its_transaction(engine: Engine) -> None:
    with engine.connect() as one, engine.connect() as other:
        assert try_lock(one, "made-up-work", MINE)
        one.rollback()

        assert try_lock(other, "made-up-work", MINE)
