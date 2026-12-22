"""A race day's legs published to Intervals.icu (spec 10.6, 14.2, 16; step B2 of stage 5,
part 2), against the stand-in calendar.

Nothing here reaches Intervals.icu: every client is the stand-in calendar's
(`tests.ingestion.fake_calendar`), which fails a test that sends a call the application
keeps away from. Every athlete, event, threshold, plan and event id is made up. The
fixtures are those of Publish's own tests (`test_publish.py`).

Today is Wednesday 13 January 2027, 12:00 in São Paulo: the window runs from the 13th to
the 26th, both included. The made-up half triathlon is on Sunday the 24th, inside it.
"""

import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, delete, select
from sqlalchemy.orm import Session

from app.athlete.goals import SPORTS, Discipline
from app.db.locks import wait_for_lock
from app.db.models import Goal, PlannedSessionDrift, RaceLegPublished, Threshold
from app.planner.model import Snapshot
from app.planner.stored import snapshot_to_json
from app.publishing.decide_race import CANNOT_LEG, PUBLISHED_SENTENCES
from app.publishing.race import leg_external_id
from tests.accounts import whose
from tests.api import test_publish as publishing
from tests.api.made_up_plans import store_plan
from tests.api.test_publish import (
    ALREADY_RUNNING,
    MADE_AT,
    MONDAY,
    NOW,
    RUN,
    STATUS,
    WRITES_OFF,
    Clock,
    Connections,
    easy,
    reads_since,
)
from tests.ingestion.fake_calendar import FIRST_EVENT_ID, FakeCalendar, Fault

pytestmark = pytest.mark.db

# The fixtures of Publish's own tests. Pytest finds a fixture by its name in this module.
calendar = publishing.calendar
clock = publishing.clock
connections = publishing.connections
make_api = publishing.make_api
api = publishing.api
athlete_id = publishing.athlete_id

RACE_DAY = date(2027, 1, 24)
CHECK_READ = ("GET", "/api/v1/athlete/0/events")
BULK = "/api/v1/athlete/0/events/bulk"
BULK_DELETE = "/api/v1/athlete/0/events/bulk-delete"
UNREACHABLE = "Intervals.icu could not be reached"


def add_event(
    engine: Engine,
    athlete_id: uuid.UUID,
    *,
    name: str = "Made-up Bay Half",
    day: date = RACE_DAY,
    discipline: str = "triathlon",
    priority: str = "A",
) -> uuid.UUID:
    """A half triathlon, or a 10 km run, stored as the goals' rules store one."""
    half = discipline == "triathlon"
    with Session(engine, expire_on_commit=False) as session, session.begin():
        goal = Goal(
            athlete_id=athlete_id,
            type="event",
            name=name,
            discipline=discipline,
            sports=list(SPORTS[cast(Discipline, discipline)]),
            format="half" if half else None,
            swim_m=1_900 if half else None,
            bike_m=90_000 if half else None,
            run_m=21_100 if half else None,
            event_date=day,
            distance_m=113_000 if half else 10_000,
            priority=priority,
            status="active",
        )
        session.add(goal)
    return goal.id


def confirm(
    engine: Engine,
    athlete_id: uuid.UUID,
    sport: str,
    kind: str,
    value: float,
    valid_from: date = date(2026, 11, 1),
    at: datetime = datetime(2026, 11, 1, 12, 0, tzinfo=UTC),
) -> None:
    with Session(engine) as session, session.begin():
        session.add(
            Threshold(
                athlete_id=athlete_id,
                sport=sport,
                kind=kind,
                value=value,
                source="manual",
                valid_from=valid_from,
                confirmed_at=at,
            )
        )


def every_threshold(engine: Engine, athlete_id: uuid.UUID, *, pace: bool = True) -> None:
    """FTP 240 W and bike LTHR 158, threshold pace 280 s/km (unless not) and run LTHR 166,
    CSS 110 s/100 m."""
    confirm(engine, athlete_id, "bike", "ftp", 240)
    confirm(engine, athlete_id, "bike", "lthr", 158)
    if pace:
        confirm(engine, athlete_id, "run", "threshold_pace", 280)
    confirm(engine, athlete_id, "run", "lthr", 166)
    confirm(engine, athlete_id, "swim", "css", 110)


@pytest.fixture
def half(engine: Engine, athlete_id: uuid.UUID) -> uuid.UUID:
    """Every threshold set, and a half triathlon on the 24th."""
    every_threshold(engine, athlete_id)
    return add_event(engine, athlete_id)


def rows(engine: Engine) -> list[tuple[Any, ...]]:
    """What is stored of each leg sent: its goal, place, event id, sport, day and names."""
    with Session(engine) as session:
        return [
            (row.goal_id, row.leg, row.remote_event_id, row.sport, row.day, row.name)
            for row in session.scalars(
                select(RaceLegPublished).order_by(RaceLegPublished.goal_id, RaceLegPublished.leg)
            )
        ]


def hashes(engine: Engine) -> dict[int, str]:
    with Session(engine) as session:
        return {row.leg: row.published_hash for row in session.scalars(select(RaceLegPublished))}


def run(api: TestClient) -> dict[str, Any]:
    response = api.post(RUN)
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def leg_counts(answer: dict[str, Any]) -> tuple[int, ...]:
    return tuple(
        answer[f"race_legs_{name}"]
        for name in ("created", "updated", "removed", "unchanged", "cannot")
    )


def session_counts(answer: dict[str, Any]) -> tuple[int, ...]:
    return tuple(answer[name] for name in ("created", "updated", "removed", "unchanged", "cannot"))


def status_of(api: TestClient) -> dict[str, Any]:
    response = api.get(STATUS)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def race_day_of(api: TestClient, goal_id: uuid.UUID) -> dict[str, Any]:
    response = api.get(f"/api/v1/goals/{goal_id}/race-day")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def published(api: TestClient, goal_id: uuid.UUID) -> list[tuple[str, bool, str]]:
    """Each leg's state, whether it has a time, and its sentence, as the page says them."""
    return [
        (leg["published"], leg["published_at"] is not None, leg["published_sentence"])
        for leg in race_day_of(api, goal_id)["legs"]
    ]


def said(state: str, *, at: bool) -> tuple[str, bool, str]:
    return state, at, PUBLISHED_SENTENCES[cast(Any, state)]


# --- the run --------------------------------------------------------------------------------


def test_a_run_sends_the_legs_after_the_sessions_and_stores_what_was_sent(
    api: TestClient, engine: Engine, calendar: FakeCalendar, athlete_id: uuid.UUID, half: uuid.UUID
) -> None:
    (ride,) = store_plan(
        engine,
        athlete_id,
        MONDAY,
        [easy(date(2027, 1, 19), time(18, 0), 45, "Made-up ride of the 19th")],
        made_at=MADE_AT,
    )

    answer = run(api)

    assert session_counts(answer) == (1, 0, 0, 0, 0)
    assert leg_counts(answer) == (3, 0, 0, 0, 0)
    assert answer["looked"] is True
    # The sessions' upsert, then the legs', then the check's read.
    sessions, legs = calendar.writes
    assert (sessions.url.path, legs.url.path) == (BULK, BULK)
    assert [one["external_id"] for one in calendar.events] == [
        str(ride),
        *(leg_external_id(half, place) for place in (1, 2, 3)),
    ]
    by_id = {event["external_id"]: event for event in calendar.events}
    swim = by_id[leg_external_id(half, 1)]
    assert (swim["name"], swim["type"], swim["start_date_local"]) == (
        "Made-up Bay Half · Swim",
        "OpenWaterSwim",
        "2027-01-24T07:00:00",
    )
    assert rows(engine) == [
        (half, 1, FIRST_EVENT_ID + 1, "swim", RACE_DAY, "Made-up Bay Half · Swim"),
        (half, 2, FIRST_EVENT_ID + 2, "bike", RACE_DAY, "Made-up Bay Half · Ride"),
        (half, 3, FIRST_EVENT_ID + 3, "run", RACE_DAY, "Made-up Bay Half · Run"),
    ]
    with Session(engine) as session:
        stored = session.scalars(select(RaceLegPublished)).all()
        assert {(row.published_at, row.event_name) for row in stored} == {(NOW, "Made-up Bay Half")}
        assert {row.external_id for row in stored} == {
            leg_external_id(half, place) for place in (1, 2, 3)
        }


def test_a_second_run_sends_nothing_and_answers_the_legs_unchanged(
    api: TestClient, engine: Engine, calendar: FakeCalendar, clock: Clock, half: uuid.UUID
) -> None:
    run(api)
    requests = len(calendar.requests)
    before = rows(engine)
    clock.now = NOW + timedelta(minutes=5)

    answer = run(api)

    assert leg_counts(answer) == (0, 0, 0, 3, 0)
    # With no session published there is nothing to look at: no read at all.
    assert reads_since(calendar, requests) == []
    assert rows(engine) == before


def test_a_threshold_changed_between_two_publishes_sends_the_leg_again_in_place(
    api: TestClient,
    engine: Engine,
    calendar: FakeCalendar,
    clock: Clock,
    athlete_id: uuid.UUID,
    half: uuid.UUID,
) -> None:
    """A new FTP of 250 W from today: the ride's power line changes, nothing else."""
    run(api)
    before = hashes(engine)
    confirm(
        engine,
        athlete_id,
        "bike",
        "ftp",
        250,
        valid_from=date(2027, 1, 13),
        at=datetime(2027, 1, 13, 14, 0, tzinfo=UTC),
    )
    clock.now = NOW + timedelta(hours=1)

    assert published(api, half) == [
        said("sent", at=True),
        said("changed", at=True),
        said("sent", at=True),
    ]
    assert [one["action"] for one in status_of(api)["race_legs"]] == [
        "unchanged",
        "update",
        "unchanged",
    ]

    answer = run(api)

    assert leg_counts(answer) == (0, 1, 0, 2, 0)
    (ride,) = calendar.with_external_id(leg_external_id(half, 2))
    assert ride["id"] == FIRST_EVENT_ID + 1
    assert "Power equivalent: " in ride["description"]
    assert len(calendar.events) == 3
    after = hashes(engine)
    assert (after[1], after[3]) == (before[1], before[3])
    assert after[2] != before[2]
    with Session(engine) as session:
        assert session.scalars(
            select(RaceLegPublished.published_at).where(RaceLegPublished.leg == 2)
        ).one() == NOW + timedelta(hours=1)
    assert published(api, half) == [said("sent", at=True)] * 3


def test_a_race_set_aside_has_its_legs_removed_by_their_ids(
    api: TestClient, engine: Engine, calendar: FakeCalendar, half: uuid.UUID
) -> None:
    run(api)
    with Session(engine) as session, session.begin():
        session.get_one(Goal, half).status = "set_aside"

    listed = status_of(api)["race_legs"]
    answer = run(api)

    assert [(one["leg"], one["name"], one["action"]) for one in listed] == [
        (1, "Made-up Bay Half · Swim", "remove"),
        (2, "Made-up Bay Half · Ride", "remove"),
        (3, "Made-up Bay Half · Run", "remove"),
    ]
    assert leg_counts(answer) == (0, 0, 3, 0, 0)
    delete_call = calendar.writes[-1]
    assert (delete_call.method, delete_call.url.path) == ("PUT", BULK_DELETE)
    assert delete_call.content == b'[{"id":5001},{"id":5002},{"id":5003}]'
    assert calendar.events == []
    assert rows(engine) == []


def test_a_goal_deleted_after_its_legs_were_sent_has_them_removed_all_the_same(
    api: TestClient, engine: Engine, calendar: FakeCalendar, half: uuid.UUID
) -> None:
    """The rows outlive the goal: they carry the event's id, the day, the sport and the
    names as sent, which the status lists and the removal needs."""
    run(api)
    with Session(engine) as session, session.begin():
        session.execute(delete(Goal).where(Goal.id == half))

    listed = status_of(api)["race_legs"]

    assert [
        (one["goal_id"], one["event_name"], one["day"], one["leg"], one["sport"], one["action"])
        for one in listed
    ] == [
        (str(half), "Made-up Bay Half", "2027-01-24", 1, "swim", "remove"),
        (str(half), "Made-up Bay Half", "2027-01-24", 2, "bike", "remove"),
        (str(half), "Made-up Bay Half", "2027-01-24", 3, "run", "remove"),
    ]
    assert leg_counts(run(api)) == (0, 0, 3, 0, 0)
    assert calendar.events == []
    assert rows(engine) == []


def test_a_race_moved_beyond_the_window_has_its_legs_removed_and_the_page_says_too_far(
    api: TestClient, engine: Engine, calendar: FakeCalendar, half: uuid.UUID
) -> None:
    run(api)
    with Session(engine) as session, session.begin():
        session.get_one(Goal, half).event_date = date(2027, 2, 14)

    assert leg_counts(run(api)) == (0, 0, 3, 0, 0)
    assert calendar.events == []
    assert published(api, half) == [said("too_far", at=False)] * 3


def test_a_leg_whose_threshold_is_missing_is_not_sent_and_says_so(
    api: TestClient, engine: Engine, calendar: FakeCalendar, athlete_id: uuid.UUID
) -> None:
    every_threshold(engine, athlete_id, pace=False)
    ten = add_event(
        engine,
        athlete_id,
        name="Made-up Riverside 10K",
        day=date(2027, 1, 17),
        discipline="running",
        priority="C",
    )

    (listed,) = status_of(api)["race_legs"]
    answer = run(api)

    assert (listed["action"], listed["cannot_sentence"]) == ("cannot", CANNOT_LEG)
    assert leg_counts(answer) == (0, 0, 0, 0, 1)
    assert calendar.requests == []
    assert rows(engine) == []
    assert published(api, ten) == [said("cannot", at=False)]


# --- the status and the page --------------------------------------------------------------


def test_the_status_lists_the_legs_and_counts_them_in_pending_only(
    api: TestClient, calendar: FakeCalendar, connections: Connections, half: uuid.UUID
) -> None:
    status = status_of(api)

    assert status["race_legs"] == [
        {
            "goal_id": str(half),
            "event_name": "Made-up Bay Half",
            "day": "2027-01-24",
            "leg": place,
            "sport": sport,
            "name": f"Made-up Bay Half · {word}",
            "action": "create",
            "cannot_sentence": None,
        }
        for place, sport, word in ((1, "swim", "Swim"), (2, "bike", "Ride"), (3, "run", "Run"))
    ]
    # The session counts stay of sessions; a publish is pending for the legs alone.
    assert [status[key] for key in ("to_create", "to_update", "to_remove", "unchanged")] == [
        0,
        0,
        0,
        0,
    ]
    assert status["pending"] is True
    assert calendar.requests == []
    assert connections.clients == 0


def test_a_race_beyond_the_window_is_not_listed_and_its_page_says_too_far(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    every_threshold(engine, athlete_id)
    far = add_event(engine, athlete_id, day=date(2027, 1, 27))

    status = status_of(api)

    assert (status["race_legs"], status["pending"]) == ([], False)
    assert published(api, far) == [said("too_far", at=False)] * 3


def test_the_page_says_not_sent_then_sent_with_the_time(api: TestClient, half: uuid.UUID) -> None:
    assert published(api, half) == [said("not_sent", at=False)] * 3

    run(api)

    legs = race_day_of(api, half)["legs"]
    assert {datetime.fromisoformat(leg["published_at"]) for leg in legs} == {NOW}
    assert {leg["published"] for leg in legs} == {"sent"}


def test_b_and_c_events_are_published_alike(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    every_threshold(engine, athlete_id)
    add_event(engine, athlete_id, name="Made-up B half", priority="B")
    add_event(
        engine,
        athlete_id,
        name="Made-up C 10K",
        day=date(2027, 1, 17),
        discipline="running",
        priority="C",
    )

    assert leg_counts(run(api)) == (4, 0, 0, 0, 0)


# --- the switch, the lock and failures ----------------------------------------------------


def test_with_writes_off_the_run_is_refused_and_the_legs_wait(
    make_api: Any,
    engine: Engine,
    calendar: FakeCalendar,
    connections: Connections,
    half: uuid.UUID,
) -> None:
    api = make_api(writes=False)

    response = api.post(RUN)

    assert (response.status_code, response.json()) == (409, {"detail": WRITES_OFF})
    assert calendar.requests == []
    assert connections.clients == 0
    assert rows(engine) == []
    assert status_of(api)["pending"] is True


def test_a_run_while_another_holds_the_lock_sends_no_leg(
    api: TestClient,
    migrated_database: str,
    engine: Engine,
    calendar: FakeCalendar,
    half: uuid.UUID,
) -> None:
    other_engine = create_engine(migrated_database)
    with other_engine.connect() as other:
        wait_for_lock(other, "intervals-publish", whose(engine))

        response = api.post(RUN)

    other_engine.dispose()
    assert (response.status_code, response.json()) == (409, {"detail": ALREADY_RUNNING})
    assert calendar.requests == []
    assert rows(engine) == []


def test_when_the_legs_upsert_fails_the_sessions_stay_stored_and_the_next_run_sends_them(
    api: TestClient,
    engine: Engine,
    calendar: FakeCalendar,
    athlete_id: uuid.UUID,
    half: uuid.UUID,
) -> None:
    store_plan(
        engine,
        athlete_id,
        MONDAY,
        [easy(date(2027, 1, 19), time(18, 0), 45, "Made-up ride of the 19th")],
        made_at=MADE_AT,
    )
    # The sessions' upsert is the first request, the legs' the second.
    calendar.fault_at(calendar.next_request_number + 1, Fault.answer(500))

    response = api.post(RUN)

    assert (response.status_code, response.json()) == (502, {"detail": UNREACHABLE})
    assert rows(engine) == []
    assert status_of(api)["unchanged"] == 1

    answer = run(api)

    assert leg_counts(answer) == (3, 0, 0, 0, 0)
    assert len(rows(engine)) == 3


def test_when_the_legs_delete_fails_their_rows_stay(
    api: TestClient, engine: Engine, calendar: FakeCalendar, half: uuid.UUID
) -> None:
    run(api)
    before = rows(engine)
    with Session(engine) as session, session.begin():
        session.get_one(Goal, half).status = "set_aside"
    calendar.fault_every("bulk_delete", Fault.answer(500))

    response = api.post(RUN)

    assert response.status_code == 502
    assert rows(engine) == before


# --- the check for outside edits ----------------------------------------------------------


def test_the_check_never_marks_a_legs_event_and_the_sessions_are_checked_as_before(
    api: TestClient,
    engine: Engine,
    calendar: FakeCalendar,
    athlete_id: uuid.UUID,
    half: uuid.UUID,
) -> None:
    store_plan(
        engine,
        athlete_id,
        MONDAY,
        [easy(date(2027, 1, 19), time(18, 0), 45, "Made-up ride of the 19th")],
        made_at=MADE_AT,
    )
    run(api)
    # The athlete edits the ride's leg in Intervals.icu.
    (ride,) = calendar.with_external_id(leg_external_id(half, 2))
    calendar.edit_as_the_athlete(ride["id"], name="Renamed by the athlete")

    response = api.post("/api/v1/publish/check")

    assert response.status_code == 200, response.text
    assert response.json() == {"looked": True, "sessions": 1, "edited_outside": 0, "warning": 0}
    with Session(engine) as session:
        assert session.scalars(select(PlannedSessionDrift)).all() == []
    status = status_of(api)
    assert (status["outside"], status["edited_outside"]) == ([], 0)
    # Nothing compares a leg's event with what was sent: the next publish leaves it.
    assert leg_counts(run(api))[3] == 3


# --- what reads planned sessions ----------------------------------------------------------


def test_a_published_race_day_leaves_the_weeks_load_history_and_calendar_as_they_were(
    api: TestClient, engine: Engine, calendar: FakeCalendar, athlete_id: uuid.UUID
) -> None:
    """The legs are in a table of their own: the Calendar's weeks and their sums, the plan's
    weeks with their load, and the week's History answer the same before and after the
    publish that sends them."""
    every_threshold(engine, athlete_id)
    store_plan(
        engine,
        athlete_id,
        MONDAY,
        [easy(date(2027, 1, 19), time(18, 0), 45, "Made-up ride of the 19th")],
        made_at=MADE_AT,
        # The week's thresholds, which its History reads.
        parameters={"snapshot": snapshot_to_json(Snapshot(ftp=250, lthr=160))},
    )
    run(api)
    add_event(engine, athlete_id)
    reads = (
        "/api/v1/calendar?from=2027-01-11&to=2027-01-31",
        "/api/v1/plan/weeks?from=2027-01-11&to=2027-01-31",
        f"/api/v1/changes?week_start={MONDAY.isoformat()}",
    )

    def answers() -> list[Any]:
        found = []
        for path in reads:
            response = api.get(path)
            assert response.status_code == 200, response.text
            found.append(response.json())
        return found

    before = answers()

    assert leg_counts(run(api)) == (3, 0, 0, 0, 0)
    assert answers() == before
