"""The preferences and the methodology chosen are the session's athlete's (5.6, step D1)."""

from typing import Any

import pytest

from app.api.athlete import NO_ATHLETE
from tests.accounts import TwoAccounts
from tests.api.plan_side import everything, ok, refused, with_no_athlete

pytestmark = pytest.mark.db

PREFERENCES = "/api/v1/preferences"
METHODOLOGIES = "/api/v1/methodologies"
CHOSEN = "/api/v1/methodologies/chosen"

DEFAULTS: dict[str, Any] = {
    "long_ride_day": None,
    "rest_day": None,
    "easy_rides": "trainer",
    "long_run_day": None,
    "bricks": {},
    "split": None,
    "doubles": [],
}


def test_each_account_has_its_own_preferences(two: TwoAccounts) -> None:
    untouched = ok(two.second.get(PREFERENCES))
    assert untouched["long_ride_day"] is None
    owners = ok(two.owner.put(PREFERENCES, json={**DEFAULTS, "long_ride_day": "sat"}))

    assert ok(two.second.get(PREFERENCES)) == untouched
    theirs = ok(two.second.put(PREFERENCES, json={**DEFAULTS, "rest_day": "mon"}))
    assert (theirs["long_ride_day"], theirs["rest_day"]) == (None, "mon")
    assert ok(two.owner.get(PREFERENCES)) == owners


def test_each_account_has_its_own_methodology(two: TwoAccounts) -> None:
    owners = ok(two.owner.put(CHOSEN, json={"id": "polarized_80_20"}))
    assert owners["chosen"] == "polarized_80_20"

    assert ok(two.second.get(METHODOLOGIES))["chosen"] is None
    # Norwegian plans double threshold days: offered to the account that chose it alone.
    assert ok(two.second.put(CHOSEN, json={"id": "norwegian"}))["chosen"] == "norwegian"
    assert ok(two.second.get(PREFERENCES))["doubles_offered"] is True
    assert ok(two.owner.get(PREFERENCES))["doubles_offered"] is False
    assert ok(two.owner.get(METHODOLOGIES)) == owners


def test_what_a_methodology_holds_is_the_same_for_every_account(two: TwoAccounts) -> None:
    one = f"{METHODOLOGIES}/polarized_80_20"
    held = ok(two.owner.get(one))
    assert ok(two.second.get(one)) == held
    assert ok(with_no_athlete(two).get(one)) == held


def test_an_account_with_no_athlete_reads_as_before_the_first_sync(two: TwoAccounts) -> None:
    ok(two.owner.put(PREFERENCES, json={**DEFAULTS, "long_ride_day": "sat"}))
    ok(two.owner.put(CHOSEN, json={"id": "polarized_80_20"}))
    nobody = with_no_athlete(two)
    before = everything(two.engine)

    answer = ok(nobody.get(PREFERENCES))
    assert (answer["athlete"], answer["long_ride_day"]) == (False, None)
    chosen = ok(nobody.get(METHODOLOGIES))
    assert (chosen["athlete"], chosen["chosen"]) == (False, None)
    refused(nobody.put(PREFERENCES, json=DEFAULTS), 409, NO_ATHLETE)
    refused(nobody.put(CHOSEN, json={"id": "polarized_80_20"}), 409, NO_ATHLETE)
    assert everything(two.engine) == before
