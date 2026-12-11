"""The tool `get_athlete_state` (spec 15). Every row and number here is made up."""

import uuid
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, update
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.chat.tools.athlete_state import GET_ATHLETE_STATE
from app.db.models import Goal
from app.methodology.loader import Installed
from tests.api.test_plan import an_athlete
from tests.chat.tools.world import Rows, call, every_row, read, refusal

pytestmark = pytest.mark.db


def test_it_says_where_the_athlete_stands_today(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    assert call(engine, installed, rows.athlete_id, GET_ATHLETE_STATE, {}) == {
        "today": "2027-01-13",
        "sports": ["bike"],
        # Only those that hold, bike, run, then swim, each in the field of its unit.
        "thresholds": [
            {
                "sport": "bike",
                "kind": "ftp",
                "value_watts": 250.0,
                "value_bpm": None,
                "value_s_per_km": None,
                "value_s_per_100m": None,
                "valid_from": "2026-12-01",
                "source": "manual",
            },
            {
                "sport": "bike",
                "kind": "lthr",
                "value_watts": None,
                "value_bpm": 160.0,
                "value_s_per_km": None,
                "value_s_per_100m": None,
                "valid_from": "2026-12-01",
                "source": "manual",
            },
            {
                "sport": "run",
                "kind": "threshold_pace",
                "value_watts": None,
                "value_bpm": None,
                "value_s_per_km": 245.0,
                "value_s_per_100m": None,
                "valid_from": "2026-12-01",
                "source": "manual",
            },
            {
                "sport": "swim",
                "kind": "css",
                "value_watts": None,
                "value_bpm": None,
                "value_s_per_km": None,
                "value_s_per_100m": 100.5,
                "valid_from": "2026-12-01",
                "source": "manual",
            },
        ],
        # The series' last day is today; with no day a week before it, the ramp
        # is measured against zero: 45 - 0.
        "standing": [
            {
                "series": "all",
                "day": "2027-01-13",
                "fitness": 45.0,
                "fatigue": 0.0,
                "form": 45.0,
                "ramp": 45.0,
            },
            {
                "series": "bike",
                "day": "2027-01-13",
                "fitness": 45.0,
                "fatigue": 0.0,
                "form": 45.0,
                "ramp": 45.0,
            },
        ],
        "methodology": "Polarized 80/20",
        # 100,000 m is 100 km. A cycling event has no format and no legs. The one
        # event in force is an A event: the one the plan aims at, and the list's one.
        "event": THE_WORLDS_EVENT,
        "events": [THE_WORLDS_EVENT],
        # No marker goal is in force.
        "marker_goal": None,
        "marker_goals": [],
    }


THE_WORLDS_EVENT = {
    "name": "A made-up race",
    "day": "2027-03-28",
    "discipline": "cycling",
    "sports": ["bike"],
    "format": None,
    "legs": None,
    "distance_km": 100.0,
    "duration_h_mm": None,
    "priority": "A",
    # An A event has no lighter days.
    "light_days": None,
}


def test_its_numbers_are_the_screens(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    state = call(engine, installed, rows.athlete_id, GET_ATHLETE_STATE, {})

    assert state["sports"] == read(api, "/api/v1/athlete")["sports"]
    thresholds = read(api, "/api/v1/athlete/thresholds")
    assert state["today"] == thresholds["today"]
    in_force = [one for one in thresholds["thresholds"] if one["in_force"] is not None]
    assert len(state["thresholds"]) == len(in_force)
    for ours, screen in zip(state["thresholds"], in_force, strict=True):
        assert (ours["sport"], ours["kind"]) == (screen["sport"], screen["kind"])
        values = [ours[f"value_{unit}"] for unit in ("watts", "bpm", "s_per_km", "s_per_100m")]
        assert [value for value in values if value is not None] == [screen["in_force"]["value"]]
        assert ours["valid_from"] == screen["in_force"]["valid_from"]
        assert ours["source"] == screen["in_force"]["source"]
    every = read(api, "/api/v1/stats/load", sport="all")
    assert [one["series"] for one in state["standing"]] == every["sports"]
    for ours in state["standing"]:
        last = read(api, "/api/v1/stats/load", sport=ours["series"])["days"][-1]
        assert {key: ours[key] for key in last if key != "load"} == {
            key: value for key, value in last.items() if key != "load"
        }
    methodologies = read(api, "/api/v1/methodologies")
    (chosen,) = [one for one in methodologies["installed"] if one["id"] == methodologies["chosen"]]
    assert state["methodology"] == chosen["name"]
    event = read(api, "/api/v1/goals")["in_force"][0]
    assert state["event"] == {
        "name": event["name"],
        "day": event["date"],
        "discipline": event["discipline"],
        "sports": event["sports"],
        "format": event["format"],
        "legs": event["legs"],
        "distance_km": event["distance_km"],
        "duration_h_mm": event["duration"],
        "priority": event["priority"],
        "light_days": event["light_days"],
    }


@pytest.mark.parametrize(
    ("event_format", "legs_m", "legs_km", "distance_km"),
    [
        # The standard legs of an Olympic triathlon: 1,500 m, 40,000 m and 10,000 m
        # are 1.5, 40 and 10 km, 51.5 km in all.
        ("olympic", (1_500, 40_000, 10_000), (1.5, 40.0, 10.0), 51.5),
        # A custom triathlon's legs are the athlete's own: 2,000 m, 60,000 m and
        # 15,000 m are 2, 60 and 15 km, 77 km in all.
        ("custom", (2_000, 60_000, 15_000), (2.0, 60.0, 15.0), 77.0),
    ],
)
def test_a_triathlon_is_given_with_its_format_and_legs(
    engine: Engine,
    installed: Installed,
    rows: Rows,
    api: TestClient,
    event_format: str,
    legs_m: tuple[int, int, int],
    legs_km: tuple[float, float, float],
    distance_km: float,
) -> None:
    swim_m, bike_m, run_m = legs_m
    with Session(engine) as session, session.begin():
        session.execute(
            update(Goal)
            .where(Goal.athlete_id == rows.athlete_id)
            .values(
                discipline="triathlon",
                sports=["bike", "run", "swim"],
                format=event_format,
                swim_m=swim_m,
                bike_m=bike_m,
                run_m=run_m,
                distance_m=sum(legs_m),
            )
        )

    event = call(engine, installed, rows.athlete_id, GET_ATHLETE_STATE, {})["event"]

    swim_km, bike_km, run_km = legs_km
    assert event == {
        "name": "A made-up race",
        "day": "2027-03-28",
        "discipline": "triathlon",
        "sports": ["bike", "run", "swim"],
        "format": event_format,
        "legs": {"swim_km": swim_km, "bike_km": bike_km, "run_km": run_km},
        "distance_km": distance_km,
        "duration_h_mm": None,
        "priority": "A",
        "light_days": None,
    }
    screen = read(api, "/api/v1/goals")["in_force"][0]
    assert (event["discipline"], event["format"], event["legs"]) == (
        screen["discipline"],
        screen["format"],
        screen["legs"],
    )


@pytest.mark.parametrize(
    ("stored", "given"),
    [
        # A B event's lighter days, as the athlete chose them.
        (4, 4),
        # A B event stored with none has the default, 3.
        (None, 3),
    ],
)
def test_a_b_event_is_given_with_its_lighter_days(
    engine: Engine,
    installed: Installed,
    rows: Rows,
    api: TestClient,
    stored: int | None,
    given: int,
) -> None:
    with Session(engine) as session, session.begin():
        session.execute(
            update(Goal)
            .where(Goal.athlete_id == rows.athlete_id)
            .values(priority="B", light_days=stored)
        )

    state = call(engine, installed, rows.athlete_id, GET_ATHLETE_STATE, {})

    # A B event is no event the plan aims at (step 17 of stage 3): it is in `events`.
    assert state["event"] is None
    (event,) = state["events"]
    assert (event["priority"], event["light_days"]) == ("B", given)
    screen = read(api, "/api/v1/goals")["in_force"][0]
    assert (event["priority"], event["light_days"]) == (screen["priority"], screen["light_days"])


def test_a_c_event_has_no_lighter_days(engine: Engine, installed: Installed, rows: Rows) -> None:
    with Session(engine) as session, session.begin():
        session.execute(update(Goal).where(Goal.athlete_id == rows.athlete_id).values(priority="C"))

    state = call(engine, installed, rows.athlete_id, GET_ATHLETE_STATE, {})

    # A C event is no event the plan aims at (step 17 of stage 3): it is in `events`.
    assert state["event"] is None
    assert state["events"] == [THE_WORLDS_EVENT | {"priority": "C"}]


def a_marker_goal(
    engine: Engine,
    athlete_id: uuid.UUID,
    marker: str,
    target: float | None,
    *,
    day: date = date(2027, 2, 28),
    status: str = "active",
) -> None:
    """The world's event set aside, and a marker goal stored beside it."""
    with Session(engine) as session, session.begin():
        session.execute(
            update(Goal).where(Goal.athlete_id == athlete_id).values(status="set_aside")
        )
        session.add(
            Goal(
                athlete_id=athlete_id,
                type="marker",
                name="",
                sports=[{"ftp": "bike", "threshold_pace": "run", "css": "swim"}[marker]],
                marker=marker,
                event_date=day,
                focus_weeks=8,
                target_value=target,
                status=status,
            )
        )


# Today is Wednesday 2027-01-13. The marker goal's day, Sunday 2027-02-28, is in
# the week of Monday 2027-02-22 to Sunday 2027-02-28, its test week; a block of 8
# weeks begins 7 weeks before that Monday, on Monday 2027-01-04. The world's
# profile names the bike alone, and its own thresholds in force are an FTP of
# 250 W, a run's threshold pace of 245 s/km and a CSS of 100.5 s/100 m.
NO_TARGET = {"target_watts": None, "target_s_per_km": None, "target_s_per_100m": None}


@pytest.mark.parametrize(
    ("marker", "target", "sport", "targets", "reached", "not_practiced"),
    [
        # 265 W is above 250 W: not reached.
        ("ftp", 265.0, "bike", {**NO_TARGET, "target_watts": 265.0}, False, False),
        # 250 W is at 250 W: reached.
        ("ftp", 250.0, "bike", {**NO_TARGET, "target_watts": 250.0}, True, False),
        # A pace of 240 s/km is faster than 245 s/km: not reached; the run is not
        # in the profile.
        ("threshold_pace", 240.0, "run", {**NO_TARGET, "target_s_per_km": 240.0}, False, True),
        # 101.5 s/100 m is slower than 100.5 s/100 m: reached, on a half second.
        ("css", 101.5, "swim", {**NO_TARGET, "target_s_per_100m": 101.5}, True, True),
        # No target: nothing to reach.
        ("ftp", None, "bike", NO_TARGET, None, False),
    ],
)
def test_a_marker_goal_in_force_is_given_as_no_event_and_as_itself(
    engine: Engine,
    installed: Installed,
    rows: Rows,
    api: TestClient,
    marker: str,
    target: float | None,
    sport: str,
    targets: dict[str, float | None],
    reached: bool | None,
    not_practiced: bool,
) -> None:
    a_marker_goal(engine, rows.athlete_id, marker, target)

    state = call(engine, installed, rows.athlete_id, GET_ATHLETE_STATE, {})

    assert (state["event"], state["events"]) == (None, [])
    assert state["marker_goal"] == {
        "marker": marker,
        "sport": sport,
        "test_week_first_day": "2027-02-22",
        "test_week_last_day": "2027-02-28",
        "focus_weeks": 8,
        "block_first_day": "2027-01-04",
        **targets,
        "reached": reached,
        "not_practiced": not_practiced,
        # A plan reads it when its sport is practiced (step 16 of stage 3, part 2) and
        # no A event is in force (step 17, part 1).
        "read_by_the_plan": not not_practiced,
    }
    assert state["marker_goals"] == [state["marker_goal"]]
    screen = read(api, "/api/v1/goals")["in_force"][0]
    assert screen["type"] == "marker"
    assert (screen["marker"], screen["reached"], screen["not_practiced"]) == (
        marker,
        reached,
        [sport] if not_practiced else [],
    )


def test_a_marker_goal_with_a_target_and_no_threshold_of_the_athletes_has_no_verdict(
    engine: Engine, installed: Installed
) -> None:
    with Session(engine) as session, session.begin():
        athlete_id = an_athlete(session).id
    a_marker_goal(engine, athlete_id, "ftp", 265.0)

    given = call(engine, installed, athlete_id, GET_ATHLETE_STATE, {})["marker_goal"]

    assert given is not None
    assert (given["target_watts"], given["reached"]) == (265.0, None)


@pytest.mark.parametrize(
    ("day", "status"),
    [
        # Set aside, its day still ahead.
        (date(2027, 2, 28), "set_aside"),
        # Past: its day, Sunday 2027-01-10, is before today.
        (date(2027, 1, 10), "active"),
    ],
)
def test_a_marker_goal_set_aside_or_past_is_not_given(
    engine: Engine, installed: Installed, rows: Rows, day: date, status: str
) -> None:
    a_marker_goal(engine, rows.athlete_id, "ftp", 265.0, day=day, status=status)

    state = call(engine, installed, rows.athlete_id, GET_ATHLETE_STATE, {})

    # The world's event is set aside too: the base is in force.
    assert (state["event"], state["marker_goal"]) == (None, None)
    assert (state["events"], state["marker_goals"]) == ([], [])


def test_with_a_marker_goal_in_force_the_tool_stores_nothing(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    a_marker_goal(engine, rows.athlete_id, "css", 101.5)
    before = every_row(engine)

    call(engine, installed, rows.athlete_id, GET_ATHLETE_STATE, {})

    assert every_row(engine) == before


def test_with_no_event_and_no_series_there_is_none_of_either(
    engine: Engine, installed: Installed
) -> None:
    with Session(engine) as session, session.begin():
        athlete_id = an_athlete(session).id

    state = call(engine, installed, athlete_id, GET_ATHLETE_STATE, {})

    assert state["thresholds"] == []
    assert state["standing"] == []
    assert state["methodology"] is None
    assert state["event"] is None
    assert state["events"] == []
    assert state["marker_goal"] is None
    assert state["marker_goals"] == []


def test_before_the_first_sync_it_refuses(engine: Engine, installed: Installed) -> None:
    assert refusal(engine, installed, uuid.uuid7(), GET_ATHLETE_STATE, {}) == NO_ATHLETE


def an_event_beside(
    engine: Engine, athlete_id: uuid.UUID, name: str, day: date, priority: str
) -> None:
    """One more cycling event of 100 km in force, beside what the world holds."""
    with Session(engine) as session, session.begin():
        session.add(
            Goal(
                athlete_id=athlete_id,
                type="event",
                name=name,
                discipline="cycling",
                sports=["bike"],
                event_date=day,
                distance_m=100_000,
                priority=priority,
                light_days=3 if priority == "B" else None,
                status="active",
            )
        )


def a_marker_goal_beside(
    engine: Engine, athlete_id: uuid.UUID, marker: str, day: date, target: float | None
) -> None:
    """One more marker goal in force of a block of 8 weeks, beside what the world holds."""
    with Session(engine) as session, session.begin():
        session.add(
            Goal(
                athlete_id=athlete_id,
                type="marker",
                name="",
                sports=[{"ftp": "bike", "threshold_pace": "run", "css": "swim"}[marker]],
                marker=marker,
                event_date=day,
                focus_weeks=8,
                target_value=target,
                status="active",
            )
        )


def test_an_a_event_a_b_event_and_a_marker_goal_are_each_given(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    # The world's A event on Sunday 2027-03-28; a B event before it, on Saturday
    # 2027-02-20; and a marker goal for the FTP on Sunday 2027-02-28: its test week
    # is 2027-02-22 to 2027-02-28, its block of 8 weeks begins on 2027-01-04.
    an_event_beside(engine, rows.athlete_id, "A made-up B race", date(2027, 2, 20), "B")
    a_marker_goal_beside(engine, rows.athlete_id, "ftp", date(2027, 2, 28), 265.0)

    state = call(engine, installed, rows.athlete_id, GET_ATHLETE_STATE, {})

    b_event = THE_WORLDS_EVENT | {
        "name": "A made-up B race",
        "day": "2027-02-20",
        "priority": "B",
        "light_days": 3,
    }
    # Every event in force, earliest day first; the A event the plan aims at alone.
    assert state["events"] == [b_event, THE_WORLDS_EVENT]
    assert state["event"] == THE_WORLDS_EVENT
    marker_goal = {
        "marker": "ftp",
        "sport": "bike",
        "test_week_first_day": "2027-02-22",
        "test_week_last_day": "2027-02-28",
        "focus_weeks": 8,
        "block_first_day": "2027-01-04",
        **NO_TARGET,
        "target_watts": 265.0,
        # 265 W is above the FTP in force, 250 W.
        "reached": False,
        "not_practiced": False,
        # An A event is in force, and the goal's test week is before the event's week
        # of 2027-03-22: a plan reads it beside its event (step 17 of stage 3, part 2,
        # ruling 12), its sport practiced.
        "read_by_the_plan": True,
    }
    assert (state["marker_goal"], state["marker_goals"]) == (marker_goal, [marker_goal])
    # The same three, in the same order, as the screen reads them.
    screen = read(api, "/api/v1/goals")["in_force"]
    assert [(one["type"], one["date"]) for one in screen] == [
        ("event", "2027-02-20"),
        ("marker", "2027-02-28"),
        ("event", "2027-03-28"),
    ]


@pytest.mark.parametrize(
    ("day", "read_by_the_plan"),
    [
        # The test week of 2027-03-22 to 2027-03-28 is the event's own: not after it.
        pytest.param(date(2027, 3, 24), True, id="the event's week"),
        # The test week of 2027-03-29 to 2027-04-04 is after the event's week: it waits.
        pytest.param(date(2027, 3, 31), False, id="the week after"),
        pytest.param(date(2027, 5, 30), False, id="weeks after"),
    ],
)
def test_beside_the_a_event_a_marker_goal_is_read_unless_its_test_week_comes_after(
    engine: Engine, installed: Installed, rows: Rows, day: date, read_by_the_plan: bool
) -> None:
    # The world's A event on Sunday 2027-03-28 (step 17 of stage 3, part 2, ruling 12).
    a_marker_goal_beside(engine, rows.athlete_id, "ftp", day, None)

    state = call(engine, installed, rows.athlete_id, GET_ATHLETE_STATE, {})

    assert state["event"] == THE_WORLDS_EVENT
    assert state["marker_goal"] is not None
    assert state["marker_goal"]["read_by_the_plan"] is read_by_the_plan


def test_a_marker_goal_beside_a_b_event_alone_is_read_by_the_plan(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    # The world's event made a B event: no A event is in force, and a B event does
    # not stop a plan reading the marker goal (step 17 of stage 3, ruling 6).
    with Session(engine) as session, session.begin():
        session.execute(update(Goal).where(Goal.athlete_id == rows.athlete_id).values(priority="B"))
    a_marker_goal_beside(engine, rows.athlete_id, "ftp", date(2027, 2, 28), None)

    state = call(engine, installed, rows.athlete_id, GET_ATHLETE_STATE, {})

    assert state["event"] is None
    assert [one["priority"] for one in state["events"]] == ["B"]
    assert state["marker_goal"] is not None
    assert state["marker_goal"]["read_by_the_plan"] is True


def test_two_marker_goals_are_given_and_only_the_first_may_be_read(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    # The world's event set aside; a marker goal for the FTP of 270 W on Sunday
    # 2027-03-14 (test week 2027-03-08 to 2027-03-14, block from 2027-01-18) and one
    # for the FTP of 265 W on Sunday 2027-02-28 (test week 2027-02-22 to 2027-02-28,
    # block from 2027-01-04), stored in that order: the second comes first, its day
    # earlier. Both are of the bike, which the profile names.
    with Session(engine) as session, session.begin():
        session.execute(
            update(Goal).where(Goal.athlete_id == rows.athlete_id).values(status="set_aside")
        )
    a_marker_goal_beside(engine, rows.athlete_id, "ftp", date(2027, 3, 14), 270.0)
    a_marker_goal_beside(engine, rows.athlete_id, "ftp", date(2027, 2, 28), 265.0)

    state = call(engine, installed, rows.athlete_id, GET_ATHLETE_STATE, {})

    assert (state["event"], state["events"]) == (None, [])
    ftp = {
        "marker": "ftp",
        "sport": "bike",
        "test_week_first_day": "2027-02-22",
        "test_week_last_day": "2027-02-28",
        "focus_weeks": 8,
        "block_first_day": "2027-01-04",
        **NO_TARGET,
        "target_watts": 265.0,
        "reached": False,
        "not_practiced": False,
        # The first, its sport practiced, no A event: read.
        "read_by_the_plan": True,
    }
    later = ftp | {
        "test_week_first_day": "2027-03-08",
        "test_week_last_day": "2027-03-14",
        "block_first_day": "2027-01-18",
        "target_watts": 270.0,
        # Its sport practiced, but not the first: a plan reads one marker goal.
        "read_by_the_plan": False,
    }
    assert state["marker_goals"] == [ftp, later]
    assert state["marker_goal"] == ftp
