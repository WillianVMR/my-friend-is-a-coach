"""An activity is found by its own athlete's account alone (spec 5.6, step D1 of stage 5).
Every activity here is made up."""

import uuid

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.locks import wait_for_lock
from app.db.models import Activity, Athlete, DedupChoice
from tests.accounts import TwoAccounts
from tests.api.test_activities import NOT_FOUND, add
from tests.api.unbound import unbind

pytestmark = pytest.mark.db


def a_ride_of(two: TwoAccounts, athlete_id: uuid.UUID) -> Activity:
    with Session(two.engine, expire_on_commit=False) as session:
        return add(two.engine, session.get_one(Athlete, athlete_id))


def choices(two: TwoAccounts) -> int | None:
    with Session(two.engine) as session:
        return session.scalar(select(func.count()).select_from(DedupChoice))


@pytest.mark.parametrize("bound", [True, False], ids=["with an athlete", "with none"])
def test_another_athletes_activity_is_not_found_and_not_changed(
    two: TwoAccounts, bound: bool
) -> None:
    mine = f"/api/v1/activities/{a_ride_of(two, two.owner_id).id}"
    before = two.owner.get(mine).json()
    if not bound:
        unbind(two)

    read = two.second.get(mine)
    assert (read.status_code, read.json()) == (404, NOT_FOUND)
    # The same while the owner's sync runs: a refusal for it would tell the ride is there.
    with two.engine.connect() as other:
        wait_for_lock(other, "intervals-sync", two.owner_id)
        said = two.second.post(f"{mine}/dedup", json={"choice": "alone"})
    assert (said.status_code, said.json()) == (404, NOT_FOUND)
    marked = two.second.put(f"{mine}/conditions", json={"hot": True})
    assert (marked.status_code, marked.json()) == (404, NOT_FOUND)

    assert choices(two) == 0
    assert two.owner.get(mine).json() == before


def test_each_account_reads_and_chooses_for_its_own_activity(two: TwoAccounts) -> None:
    for client, athlete_id in ((two.owner, two.owner_id), (two.second, two.second_id)):
        ride = f"/api/v1/activities/{a_ride_of(two, athlete_id).id}"
        assert client.get(ride).status_code == 200
        said = client.post(f"{ride}/dedup", json={"choice": "alone"})
        assert (said.status_code, said.json()["choice"]) == (200, "alone")
    assert choices(two) == 2
