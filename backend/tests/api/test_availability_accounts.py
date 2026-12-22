"""The week, its limits and the single days are the session's athlete's (5.6, step D1)."""

from datetime import UTC, datetime
from typing import Any

import pytest

from app.api.athlete import NO_ATHLETE
from tests.accounts import TwoAccounts
from tests.api.plan_side import at, everything, ok, refused, with_no_athlete

pytestmark = pytest.mark.db

AVAILABILITY = "/api/v1/availability"
OVERRIDES = "/api/v1/availability/overrides"
DAY = f"{OVERRIDES}/2026-12-05"
NOW = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]

MORNING = {"start": "06:00", "end": "07:00", "sports": None}
EVENING = {"start": "18:00", "end": "19:30", "sports": ["bike"]}


def a_week(window: dict[str, Any], hours: float) -> dict[str, Any]:
    """A week with one window, on Monday."""
    return {
        "week": [{"day": day, "windows": [window] if day == "mon" else []} for day in DAYS],
        "max_sessions_per_day": 1,
        "weekly_hours_max": hours,
    }


@pytest.fixture(autouse=True)
def now(two: TwoAccounts) -> None:
    at(two, NOW)


def test_each_account_has_its_own_week(two: TwoAccounts) -> None:
    empty = ok(two.second.get(AVAILABILITY))
    assert empty["windows_seconds"] == 0
    owners = ok(two.owner.put(AVAILABILITY, json=a_week(MORNING, 5)))
    assert owners["windows_seconds"] == 3_600

    assert ok(two.second.get(AVAILABILITY)) == empty
    theirs = ok(two.second.put(AVAILABILITY, json=a_week(EVENING, 8)))
    assert theirs["windows_seconds"] == 5_400

    assert ok(two.owner.get(AVAILABILITY)) == owners
    assert ok(two.second.get(AVAILABILITY)) == theirs


def test_each_account_has_its_own_single_days(two: TwoAccounts) -> None:
    owners = ok(two.owner.put(DAY, json={"windows": [MORNING]}))

    assert ok(two.second.get(OVERRIDES))["overrides"] == []
    # The same day given back by the second account leaves the owner's.
    assert ok(two.second.delete(DAY))["overrides"] == []
    assert ok(two.owner.get(OVERRIDES)) == owners
    theirs = ok(two.second.put(DAY, json={"windows": [EVENING]}))
    assert theirs["overrides"] == [{"date": "2026-12-05", "windows": [EVENING]}]
    assert ok(two.owner.get(OVERRIDES)) == owners


def test_an_account_with_no_athlete_reads_as_before_the_first_sync(two: TwoAccounts) -> None:
    ok(two.owner.put(AVAILABILITY, json=a_week(MORNING, 5)))
    ok(two.owner.put(DAY, json={"windows": [MORNING]}))
    nobody = with_no_athlete(two)
    before = everything(two.engine)

    answer = ok(nobody.get(AVAILABILITY))
    assert (answer["timezone"], answer["windows_seconds"]) == (None, 0)
    assert ok(nobody.get(OVERRIDES)) == {"today": None, "last_day": None, "overrides": []}
    refused(nobody.put(AVAILABILITY, json=a_week(EVENING, 8)), 409, NO_ATHLETE)
    refused(nobody.put(DAY, json={"windows": [EVENING]}), 409, NO_ATHLETE)
    refused(nobody.delete(DAY), 409, NO_ATHLETE)
    assert everything(two.engine) == before
