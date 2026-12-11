"""The routes of the commands: preview and apply (spec 12.2, 16; step 11 of stage 3).

On the made-up week of `tests.editing.stored_week`, on the test database, unless a
test generates a week of the reference cyclist through Generate. Every number
expected is worked out by hand beside its test.
"""

import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.db.models import Plan, PlanChange, Threshold
from app.db.models import PlannedSession as PlannedSessionRow
from app.editing.commands import SENTENCES
from app.editing.store import FILE_CHANGED, NOT_AS_PREVIEWED, NOT_GENERATED
from app.main import create_app
from app.methodology.loader import Installed
from app.planner.model import REASONS
from app.planner.store import HOLDS_LOCKED
from tests.api.made_up_plans import ANOTHER_HASH, store_planned
from tests.api.test_plan import a_ready_athlete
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

pytestmark = pytest.mark.db

PREVIEW = "/api/v1/commands/preview"
APPLY = "/api/v1/commands/apply"
WEEKS = "/api/v1/plan/weeks"
CALENDAR = "/api/v1/calendar"
GENERATE = "/api/v1/plan/generate"
THE_WEEK = {"from": "2027-01-18", "to": "2027-01-24"}
TOLERANCE = 1e-9

# The sessions' fields that do not move with an edit, as GET /plan/weeks answers them.
REASON_FILL = {"case": "fill", "sentence": REASONS["fill"]}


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


def body(commands: list[dict[str, Any]], monday: date = MONDAY) -> dict[str, Any]:
    return {"week_start": monday.isoformat(), "commands": commands}


def preview(api: TestClient, commands: list[dict[str, Any]]) -> dict[str, Any]:
    response = api.post(PREVIEW, json=body(commands))
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def apply(api: TestClient, commands: list[dict[str, Any]], token: str) -> dict[str, Any]:
    response = api.post(APPLY, json={**body(commands), "token": token})
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def preview_and_apply(
    api: TestClient, commands: list[dict[str, Any]]
) -> tuple[dict[str, Any], dict[str, Any]]:
    shown = preview(api, commands)
    return shown, apply(api, commands, shown["token"])


def the_week(api: TestClient) -> dict[str, Any]:
    response = api.get(WEEKS, params=THE_WEEK)
    assert response.status_code == 200, response.text
    (found,) = response.json()["weeks"]
    answer: dict[str, Any] = found
    return answer


def by_id(sessions: list[dict[str, Any]]) -> dict[str | None, dict[str, Any]]:
    return {one["id"]: one for one in sessions}


def change_count(engine: Engine) -> int:
    with Session(engine) as session:
        return session.scalar(select(func.count()).select_from(PlanChange)) or 0


def move(session: uuid.UUID, day: str, start: str) -> dict[str, Any]:
    return {"type": "move_session", "session": str(session), "day": day, "start": start}


def one_of(kind: str, session: uuid.UUID) -> dict[str, Any]:
    return {"type": kind, "session": str(session)}


def add(day: str, start: str, template: str, seconds: int | None = None) -> dict[str, Any]:
    return {
        "type": "add_session",
        "day": day,
        "start": start,
        "template": template,
        "seconds": seconds,
    }


# --- login, athlete, refusals -----------------------------------------------------------------


def test_both_routes_need_a_login(anonymous: TestClient, week: StoredWeek) -> None:
    commands = [one_of("skip_session", week.long_ride)]
    assert anonymous.post(PREVIEW, json=body(commands)).status_code == 401
    assert anonymous.post(APPLY, json={**body(commands), "token": "0" * 64}).status_code == 401


def test_before_there_is_an_athlete_both_routes_refuse_as_generate_does(api: TestClient) -> None:
    commands = [one_of("skip_session", uuid.UUID(int=1))]
    for response in (
        api.post(PREVIEW, json=body(commands)),
        api.post(APPLY, json={**body(commands), "token": "0" * 64}),
    ):
        assert response.status_code == 409
        assert response.json()["detail"] == NO_ATHLETE


@pytest.mark.parametrize(
    ("monday", "sentence"),
    [
        (date(2027, 1, 25), NOT_GENERATED),
        (date(2027, 1, 20), NOT_GENERATED),
    ],
)
def test_a_week_not_generated_is_refused_by_both_routes(
    api: TestClient, week: StoredWeek, monday: date, sentence: str
) -> None:
    commands = [one_of("skip_session", week.long_ride)]
    for response in (
        api.post(PREVIEW, json=body(commands, monday)),
        api.post(APPLY, json={**body(commands, monday), "token": "0" * 64}),
    ):
        assert response.status_code == 409
        # The sentence without its full stop, as the plan's refusals.
        assert response.json()["detail"] == "That week has not been generated"
        assert sentence.removesuffix(".") == response.json()["detail"]


@pytest.mark.parametrize("change", ["gone", "another hash"])
def test_a_methodology_file_not_installed_as_it_was_is_refused_by_both_routes(
    api: TestClient, week: StoredWeek, engine: Engine, change: str
) -> None:
    if change == "gone":
        api.app.state.methodologies = Installed([])  # type: ignore[attr-defined]
    else:
        with Session(engine) as session, session.begin():
            session.scalars(select(Plan)).one().methodology_hash = ANOTHER_HASH
    commands = [one_of("skip_session", week.long_ride)]
    for response in (
        api.post(PREVIEW, json=body(commands)),
        api.post(APPLY, json={**body(commands), "token": "0" * 64}),
    ):
        assert response.status_code == 409
        assert response.json()["detail"] == FILE_CHANGED.removesuffix(".")
    assert change_count(engine) == 0


def test_a_commands_refusal_is_a_422_with_its_sentence_and_writes_nothing(
    api: TestClient, week: StoredWeek, engine: Engine
) -> None:
    # The first skip could be applied; the second finds the ride skipped.
    commands = [one_of("skip_session", week.long_ride), one_of("skip_session", week.long_ride)]
    for response in (
        api.post(PREVIEW, json=body(commands)),
        api.post(APPLY, json={**body(commands), "token": "0" * 64}),
    ):
        assert response.status_code == 422
        assert response.json()["detail"] == SENTENCES["skipped_session"]
        assert response.json()["detail"] == "A skipped session is not changed"
    assert change_count(engine) == 0
    assert all(one["skipped"] is False for one in the_week(api)["sessions"])


def test_an_apply_with_a_token_the_week_no_longer_gives_is_refused(
    api: TestClient, week: StoredWeek, engine: Engine
) -> None:
    commands = [one_of("skip_session", week.long_ride)]
    first = preview(api, commands)
    preview_and_apply(api, [one_of("lock_session", week.easy_outdoors)])

    response = api.post(APPLY, json={**body(commands), "token": first["token"]})

    assert response.status_code == 409
    assert response.json()["detail"] == NOT_AS_PREVIEWED.removesuffix(".")
    assert change_count(engine) == 1


@pytest.mark.parametrize(
    "sent",
    [
        {"week_start": "2027-01-18", "commands": []},
        {"week_start": "2027-01-18"},
        {"week_start": "2027-01-18", "commands": [{"type": "teleport_session"}]},
        {
            "week_start": "2027-01-18",
            "commands": [
                {
                    "type": "move_session",
                    "session": str(uuid.UUID(int=1)),
                    "day": "2027-01-22",
                    "start": "18:60",
                }
            ],
        },
        {
            "week_start": "2027-01-18",
            "commands": [
                {
                    "type": "move_session",
                    "session": str(uuid.UUID(int=1)),
                    "day": "2027-01-22",
                    "start": "6pm",
                }
            ],
        },
        {
            "week_start": "2027-01-18",
            "commands": [{"type": "skip_session", "session": str(uuid.UUID(int=1)), "day": "x"}],
        },
    ],
)
def test_another_shape_is_the_frameworks_own_refusal(
    api: TestClient, week: StoredWeek, sent: dict[str, Any]
) -> None:
    response = api.post(PREVIEW, json=sent)
    assert response.status_code == 422
    # The framework's own 422 is a list, not one of our sentences.
    assert isinstance(response.json()["detail"], list)
    response = api.post(APPLY, json={**sent, "token": "0" * 64})
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)


def test_an_apply_needs_a_token_of_64_hex_characters(api: TestClient, week: StoredWeek) -> None:
    commands = [one_of("skip_session", week.long_ride)]
    for token in ("", "A" * 64, "0" * 63):
        response = api.post(APPLY, json={**body(commands), "token": token})
        assert response.status_code == 422
        assert isinstance(response.json()["detail"], list)


# --- the commands one by one --------------------------------------------------------------------


def test_each_of_the_ten_commands_through_the_routes(
    api: TestClient, week: StoredWeek, engine: Engine
) -> None:
    steps: list[dict[str, Any]] = [
        one_of("lock_session", week.long_ride),
        one_of("unlock_session", week.long_ride),
        move(week.easy_indoors, "2027-01-22", "18:00"),
        {
            "type": "swap_sessions",
            "one": str(week.long_intervals),
            "other": str(week.short_intervals),
        },
        {
            "type": "replace_session",
            "session": str(week.easy_outdoors),
            "template": "bike_endurance_trainer",
        },
        {"type": "resize_session", "session": str(week.long_ride), "seconds": 9_000},
        {"type": "change_level", "session": str(week.long_intervals), "level": 1},
        one_of("skip_session", week.easy_indoors),
        one_of("delete_session", week.easy_outdoors),
        add("2027-01-22", "17:00", "bike_endurance_trainer", 2_700),
    ]
    for step in steps:
        preview_and_apply(api, [step])

    assert change_count(engine) == 10
    found = by_id(the_week(api)["sessions"])
    long_ride = found[str(week.long_ride)]
    # Locked and unlocked again; then resized, which locks it.
    assert (long_ride["seconds"], long_ride["origin"], long_ride["locked"]) == (
        9_000,
        "manual",
        True,
    )
    # Swapped: the long intervals take Thursday 17:30, the short ones Tuesday 17:30.
    assert (found[str(week.long_intervals)]["day"], found[str(week.long_intervals)]["start"]) == (
        "2027-01-21",
        "17:30",
    )
    assert found[str(week.short_intervals)]["day"] == "2027-01-19"
    # Level 1 of the long intervals: 20 + 4 x (8 + 2) + 15 = 75 min.
    assert (
        found[str(week.long_intervals)]["level"],
        found[str(week.long_intervals)]["seconds"],
    ) == (
        1,
        4_500,
    )
    # Moved to Friday 18:00, then skipped: listed and marked.
    assert (found[str(week.easy_indoors)]["day"], found[str(week.easy_indoors)]["skipped"]) == (
        "2027-01-22",
        True,
    )
    # Replaced by the indoor ride, then deleted: listed nowhere.
    assert str(week.easy_outdoors) not in found
    (added,) = [one for key, one in found.items() if key not in {str(i) for i in week.ids}]
    assert (added["day"], added["start"], added["seconds"]) == ("2027-01-22", "17:00", 2_700)
    with Session(engine) as session:
        replaced = session.get_one(PlannedSessionRow, week.easy_outdoors)
        # The replacement kept the old ride's 5,400 s, its day and start.
        assert (replaced.template_id, replaced.seconds, replaced.status) == (
            "bike_endurance_trainer",
            5_400,
            "deleted",
        )


def test_a_move_through_the_routes_field_by_field(
    api: TestClient, week: StoredWeek, engine: Engine
) -> None:
    before = by_id(the_week(api)["sessions"])[str(week.easy_indoors)]
    shown, answer = preview_and_apply(api, [move(week.easy_indoors, "2027-01-22", "18:00")])

    # The ride of 3,600 s at 0.56 to 0.75 of FTP: 1 h x 0.655^2 x 100 = 42.9025.
    expected = {
        "id": str(week.easy_indoors),
        "day": "2027-01-22",
        "start": "18:00",
        "seconds": 3_600,
        "title": "Endurance ride indoors",
        "sport": "bike",
        "environment": "trainer",
        "key": False,
        "level": None,
        "reason": REASON_FILL,
        "brick": None,
        "double": None,
        "origin": "manual",
        "locked": True,
        "skipped": False,
        # Inside its window: no warning names it.
        "warned": False,
        "edited_outside": None,
        "written": False,
    }
    moved = by_id(answer["week"]["sessions"])[str(week.easy_indoors)]
    assert moved["load"] == pytest.approx(42.9025, abs=TOLERANCE)
    assert {key: value for key, value in moved.items() if key != "load"} == expected
    assert moved["load"] == before["load"]
    # The preview's after side shows it the same, and its before side as it was,
    # each marked as touched by the change; no other session is marked.
    assert by_id(shown["after"]["sessions"])[str(week.easy_indoors)] == {**moved, "changed": True}
    assert by_id(shown["before"]["sessions"])[str(week.easy_indoors)] == {
        **before,
        "changed": True,
    }
    for side in ("before", "after"):
        assert [one["id"] for one in shown[side]["sessions"] if one["changed"]] == [
            str(week.easy_indoors)
        ]
    assert before["origin"] == "engine"
    assert before["locked"] is False
    # Wednesday's ride now comes after Thursday's intervals, by day and start.
    assert [one["day"] for one in answer["week"]["sessions"]] == [
        "2027-01-19",
        "2027-01-21",
        "2027-01-22",
        "2027-01-23",
        "2027-01-24",
    ]
    with Session(engine) as session:
        stored = session.get_one(PlannedSessionRow, week.easy_indoors)
        assert (stored.local_date, stored.start_time.isoformat()) == (date(2027, 1, 22), "18:00:00")
        assert (stored.origin, stored.locked, stored.status) == ("manual", True, "planned")


def test_a_resize_through_the_routes_field_by_field(api: TestClient, week: StoredWeek) -> None:
    before = the_week(api)
    shown, answer = preview_and_apply(
        api, [{"type": "resize_session", "session": str(week.easy_indoors), "seconds": 5_400}]
    )

    resized = by_id(answer["week"]["sessions"])[str(week.easy_indoors)]
    # 1.5 h x 0.655^2 x 100 = 64.35375, in place of 42.9025: the week gains 21.45125
    # and 1,800 s.
    assert resized["seconds"] == 5_400
    assert resized["load"] == pytest.approx(64.35375, abs=TOLERANCE)
    assert (resized["origin"], resized["locked"]) == ("manual", True)
    assert answer["week"]["seconds"] == before["seconds"] + 1_800
    assert answer["week"]["load"] == pytest.approx(before["load"] + 21.45125, abs=1e-9)
    assert shown["after"]["seconds"] == answer["week"]["seconds"]


def test_an_add_through_the_routes_field_by_field(
    api: TestClient, week: StoredWeek, engine: Engine
) -> None:
    commands = [add("2027-01-22", "17:15", "bike_endurance_trainer", 2_700)]
    shown, answer = preview_and_apply(api, commands)

    # 0.75 h x 0.655^2 x 100 = 32.176875.
    expected = {
        "day": "2027-01-22",
        "start": "17:15",
        "seconds": 2_700,
        "title": "Endurance ride indoors",
        "sport": "bike",
        "environment": "trainer",
        "key": False,
        "level": None,
        "reason": REASON_FILL,
        "brick": None,
        "double": None,
        "origin": "manual",
        "locked": True,
        "skipped": False,
        # Inside its window: no warning names it.
        "warned": False,
        "edited_outside": None,
        "written": False,
    }
    (in_preview,) = [one for one in shown["after"]["sessions"] if one["id"] is None]
    assert in_preview["load"] == pytest.approx(32.176875, abs=TOLERANCE)
    assert {
        key: value for key, value in in_preview.items() if key not in {"id", "load", "changed"}
    } == expected
    assert all(one["id"] is not None for one in shown["before"]["sessions"])
    # The added session alone is marked as touched, and nothing before the change.
    assert [one["id"] for one in shown["after"]["sessions"] if one["changed"]] == [None]
    assert not any(one["changed"] for one in shown["before"]["sessions"])
    ids = {str(one) for one in week.ids}
    (stored,) = [one for one in answer["week"]["sessions"] if one["id"] not in ids]
    assert {key: value for key, value in stored.items() if key not in {"id", "load"}} == expected
    assert stored["load"] == in_preview["load"]
    with Session(engine) as session:
        row = session.get_one(PlannedSessionRow, uuid.UUID(stored["id"]))
        assert row.time_in_zones == {"low": 2700, "moderate": 0, "high": 0}


def test_the_same_apply_twice_answers_the_same_and_stores_one_change(
    api: TestClient, week: StoredWeek, engine: Engine
) -> None:
    commands = [move(week.easy_indoors, "2027-01-22", "20:30")]
    shown, first = preview_and_apply(api, commands)

    second = apply(api, commands, shown["token"])

    assert second == first
    assert change_count(engine) == 1
    # Friday 20:30 is past the end of the evening window: a new violation, kept with
    # the change and answered with its sentence.
    outside = [one for one in first["violations"] if one["case"] == "outside_window"]
    assert outside == [
        {
            "invariant": "S-WINDOW",
            "case": "outside_window",
            "sentence": outside[0]["sentence"],
            "day": "2027-01-22",
            "start": "20:30",
            "new": True,
        }
    ]
    assert [
        one for one in shown["after"]["violations"] if one["case"] == "outside_window"
    ] == outside
    assert all(one["new"] is False for one in shown["before"]["violations"])


# --- what an edited week adds up to ---------------------------------------------------------


def test_an_edited_week_adds_up_the_same_everywhere(api: TestClient, week: StoredWeek) -> None:
    shown, answer = preview_and_apply(
        api,
        [
            {"type": "resize_session", "session": str(week.easy_indoors), "seconds": 5_400},
            one_of("skip_session", week.easy_outdoors),
            add("2027-01-22", "17:15", "bike_endurance_trainer", 2_700),
        ],
    )
    after = shown["after"]
    weekly = the_week(api)
    (calendar_week,) = api.get(CALENDAR, params=THE_WEEK).json()["weeks"]
    planned = calendar_week["planned"]

    assert answer["week"] == weekly
    assert after["load"] == weekly["load"] == planned["load"]
    assert after["seconds"] == weekly["seconds"] == planned["seconds"]
    assert after["by_sport"] == weekly["by_sport"]
    assert after["intensity"] == planned["intensity"]
    # The five that stand: 3,900 + 5,400 + 3,780 + 10,800 + 2,700 = 26,580 s,
    # the skipped Sunday ride left out.
    assert weekly["seconds"] == 26_580
    assert [one["sport"] for one in after["by_sport"]] == ["bike"]


# --- Generate and a locked week ---------------------------------------------------------------


def test_generate_again_is_refused_while_the_week_holds_a_locked_session(
    api: TestClient, engine: Engine
) -> None:
    with Session(engine) as session, session.begin():
        athlete_id = a_ready_athlete(session).id
    response = api.post(GENERATE, json={"week_start": "2027-01-18"})
    assert response.status_code == 200, response.text
    # The week's first session, moved a quarter of an hour later on its own day.
    first = the_week(api)["sessions"][0]
    target = uuid.UUID(first["id"])
    later = "06:15" if first["start"] != "06:15" else "06:30"
    preview_and_apply(api, [move(target, first["day"], later)])
    # Another input: an FTP of 260 from 1 December, so Generate makes another plan.
    with Session(engine) as session, session.begin():
        session.add(
            Threshold(
                athlete_id=athlete_id,
                sport="bike",
                kind="ftp",
                value=260.0,
                source="manual",
                valid_from=date(2026, 12, 2),
                confirmed_at=datetime(2027, 1, 13, 10, 0, tzinfo=UTC),
            )
        )

    refused = api.post(GENERATE, json={"week_start": "2027-01-18", "replace": True})
    assert refused.status_code == 409
    assert refused.json()["detail"] == HOLDS_LOCKED.removesuffix(".")

    preview_and_apply(api, [one_of("unlock_session", target)])
    again = api.post(GENERATE, json={"week_start": "2027-01-18", "replace": True})
    assert again.status_code == 200, again.text


# --- a revert through the routes (step 13 of stage 3) -------------------------------------------


def revert(change: str) -> dict[str, Any]:
    return {"type": "revert_change", "change": change}


def test_a_move_reverted_through_the_routes_is_as_it_was(
    api: TestClient, week: StoredWeek, engine: Engine
) -> None:
    as_it_was = by_id(the_week(api)["sessions"])[str(week.easy_indoors)]
    _, moved = preview_and_apply(api, [move(week.easy_indoors, "2027-01-22", "18:00")])

    shown, answer = preview_and_apply(api, [revert(moved["change"])])

    back = by_id(answer["week"]["sessions"])[str(week.easy_indoors)]
    assert back == as_it_was
    assert (back["day"], back["start"], back["origin"], back["locked"]) == (
        "2027-01-20",
        "17:30",
        "engine",
        False,
    )
    # The preview marks the one session the revert sets back, on both sides.
    for side in ("before", "after"):
        assert [one["id"] for one in shown[side]["sessions"] if one["changed"]] == [
            str(week.easy_indoors)
        ]
    assert change_count(engine) == 2
    # The same apply twice stores one change.
    assert apply(api, [revert(moved["change"])], shown["token"]) == answer
    assert change_count(engine) == 2


def test_an_added_session_reverted_leaves_the_week_edited(
    api: TestClient, week: StoredWeek, engine: Engine
) -> None:
    _, added = preview_and_apply(api, [add("2027-01-22", "17:15", "bike_endurance_trainer", 2_700)])

    _, answer = preview_and_apply(api, [revert(added["change"])])

    ids = {str(one) for one in week.ids}
    # Listed nowhere, but its row stays, deleted and manual: the week is still edited.
    assert [one["id"] for one in answer["week"]["sessions"]] == [str(one) for one in week.ids]
    assert answer["week"]["edited"] is True
    assert the_week(api)["edited"] is True
    with Session(engine) as session:
        (row,) = session.scalars(
            select(PlannedSessionRow).where(
                PlannedSessionRow.id.not_in([uuid.UUID(one) for one in ids])
            )
        ).all()
        assert (row.status, row.origin) == ("deleted", "manual")


def test_a_skip_undone_through_the_routes_stands_again(api: TestClient, week: StoredWeek) -> None:
    _, skipped = preview_and_apply(api, [one_of("skip_session", week.long_ride)])
    assert by_id(the_week(api)["sessions"])[str(week.long_ride)]["skipped"] is True

    preview_and_apply(api, [revert(skipped["change"])])

    assert by_id(the_week(api)["sessions"])[str(week.long_ride)]["skipped"] is False


def refused_with(api: TestClient, commands: list[dict[str, Any]]) -> list[tuple[int, Any]]:
    return [
        (response.status_code, response.json()["detail"])
        for response in (
            api.post(PREVIEW, json=body(commands)),
            api.post(APPLY, json={**body(commands), "token": "0" * 64}),
        )
    ]


def test_each_refusal_of_a_revert_is_a_422_with_its_sentence_and_writes_nothing(
    api: TestClient, week: StoredWeek, engine: Engine, clock: Clock
) -> None:
    _, skipped = preview_and_apply(api, [one_of("skip_session", week.long_ride)])
    _, locked = preview_and_apply(api, [one_of("lock_session", week.easy_outdoors)])
    preview_and_apply(api, [revert(locked["change"])])
    count = change_count(engine)

    beside = [revert(skipped["change"]), one_of("lock_session", week.long_ride)]
    assert refused_with(api, beside) == [(422, "A change is reverted on its own")] * 2
    unknown = [revert(str(uuid.UUID(int=7)))]
    assert refused_with(api, unknown) == [(422, "There is no such change of this week")] * 2
    # The lock was reverted: the Sunday ride is already as it was before it.
    already = [revert(locked["change"])]
    assert (
        refused_with(api, already)
        == [(422, "The sessions of that change are already as they were before it")] * 2
    )
    # On Sunday the 24th at noon, Saturday's long ride is on a day that has passed.
    clock.now = datetime(2027, 1, 24, 15, 0, tzinfo=UTC)
    past = [revert(skipped["change"])]
    assert (
        refused_with(api, past)
        == [(422, "A change that reaches a day that has passed is not reverted")] * 2
    )
    assert change_count(engine) == count


def test_a_change_of_an_earlier_plan_is_no_such_change(
    api: TestClient, week: StoredWeek, engine: Engine
) -> None:
    # A skip locks nothing, so the week holds nothing locked and listed.
    _, skipped = preview_and_apply(api, [one_of("skip_session", week.long_ride)])
    store_planned(
        engine,
        week.athlete_id,
        MONDAY,
        sessions(),
        polarized(),
        made_at=MADE_AT + timedelta(hours=1),
        parameters=dict(PARAMETERS),
    )

    assert (
        refused_with(api, [revert(skipped["change"])]) == [(422, SENTENCES["no_such_change"])] * 2
    )


def test_a_revert_of_a_week_whose_file_is_gone_is_the_stores_409(
    api: TestClient, week: StoredWeek, engine: Engine
) -> None:
    _, skipped = preview_and_apply(api, [one_of("skip_session", week.long_ride)])
    api.app.state.methodologies = Installed([])  # type: ignore[attr-defined]

    assert (
        refused_with(api, [revert(skipped["change"])])
        == [(409, FILE_CHANGED.removesuffix("."))] * 2
    )
    assert change_count(engine) == 1


def test_a_revert_applied_after_the_week_moved_is_not_as_previewed(
    api: TestClient, week: StoredWeek, engine: Engine
) -> None:
    _, skipped = preview_and_apply(api, [one_of("skip_session", week.long_ride)])
    shown = preview(api, [revert(skipped["change"])])
    preview_and_apply(api, [one_of("lock_session", week.easy_outdoors)])

    response = api.post(APPLY, json={**body([revert(skipped["change"])]), "token": shown["token"]})

    assert response.status_code == 409
    assert response.json()["detail"] == NOT_AS_PREVIEWED.removesuffix(".")
    assert change_count(engine) == 2
