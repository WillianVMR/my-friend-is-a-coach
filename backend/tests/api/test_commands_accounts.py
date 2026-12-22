"""The week editor, its history and the adaptation of the week under way are the session's
athlete's (spec 5.6, step D1 of stage 5). On the made-up week of `tests.editing.stored_week`."""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest

from app.api.athlete import NO_ATHLETE
from app.editing.store import NOT_AS_PREVIEWED, NOT_GENERATED
from app.methodology.loader import Installed
from tests.accounts import TwoAccounts
from tests.api.made_up_plans import store_planned
from tests.api.plan_side import at, everything, ok, refused, with_no_athlete
from tests.api.test_adapt_week import wellness
from tests.editing.stored_week import (
    MADE_AT,
    MONDAY,
    NOW,
    PARAMETERS,
    WEDNESDAY,
    polarized,
    sessions,
)

pytestmark = pytest.mark.db

PREVIEW = "/api/v1/commands/preview"
APPLY = "/api/v1/commands/apply"
OPTIONS = "/api/v1/commands/options"
CHANGES = "/api/v1/changes"
ADAPT_PREVIEW = "/api/v1/adaptation/week/preview"
ADAPT_APPLY = "/api/v1/adaptation/week/apply"
WEEK = {"week_start": MONDAY.isoformat()}
# Wednesday of the made-up week, at 12:00 in Sao Paulo.
UNDER_WAY = datetime(2027, 1, 20, 15, 0, tzinfo=UTC)
NO_TOKEN = "0" * 64


@pytest.fixture(autouse=True)
def installed(two: TwoAccounts) -> None:
    at(two, NOW)
    two.app.state.methodologies = Installed([polarized()])


def a_week(two: TwoAccounts, athlete_id: uuid.UUID) -> list[uuid.UUID]:
    return store_planned(
        two.engine,
        athlete_id,
        MONDAY,
        sessions(),
        polarized(),
        made_at=MADE_AT,
        parameters=PARAMETERS,
    )


def skip(session: uuid.UUID) -> dict[str, Any]:
    return {**WEEK, "commands": [{"type": "skip_session", "session": str(session)}]}


def revert(change: str) -> dict[str, Any]:
    return {**WEEK, "commands": [{"type": "revert_change", "change": change}]}


def test_the_other_accounts_week_is_not_generated(two: TwoAccounts) -> None:
    (one, *_) = a_week(two, two.owner_id)
    shown = ok(two.owner.post(PREVIEW, json=skip(one)))
    before = everything(two.engine)

    sentence = NOT_GENERATED.removesuffix(".")
    refused(two.second.post(PREVIEW, json=skip(one)), 409, sentence)
    refused(two.second.post(APPLY, json={**skip(one), "token": shown["token"]}), 409, sentence)
    refused(two.second.get(OPTIONS, params=WEEK), 409, sentence)
    refused(two.second.get(CHANGES, params=WEEK), 409, sentence)
    assert everything(two.engine) == before


def test_a_session_or_a_change_of_the_other_account_is_like_none(two: TwoAccounts) -> None:
    (one, *_) = a_week(two, two.owner_id)
    a_week(two, two.second_id)
    shown = ok(two.owner.post(PREVIEW, json=skip(one)))
    change = ok(two.owner.post(APPLY, json={**skip(one), "token": shown["token"]}))["change"]
    before = everything(two.engine)

    tried: list[tuple[str, dict[str, Any]]] = [(PREVIEW, {}), (APPLY, {"token": NO_TOKEN})]
    for theirs, unknown in (
        (skip(one), skip(uuid.uuid4())),
        (revert(change), revert(str(uuid.uuid4()))),
    ):
        for route, extra in tried:
            as_none = two.second.post(route, json={**unknown, **extra})
            assert as_none.status_code in (409, 422), as_none.text
            answer = two.second.post(route, json={**theirs, **extra})
            refused(answer, as_none.status_code, as_none.json()["detail"])
    assert everything(two.engine) == before


def test_each_account_edits_its_own_week_and_reads_its_own_history(two: TwoAccounts) -> None:
    owners = a_week(two, two.owner_id)
    theirs = a_week(two, two.second_id)
    shown = ok(two.owner.post(PREVIEW, json=skip(owners[0])))
    ok(two.owner.post(APPLY, json={**skip(owners[0]), "token": shown["token"]}))
    owners_history = ok(two.owner.get(CHANGES, params=WEEK))

    (their_plan,) = ok(two.second.get(CHANGES, params=WEEK))["plans"]
    assert their_plan["changes"] == []
    listed = ok(two.second.get(OPTIONS, params=WEEK))["sessions"]
    assert {one["id"] for one in listed} == {str(one) for one in theirs}

    shown = ok(two.second.post(PREVIEW, json=skip(theirs[1])))
    ok(two.second.post(APPLY, json={**skip(theirs[1]), "token": shown["token"]}))
    assert ok(two.owner.get(CHANGES, params=WEEK)) == owners_history


def test_the_week_is_adapted_from_the_sessions_athletes_own_data(two: TwoAccounts) -> None:
    at(two, UNDER_WAY)
    a_week(two, two.owner_id)
    wellness(two.engine, two.owner_id, WEDNESDAY, red=True)
    owners = ok(two.owner.post(ADAPT_PREVIEW, json=WEEK))
    assert owners["readiness"]["state"] == "red"
    token = owners["proposal"]["preview"]["token"]
    before = everything(two.engine)

    not_generated = NOT_GENERATED.removesuffix(".")
    refused(two.second.post(ADAPT_PREVIEW, json=WEEK), 409, not_generated)
    refused(two.second.post(ADAPT_APPLY, json={**WEEK, "token": token}), 409, not_generated)
    assert everything(two.engine) == before

    a_week(two, two.second_id)
    before = everything(two.engine)
    assert ok(two.second.post(ADAPT_PREVIEW, json=WEEK))["readiness"]["state"] != "red"
    refused(
        two.second.post(ADAPT_APPLY, json={**WEEK, "token": token}),
        409,
        NOT_AS_PREVIEWED.removesuffix("."),
    )
    assert everything(two.engine) == before
    ok(two.owner.post(ADAPT_APPLY, json={**WEEK, "token": token}))


def test_an_account_with_no_athlete_is_refused_as_before_the_first_sync(two: TwoAccounts) -> None:
    (one, *_) = a_week(two, two.owner_id)
    nobody = with_no_athlete(two)
    before = everything(two.engine)

    for response in (
        nobody.post(PREVIEW, json=skip(one)),
        nobody.post(APPLY, json={**skip(one), "token": NO_TOKEN}),
        nobody.get(OPTIONS, params=WEEK),
        nobody.get(CHANGES, params=WEEK),
        nobody.post(ADAPT_PREVIEW, json=WEEK),
        nobody.post(ADAPT_APPLY, json={**WEEK, "token": NO_TOKEN}),
    ):
        refused(response, 409, NO_ATHLETE)
    assert everything(two.engine) == before
