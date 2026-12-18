"""The route of a week's history: GET /changes (spec 12.4, 16; step 13 of stage 3).

On the made-up week of `tests.editing.stored_week`, on the test database: a week of the
bike alone in the build phase of the shipped Polarized file, from Monday 18 to Sunday
24 January 2027, edited on Wednesday the 13th at 12:00 in São Paulo (15:00 UTC), so
every change is stored at that instant and they follow one another by id. Every field
expected is written out by hand from the week's sessions and the commands applied.
"""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.db.models import Plan
from app.editing.store import FILE_CHANGED
from app.main import create_app
from app.methodology.loader import Installed
from app.planner.model import REASONS
from tests.api.made_up_plans import ANOTHER_HASH, store_planned
from tests.conftest import TEST_PASSWORD, make_settings
from tests.editing.stored_week import (
    MADE_AT,
    MONDAY,
    NOW,
    PARAMETERS,
    StoredWeek,
    a_stored_week,
    polarized,
    sessions,
)
from tests.editing.test_store import every_table

pytestmark = pytest.mark.db

CHANGES = "/api/v1/changes"
PREVIEW = "/api/v1/commands/preview"
APPLY = "/api/v1/commands/apply"
TOLERANCE = 1e-9

# The instants of the made-up week: the plan made at 14:00 UTC, every change at 15:00.
PLAN_MADE_AT = "2027-01-13T14:00:00Z"
CHANGED_AT = "2027-01-13T15:00:00Z"

# The sentences of a revert refused, as the commands' 422 says them.
ALREADY_AS_BEFORE = "The sessions of that change are already as they were before it"
PAST_CHANGE = "A change that reaches a day that has passed is not reverted"


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock(NOW)


@pytest.fixture
def anonymous(migrated_database: str, clock: Clock) -> Iterator[TestClient]:
    app = create_app(make_settings(database_url=migrated_database))
    app.state.clock = clock
    app.state.methodologies = Installed([polarized()])
    with TestClient(app) as client:
        yield client


@pytest.fixture
def api(anonymous: TestClient) -> TestClient:
    assert anonymous.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
    return anonymous


@pytest.fixture
def week(engine: Engine) -> StoredWeek:
    return a_stored_week(engine)


def history(api: TestClient, week_start: str = "2027-01-18") -> dict[str, Any]:
    response = api.get(CHANGES, params={"week_start": week_start})
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def changed(api: TestClient, commands: list[dict[str, Any]]) -> dict[str, Any]:
    """Preview and apply the commands; the apply's answer."""
    sent = {"week_start": "2027-01-18", "commands": commands}
    shown = api.post(PREVIEW, json=sent)
    assert shown.status_code == 200, shown.text
    applied = api.post(APPLY, json={**sent, "token": shown.json()["token"]})
    assert applied.status_code == 200, applied.text
    answer: dict[str, Any] = applied.json()
    return answer


def move(session: uuid.UUID, day: str, start: str) -> dict[str, Any]:
    return {"type": "move_session", "session": str(session), "day": day, "start": start}


def one_of(kind: str, session: uuid.UUID) -> dict[str, Any]:
    return {"type": kind, "session": str(session)}


def add(day: str, start: str, seconds: int) -> dict[str, Any]:
    return {
        "type": "add_session",
        "day": day,
        "start": start,
        "template": "bike_endurance_trainer",
        "seconds": seconds,
    }


def revert(change: str) -> dict[str, Any]:
    return {"type": "revert_change", "change": change}


def without_load(session: dict[str, Any] | None) -> dict[str, Any] | None:
    return None if session is None else {k: v for k, v in session.items() if k != "load"}


# --- login, athlete, refusals -----------------------------------------------------------------


def test_the_history_needs_a_login(anonymous: TestClient, week: StoredWeek) -> None:
    assert anonymous.get(CHANGES, params={"week_start": "2027-01-18"}).status_code == 401


def test_before_there_is_an_athlete_the_history_is_refused(api: TestClient) -> None:
    response = api.get(CHANGES, params={"week_start": "2027-01-18"})

    assert response.status_code == 409
    assert response.json()["detail"] == NO_ATHLETE


@pytest.mark.parametrize("week_start", ["2027-01-25", "2027-01-20"])
def test_the_history_of_a_week_not_generated_is_refused(
    api: TestClient, week: StoredWeek, week_start: str
) -> None:
    response = api.get(CHANGES, params={"week_start": week_start})

    assert response.status_code == 409
    assert response.json()["detail"] == "That week has not been generated"


# --- what it answers --------------------------------------------------------------------------


def test_a_week_nobody_changed_answers_its_one_plan_with_no_changes(
    api: TestClient, week: StoredWeek, engine: Engine
) -> None:
    with Session(engine) as session:
        plan_id = session.scalars(select(Plan.id)).one()

    assert history(api) == {
        "week_start": "2027-01-18",
        "week_end": "2027-01-24",
        "refused": None,
        "plans": [
            {
                "plan": str(plan_id),
                "made_at": PLAN_MADE_AT,
                "current": True,
                # Made with no brief (step 8 of stage 4).
                "brief_by": None,
                "brief_why": None,
                "changes": [],
            }
        ],
    }


def test_a_week_with_several_changes_answers_them_newest_first(
    api: TestClient, week: StoredWeek
) -> None:
    moved = changed(api, [move(week.easy_indoors, "2027-01-22", "18:00")])
    resized = changed(
        api, [{"type": "resize_session", "session": str(week.easy_indoors), "seconds": 5_400}]
    )
    skipped = changed(api, [one_of("skip_session", week.long_ride)])
    deleted = changed(api, [one_of("delete_session", week.easy_outdoors)])
    added = changed(api, [add("2027-01-20", "17:30", 2_700)])
    reverted = changed(api, [revert(skipped["change"])])

    answer = history(api)

    (plan,) = answer["plans"]
    assert plan["current"] is True
    entries = plan["changes"]
    ids = [moved, resized, skipped, deleted, added, reverted]
    assert [one["id"] for one in entries] == [one["change"] for one in reversed(ids)]
    assert [one["kinds"] for one in entries] == [
        ["revert_change"],
        ["add_session"],
        ["delete_session"],
        ["skip_session"],
        ["resize_session"],
        ["move_session"],
    ]
    assert all(one["made_at"] == CHANGED_AT and one["actor"] == "athlete" for one in entries)
    assert [one["reverts"] for one in entries] == [
        {"id": skipped["change"], "made_at": CHANGED_AT},
        None,
        None,
        None,
        None,
        None,
    ]
    # The skip is reverted by the newest change.
    assert [one["reverted"] for one in entries] == [False, False, False, True, False, False]
    # The resize changed the moved ride again; the revert changed the skipped ride again.
    assert [one["changed_later"] for one in entries] == [False, False, False, True, False, True]
    assert [one["newest"] for one in entries] == [True, False, False, False, False, False]
    # The skip is already reverted: every session of it is as it was before it.
    assert [one["takes_revert"] for one in entries] == [True, True, True, False, True, True]
    assert [one["refused"] for one in entries] == [None, None, None, ALREADY_AS_BEFORE, None, None]
    # The rules broken after each change, as its apply answered them.
    assert [one["violations"] for one in entries] == [one["violations"] for one in reversed(ids)]

    by_kind = {one["kinds"][0]: one for one in entries}
    # The move: Wednesday's ride of 3,600 s at 17:30, made by the engine, to Friday at
    # 18:00, made by hand and locked. 1 h x 0.655^2 x 100 = 42.9025.
    ride = {
        "id": str(week.easy_indoors),
        "day": "2027-01-20",
        "start": "17:30",
        "seconds": 3_600,
        "title": "Endurance ride indoors",
        "sport": "bike",
        "environment": "trainer",
        "key": False,
        "level": None,
        "reason": {"case": "fill", "sentence": REASONS["fill"]},
        "brick": None,
        "double": None,
        "origin": "engine",
        "locked": False,
        "skipped": False,
        "warned": False,
        "edited_outside": None,
        "written": False,
        "deleted": False,
    }
    (one_session,) = by_kind["move_session"]["sessions"]
    assert without_load(one_session["before"]) == ride
    assert without_load(one_session["after"]) == {
        **ride,
        "day": "2027-01-22",
        "start": "18:00",
        "origin": "manual",
        "locked": True,
    }
    assert one_session["before"]["load"] == pytest.approx(42.9025, abs=TOLERANCE)
    assert one_session["after"]["load"] == pytest.approx(42.9025, abs=TOLERANCE)
    # The resize: 5,400 s, 1.5 h x 0.655^2 x 100 = 64.35375.
    (one_session,) = by_kind["resize_session"]["sessions"]
    assert (one_session["before"]["seconds"], one_session["after"]["seconds"]) == (3_600, 5_400)
    assert one_session["after"]["load"] == pytest.approx(64.35375, abs=TOLERANCE)
    # The skip, and its revert the other way round.
    (one_session,) = by_kind["skip_session"]["sessions"]
    assert one_session["before"]["id"] == str(week.long_ride)
    assert (one_session["before"]["skipped"], one_session["after"]["skipped"]) == (False, True)
    (one_session,) = by_kind["revert_change"]["sessions"]
    assert (one_session["before"]["skipped"], one_session["after"]["skipped"]) == (True, False)
    assert (one_session["after"]["origin"], one_session["after"]["locked"]) == ("engine", False)
    # The delete: deleted after it, neither skipped nor deleted before.
    (one_session,) = by_kind["delete_session"]["sessions"]
    assert one_session["before"]["id"] == str(week.easy_outdoors)
    assert (one_session["before"]["deleted"], one_session["after"]["deleted"]) == (False, True)
    assert one_session["after"]["skipped"] is False
    # The add: nothing before it; after it, the new ride with its stored id.
    (one_session,) = by_kind["add_session"]["sessions"]
    assert one_session["before"] is None
    new_ids = {one["id"] for one in added["week"]["sessions"]} - {str(one) for one in week.ids}
    assert {one_session["after"]["id"]} == new_ids
    assert (
        one_session["after"]["day"],
        one_session["after"]["start"],
        one_session["after"]["seconds"],
        one_session["after"]["deleted"],
    ) == ("2027-01-20", "17:30", 2_700, False)


def test_a_revert_of_a_revert_makes_the_first_change_not_reverted_again(
    api: TestClient, week: StoredWeek
) -> None:
    skipped = changed(api, [one_of("skip_session", week.long_ride)])
    undone = changed(api, [revert(skipped["change"])])
    redone = changed(api, [revert(undone["change"])])

    (plan,) = history(api)["plans"]

    assert [one["id"] for one in plan["changes"]] == [
        redone["change"],
        undone["change"],
        skipped["change"],
    ]
    assert [one["reverted"] for one in plan["changes"]] == [False, True, False]
    assert [
        None if one["reverts"] is None else one["reverts"]["id"] for one in plan["changes"]
    ] == [
        undone["change"],
        skipped["change"],
        None,
    ]
    # The skip stands again, so the revert the redo reverted is the one already as before.
    assert [one["refused"] for one in plan["changes"]] == [None, ALREADY_AS_BEFORE, None]


def test_a_week_generated_again_lists_both_plans_the_earlier_read_only(
    api: TestClient, week: StoredWeek, engine: Engine
) -> None:
    # A skip, which locks nothing.
    skipped = changed(api, [one_of("skip_session", week.long_ride)])
    store_planned(
        engine,
        week.athlete_id,
        MONDAY,
        sessions(),
        polarized(),
        made_at=MADE_AT + timedelta(hours=1),
        parameters=dict(PARAMETERS),
    )

    newer, earlier = history(api)["plans"]

    assert (newer["current"], newer["made_at"], newer["changes"]) == (
        True,
        "2027-01-13T15:00:00Z",
        [],
    )
    assert (earlier["current"], earlier["made_at"]) == (False, PLAN_MADE_AT)
    (entry,) = earlier["changes"]
    assert entry["id"] == skipped["change"]
    assert (
        entry["takes_revert"],
        entry["refused"],
        entry["changed_later"],
        entry["newest"],
        entry["reverted"],
    ) == (False, None, False, False, False)
    (one_session,) = entry["sessions"]
    assert (one_session["before"]["skipped"], one_session["after"]["skipped"]) == (False, True)


@pytest.mark.parametrize("change", ["gone", "another hash"])
def test_a_file_no_longer_installed_answers_the_history_with_the_weeks_refusal(
    api: TestClient, week: StoredWeek, engine: Engine, change: str
) -> None:
    changed(api, [one_of("skip_session", week.long_ride)])
    if change == "gone":
        api.app.state.methodologies = Installed([])  # type: ignore[attr-defined]
    else:
        with Session(engine) as session, session.begin():
            session.scalars(select(Plan)).one().methodology_hash = ANOTHER_HASH

    answer = history(api)

    assert answer["refused"] == FILE_CHANGED.removesuffix(".")
    assert answer["refused"] == (
        "This week was made with a methodology file that is no longer installed."
        " It cannot be edited"
    )
    ((entry,),) = [one["changes"] for one in answer["plans"]]
    assert (entry["takes_revert"], entry["refused"], entry["newest"]) == (False, None, True)


def test_the_history_writes_nothing(api: TestClient, week: StoredWeek, engine: Engine) -> None:
    changed(api, [one_of("skip_session", week.long_ride)])
    changed(api, [add("2027-01-22", "17:15", 2_700)])
    tables = every_table(engine)

    history(api)

    assert every_table(engine) == tables


# --- the route and the command agree ------------------------------------------------------------


def test_takes_revert_is_true_exactly_when_the_preview_of_the_revert_answers(
    api: TestClient, week: StoredWeek, clock: Clock
) -> None:
    moved = changed(api, [move(week.long_intervals, "2027-01-19", "18:00")])
    skipped = changed(api, [one_of("skip_session", week.long_ride)])
    changed(api, [revert(skipped["change"])])
    changed(api, [add("2027-01-22", "17:15", 2_700)])
    changed(api, [one_of("lock_session", week.easy_outdoors)])
    # On Wednesday the 20th at noon, Tuesday has passed.
    clock.now = datetime(2027, 1, 20, 15, 0, tzinfo=UTC)

    (plan,) = history(api)["plans"]

    refusals = {one["id"]: one["refused"] for one in plan["changes"]}
    assert refusals[moved["change"]] == PAST_CHANGE
    assert refusals[skipped["change"]] == ALREADY_AS_BEFORE
    assert sum(one["takes_revert"] for one in plan["changes"]) == 3
    for entry in plan["changes"]:
        response = api.post(
            PREVIEW, json={"week_start": "2027-01-18", "commands": [revert(entry["id"])]}
        )
        if entry["takes_revert"]:
            assert response.status_code == 200, response.text
            assert entry["refused"] is None
        else:
            assert response.status_code == 422
            assert response.json()["detail"] == entry["refused"]
