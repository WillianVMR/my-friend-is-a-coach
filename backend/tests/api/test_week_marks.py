"""A generated week says it was edited and carries its warnings, and a session whether one
names it (spec 4.1, 4.2, 12.2, 16; step 12 of stage 3).

On the made-up week of `tests.editing.stored_week`, on the test database, unless a test
generates a week of the reference cyclist through Generate. A ruling approved with the
plan: the warnings are the violations stored with the week's newest change, not judged
again when read, and the server matches a session with them by its day and start.
"""

import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.db.models import Threshold
from app.main import create_app
from app.methodology.loader import Installed
from app.planner.model import REASONS
from tests.api.test_plan import a_ready_athlete
from tests.conftest import TEST_PASSWORD, make_settings
from tests.editing.stored_week import NOW, StoredWeek, a_stored_week, polarized

pytestmark = pytest.mark.db

PREVIEW = "/api/v1/commands/preview"
APPLY = "/api/v1/commands/apply"
WEEKS = "/api/v1/plan/weeks"
CALENDAR = "/api/v1/calendar"
PLAN = "/api/v1/plan"
GENERATE = "/api/v1/plan/generate"
THE_WEEK = {"from": "2027-01-18", "to": "2027-01-24"}
TOLERANCE = 1e-9

# Friday 20:30 is past the end of the evening window, 17:00 to 20:00: S-WINDOW at that
# day and start.
OUTSIDE = {
    "invariant": "S-WINDOW",
    "case": "outside_window",
    "sentence": "This session does not lie inside one of the day's windows.",
    "day": "2027-01-22",
    "start": "20:30",
    "new": True,
}

# The made-up week projects from no fitness, so its planned load raises fitness more than
# the phase allows before any change: W-RAMP of the whole week.
RAMP = {
    "invariant": "W-RAMP",
    "case": "above_max",
    "sentence": "The week's planned load raises fitness by more than the methodology allows.",
    "day": None,
    "start": None,
    "new": False,
}


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def api(migrated_database: str) -> Iterator[TestClient]:
    app = create_app(make_settings(database_url=migrated_database))
    app.state.clock = Clock(NOW)
    app.state.methodologies = Installed([polarized()])
    with TestClient(app) as client:
        assert client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
        yield client


@pytest.fixture
def week(engine: Engine) -> StoredWeek:
    return a_stored_week(engine)


def read(api: TestClient, path: str, params: dict[str, str] | None = None) -> Any:
    response = api.get(path, params=params)
    assert response.status_code == 200, response.text
    return response.json()


def the_week(api: TestClient) -> dict[str, Any]:
    (found,) = read(api, WEEKS, THE_WEEK)["weeks"]
    answer: dict[str, Any] = found
    return answer


def calendar_week(api: TestClient) -> dict[str, Any]:
    (found,) = read(api, CALENDAR, THE_WEEK)["weeks"]
    answer: dict[str, Any] = found
    return answer


def preview_and_apply(api: TestClient, commands: list[dict[str, Any]]) -> dict[str, Any]:
    body = {"week_start": "2027-01-18", "commands": commands}
    shown = api.post(PREVIEW, json=body)
    assert shown.status_code == 200, shown.text
    applied = api.post(APPLY, json={**body, "token": shown.json()["token"]})
    assert applied.status_code == 200, applied.text
    answer: dict[str, Any] = applied.json()
    return answer


def move(session: uuid.UUID, day: str, start: str) -> dict[str, Any]:
    return {"type": "move_session", "session": str(session), "day": day, "start": start}


def one_of(kind: str, session: uuid.UUID) -> dict[str, Any]:
    return {"type": kind, "session": str(session)}


def warned_ids(sessions: list[dict[str, Any]]) -> set[str]:
    return {one["id"] for one in sessions if one["warned"]}


# --- a week never edited ------------------------------------------------------------------------


def test_a_week_never_edited_has_no_mark_and_answers_as_before(
    api: TestClient, week: StoredWeek
) -> None:
    found = the_week(api)

    assert found["edited"] is False
    assert found["warnings"] == []
    assert all(one["warned"] is False for one in found["sessions"])
    # Every other field as before step 12: the week's own, and Wednesday's ride's.
    assert {
        key: value
        for key, value in found.items()
        if key not in {"sessions", "load", "by_sport", "limited_by", "left_out"}
    } == {
        "week_start": "2027-01-18",
        "week_end": "2027-01-24",
        "made_on": found["made_on"],
        "phase": "build",
        "kind": found["kind"],
        "planned_days": 7,
        "target_load": found["target_load"],
        "set_by": found["set_by"],
        # 3,900 + 3,600 + 3,780 + 10,800 + 5,400 s.
        "seconds": 27_480,
        "above_target": found["above_target"],
        "brief": None,
        # Made with no split of the athlete's (events, stage 3).
        "own_split": None,
        # Its plan read no event near it (step 15 of stage 3, part 2).
        "events": [],
        # Made on a file that plans no double day (double-threshold days, stage 3).
        "doubles_left_out": [],
        # Its plan was asked for no benchmark ride (step B4, part 2).
        "benchmark_left_out": None,
        # Its plan read no marker goal (step 16 of stage 3, part 2).
        "focus": None,
        "test": None,
        "edited": False,
        "warnings": [],
    }
    ride = {one["id"]: one for one in found["sessions"]}[str(week.easy_indoors)]
    # The ride of 3,600 s at 0.56 to 0.75 of FTP: 1 h x 0.655^2 x 100 = 42.9025.
    assert ride["load"] == pytest.approx(42.9025, abs=TOLERANCE)
    assert {key: value for key, value in ride.items() if key != "load"} == {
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
    }
    planned = calendar_week(api)["planned"]
    assert (planned["edited"], planned["warnings"]) == (False, [])
    days = calendar_week(api)["days"]
    assert all(one["warned"] is False for day in days for one in day["planned"])
    page = read(api, f"/api/v1/plan/sessions/{week.easy_indoors}")
    assert page["warned"] is False


# --- a change that breaks a rule at a session, and one of the whole week ------------------------


def test_a_session_moved_outside_every_window_is_warned_everywhere(
    api: TestClient, week: StoredWeek
) -> None:
    applied = preview_and_apply(api, [move(week.easy_indoors, "2027-01-22", "20:30")])

    found = the_week(api)
    assert found["edited"] is True
    # The ramp from no fitness was broken before the change: it names no session.
    assert found["warnings"] == [RAMP, OUTSIDE]
    # The apply's week carries the change's own violations.
    assert applied["week"]["warnings"] == applied["violations"] == [RAMP, OUTSIDE]
    assert applied["week"] == found
    assert warned_ids(found["sessions"]) == {str(week.easy_indoors)}
    # The Calendar's week says the same.
    calendar = calendar_week(api)
    assert (calendar["planned"]["edited"], calendar["planned"]["warnings"]) == (
        True,
        [RAMP, OUTSIDE],
    )
    assert warned_ids([one for day in calendar["days"] for one in day["planned"]]) == {
        str(week.easy_indoors)
    }
    # The session's page, and another session's.
    assert read(api, f"/api/v1/plan/sessions/{week.easy_indoors}")["warned"] is True
    assert read(api, f"/api/v1/plan/sessions/{week.long_ride}")["warned"] is False


def test_the_warnings_are_the_newest_changes_and_a_week_rule_names_no_session(
    api: TestClient, week: StoredWeek
) -> None:
    preview_and_apply(api, [move(week.easy_indoors, "2027-01-22", "20:30")])
    # The two key sessions deleted: a week of no key session, below the phase's least
    # of one, broken by the whole week; the moved ride still outside its window.
    applied = preview_and_apply(
        api,
        [
            one_of("delete_session", week.long_intervals),
            one_of("delete_session", week.short_intervals),
        ],
    )

    found = the_week(api)

    # In the order of spec 11.1's table. With no key session the week is all low:
    # above the phase's most of low time and below its least of high; no key
    # session, below the least of one; the ramp from no fitness, broken before the
    # change already; the long ride's 10,800 s over the 19,800 s left is 0.545 of
    # the week, above 0.40, at its day and start; the moved ride still outside its
    # window, broken before this change.
    assert [
        (one["invariant"], one["case"], one["day"], one["start"], one["new"])
        for one in found["warnings"]
    ] == [
        ("W-DIST", "low_above_max", None, None, True),
        ("W-DIST", "high_below_min", None, None, True),
        ("W-KEYS", "below_min", None, None, True),
        ("W-RAMP", "above_max", None, None, False),
        ("W-LONG", "above_max", "2027-01-23", "07:30", True),
        ("S-WINDOW", "outside_window", "2027-01-22", "20:30", False),
    ]
    assert found["warnings"][-1] == {**OUTSIDE, "new": False}
    assert applied["violations"] == found["warnings"]
    # A rule of the whole week names no session; the long ride and the moved ride are named.
    assert warned_ids(found["sessions"]) == {str(week.easy_indoors), str(week.long_ride)}


def test_a_skipped_session_is_matched_as_any(api: TestClient, week: StoredWeek) -> None:
    preview_and_apply(api, [move(week.easy_indoors, "2027-01-22", "20:30")])
    preview_and_apply(api, [one_of("skip_session", week.easy_indoors)])

    found = {one["id"]: one for one in the_week(api)["sessions"]}

    # Skipped, it stands no more and breaks no rule: the newest change's warnings
    # name it no more.
    assert found[str(week.easy_indoors)]["skipped"] is True
    assert found[str(week.easy_indoors)]["warned"] is False


# --- what GET /plan says of the week Generate makes ------------------------------------------


def test_next_says_whether_the_week_generate_makes_was_edited(
    api: TestClient, engine: Engine
) -> None:
    with Session(engine) as session, session.begin():
        athlete_id = a_ready_athlete(session).id
    # Before anything is generated the week is not planned, so not edited.
    assert read(api, PLAN)["next"]["edited"] is False
    response = api.post(GENERATE, json={"week_start": "2027-01-18"})
    assert response.status_code == 200, response.text
    assert response.json()["next"] == {
        "week_start": "2027-01-18",
        "week_end": "2027-01-24",
        "planned": True,
        "edited": False,
    }
    first = the_week(api)["sessions"][0]
    target = uuid.UUID(first["id"])

    # A lock alone is no edit.
    preview_and_apply(api, [one_of("lock_session", target)])
    assert read(api, PLAN)["next"]["edited"] is False
    # A move is, and an unlock after it leaves it edited.
    later = "06:15" if first["start"] != "06:15" else "06:30"
    preview_and_apply(api, [move(target, first["day"], later)])
    assert read(api, PLAN)["next"]["edited"] is True
    preview_and_apply(api, [one_of("unlock_session", target)])
    assert read(api, PLAN)["next"]["edited"] is True

    # Another input, an FTP of 260 from 2 December, and Generate again replaces the week:
    # the new plan's week was not edited.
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
    again = api.post(GENERATE, json={"week_start": "2027-01-18", "replace": True})
    assert again.status_code == 200, again.text
    assert again.json()["next"]["edited"] is False
    assert the_week(api)["edited"] is False
    assert the_week(api)["warnings"] == []
