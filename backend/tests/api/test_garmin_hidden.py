"""Hiding a workout that came from Garmin (spec 7.8 and 16). Everything here is invented."""

import threading
import uuid
from typing import Any

import pytest
from sqlalchemy.orm import Session

from app.db.locks import wait_for_lock
from app.ingestion.garmin_take import after_taking, take_file, wanted
from tests.accounts import TwoAccounts
from tests.api.test_activities import NOT_FOUND
from tests.chat.tools.world import every_row
from tests.ingestion.fit_files import run
from tests.ingestion.test_garmin_take import (
    DAY,
    NOW,
    add,
    listed,
    loads,
    ride_then_run,
    rows,
    trainer_ride,
    with_a_threshold,
    zipped,
)

pytestmark = pytest.mark.db

GARMIN_ID = 900001


@pytest.fixture
def people(two: TwoAccounts) -> TwoAccounts:
    two.app.state.clock = lambda: NOW
    with_a_threshold(two.engine, two.owner_id)
    return two


def take(people: TwoAccounts, data: bytes, athlete_id: uuid.UUID | None = None) -> uuid.UUID:
    """The owner's workout of this file, with its numbers; the first of its activities."""
    whose = athlete_id or people.owner_id
    assert take_file(people.engine, whose, GARMIN_ID, zipped(data), now=NOW) == "stored"
    after_taking(people.engine, whose, now=NOW)
    return rows(people.engine, whose)[0].id


def path(activity_id: uuid.UUID) -> str:
    return f"/api/v1/activities/{activity_id}"


def the_calendar(people: TwoAccounts) -> dict[str, Any]:
    answer = people.owner.get("/api/v1/calendar", params={"from": "2026-05-04", "to": "2026-05-10"})
    assert answer.status_code == 200, answer.text
    body: dict[str, Any] = answer.json()
    return body


def test_its_page_says_where_it_came_from(people: TwoAccounts) -> None:
    page = people.owner.get(path(take(people, trainer_ride()))).json()

    assert (page["origin"], page["intervals_id"], page["counts"]) == ("garmin", None, True)


def test_a_removed_garmin_workout_stays_removed(people: TwoAccounts) -> None:
    before = the_calendar(people)
    stored = take(people, trainer_ride())
    assert the_calendar(people) != before
    assert loads(people.engine, people.owner_id) == {DAY: pytest.approx(100 / 3 * 0.64)}
    with_it = every_row(people.engine)

    removed = people.owner.delete(path(stored))

    assert (removed.status_code, removed.content) == (204, b"")
    for ask in (people.owner.get, people.owner.delete):
        answer = ask(path(stored))
        assert (answer.status_code, answer.json()) == (404, NOT_FOUND)
    assert the_calendar(people) == before
    assert loads(people.engine, people.owner_id) == {}
    # Nothing of it was erased.
    hidden = every_row(people.engine)
    assert len(hidden["activity"]) == 1
    for table in ("activity_stream", "activity_curve"):
        assert with_it[table], table
        assert hidden[table] == with_it[table]

    # And it does not come back.
    with Session(people.engine) as session:
        workouts = [listed(GARMIN_ID, seconds=1200)]
        assert wanted(session, people.owner_id, workouts, now=NOW) == []
    again = take_file(people.engine, people.owner_id, GARMIN_ID, zipped(trainer_ride()), now=NOW)
    assert again == "stored"
    after_taking(people.engine, people.owner_id, now=NOW)
    assert every_row(people.engine) == hidden


def test_one_sport_of_a_workout_is_hidden_alone(people: TwoAccounts) -> None:
    a_ride = take(people, ride_then_run())
    a_run = rows(people.engine, people.owner_id)[1].id

    assert people.owner.delete(path(a_run)).status_code == 204

    assert people.owner.get(path(a_ride)).status_code == 200
    assert people.owner.get(path(a_run)).status_code == 404


def test_it_leaves_its_place_to_the_other_recording(people: TwoAccounts) -> None:
    """Another recording with no heart rate, which gives way to Garmin's while it is there."""
    other = add(people.engine, people.owner_id, seconds=1200, intervals_load=20)
    stored = take(people, trainer_ride())
    assert not people.owner.get(path(other)).json()["counts"]

    assert people.owner.delete(path(stored)).status_code == 204

    left = people.owner.get(path(other)).json()
    assert (left["counts"], left["copies"], left["duplicate_group"]) == (True, [], None)
    assert loads(people.engine, people.owner_id) == {DAY: 20}


def test_it_is_not_hidden_while_a_sync_runs(people: TwoAccounts) -> None:
    stored = take(people, run())

    with people.engine.connect() as other:
        wait_for_lock(other, "intervals-sync", people.owner_id)
        said = people.owner.delete(path(stored))

    assert (said.status_code, said.json()["detail"]) == (409, "A sync is already running")
    assert people.owner.get(path(stored)).status_code == 200


def test_another_accounts_workout_is_not_found(people: TwoAccounts) -> None:
    stored = take(people, trainer_ride())
    before = every_row(people.engine)

    for ask in (people.second.get, people.second.delete):
        answer = ask(path(stored))
        assert (answer.status_code, answer.json()) == (404, NOT_FOUND)

    assert every_row(people.engine) == before


def test_the_same_workout_of_another_account_stays(people: TwoAccounts) -> None:
    mine = take(people, run())
    theirs = take(people, run(), people.second_id)

    assert people.owner.delete(path(mine)).status_code == 204

    assert people.second.get(path(theirs)).status_code == 200


def test_the_daily_series_waits_for_a_rebuild_that_is_running(people: TwoAccounts) -> None:
    """One that read the activities before would leave the workout's load in the series."""
    stored = take(people, trainer_ride())
    answers: list[int] = []
    hiding = threading.Thread(
        target=lambda: answers.append(people.owner.delete(path(stored)).status_code)
    )

    with people.engine.connect() as other:
        wait_for_lock(other, "athlete-daily", people.owner_id)
        hiding.start()
        hiding.join(0.5)
        assert hiding.is_alive()
    hiding.join(10)

    assert answers == [204]
    assert loads(people.engine, people.owner_id) == {}
