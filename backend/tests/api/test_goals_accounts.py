"""The goals and the race day are the session's athlete's (spec 5.6, step D1 of stage 5)."""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest

from app.api.athlete import NO_ATHLETE
from app.api.race_day import NO_RACE_DAY
from tests.accounts import TwoAccounts
from tests.api.plan_side import at, everything, ok, refused, with_no_athlete

pytestmark = pytest.mark.db

GOALS = "/api/v1/goals"
NOW = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)

RACE: dict[str, Any] = {
    "type": "event",
    "name": "Made-up Riverside 10K",
    "discipline": "running",
    "date": "2027-03-14",
    "distance_km": 10,
    "duration": None,
    "priority": "A",
}
MARKER: dict[str, Any] = {
    "type": "marker",
    "marker": "ftp",
    "date": "2027-01-31",
    "focus_weeks": 8,
    "target": 260,
}


@pytest.fixture(autouse=True)
def now(two: TwoAccounts) -> None:
    at(two, NOW)


def test_each_account_has_its_own_goals(two: TwoAccounts) -> None:
    ok(two.owner.post(GOALS, json=RACE))
    made = ok(two.owner.post(GOALS, json=MARKER))

    theirs = ok(two.second.get(GOALS))
    assert (theirs["earlier"], [one["id"] for one in theirs["in_force"]]) == ([], [])
    # The day the owner's event holds is free to the second account.
    set_theirs = ok(two.second.post(GOALS, json={**RACE, "name": "Made-up Hill Run"}))
    assert [one["name"] for one in set_theirs["in_force"]] == ["Made-up Hill Run"]
    assert ok(two.owner.get(GOALS)) == made


@pytest.mark.parametrize("sent", [RACE, MARKER])
def test_a_goal_of_the_other_account_is_not_found(two: TwoAccounts, sent: dict[str, Any]) -> None:
    (goal,) = ok(two.owner.post(GOALS, json=sent))["in_force"]
    before = everything(two.engine)
    change = {**sent, "status": "set_aside"}

    as_none = two.second.put(f"{GOALS}/{uuid.uuid4()}", json=change)
    assert as_none.status_code == 404
    refused(two.second.put(f"{GOALS}/{goal['id']}", json=change), 404, as_none.json()["detail"])
    assert everything(two.engine) == before


def test_the_race_day_of_the_other_account_is_not_found(two: TwoAccounts) -> None:
    (goal,) = ok(two.owner.post(GOALS, json=RACE))["in_force"]
    race_day = f"{GOALS}/{goal['id']}/race-day"

    ok(two.owner.get(race_day))
    refused(two.second.get(race_day), 404, NO_RACE_DAY)
    refused(two.second.get(f"{GOALS}/{uuid.uuid4()}/race-day"), 404, NO_RACE_DAY)


def test_an_account_with_no_athlete_reads_as_before_the_first_sync(two: TwoAccounts) -> None:
    (goal,) = ok(two.owner.post(GOALS, json=RACE))["in_force"]
    nobody = with_no_athlete(two)
    before = everything(two.engine)

    answer = ok(nobody.get(GOALS))
    assert (answer["today"], answer["in_force"], answer["base"]) == (None, [], None)
    refused(nobody.post(GOALS, json=RACE), 409, NO_ATHLETE)
    change = {**RACE, "status": "set_aside"}
    refused(nobody.put(f"{GOALS}/{goal['id']}", json=change), 409, NO_ATHLETE)
    refused(nobody.get(f"{GOALS}/{goal['id']}/race-day"), 404, NO_RACE_DAY)
    assert everything(two.engine) == before
