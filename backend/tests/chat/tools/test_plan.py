"""The tool `get_plan` (spec 15). Every plan and number here is made up."""

import uuid
from datetime import date, time
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, update
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.chat.tools.plan import GET_PLAN
from app.db.models import Goal, PlanningSetting, PlanWeek
from app.methodology.loader import Installed
from app.planner.ready import MISSING
from tests.api.made_up_plans import Made, ftp_step, store_plan
from tests.api.test_plan import an_athlete
from tests.api.test_week_marks import preview_and_apply
from tests.chat.tools.test_athlete_state import a_marker_goal
from tests.chat.tools.world import MONDAY, NOW, Rows, call, read, refusal

pytestmark = pytest.mark.db

# A made-up reason, as an athlete might write one.
WHY = "A made-up reason: a lighter week before a made-up trip."
# A brief the reference cyclist's week of the 18th can take: one key session at a level
# set, and a reason. Made up.
BRIEF: dict[str, Any] = {
    "keys": [{"template": "bike_long_intervals", "level": 1}],
    "why": WHY,
}


def test_a_plan_stored_by_hand_is_its_outline(engine: Engine, installed: Installed) -> None:
    with Session(engine) as session, session.begin():
        athlete_id = an_athlete(session).id
    store_plan(
        engine,
        athlete_id,
        MONDAY,
        [
            Made(
                MONDAY,
                time(18, 0),
                "Made-up ride",
                50.0,
                ftp_step("work", 3600, (0.6, 0.7), (150, 175)),
            )
        ],
        made_at=NOW,
        parameters={
            "event": {"name": "A made-up race", "day": "2027-03-28"},
            "snapshot": {"ftp": 250.0, "lthr": 160.0},
            "reference_load": 280.0,
            "fitness": 42.0,
            "series_last_day": "2027-01-12",
        },
    )

    assert call(engine, installed, athlete_id, GET_PLAN, {}) == {
        "today": "2027-01-13",
        # On a Wednesday Generate makes the next Monday's week, which this plan holds.
        "next_week": {
            "week_start": "2027-01-18",
            "week_end": "2027-01-24",
            "planned": True,
            "edited": False,
        },
        # The athlete has no sync, no FTP, no window and no methodology.
        "missing": [
            MISSING["stale_sync"],
            MISSING["no_ftp"],
            MISSING["no_window"],
            MISSING["no_methodology"],
        ],
        "plan": {
            "made_on": "2027-01-13",
            "week_start": "2027-01-18",
            "is_next": True,
            "methodology_name": "Polarized 80/20",
            "methodology_installed": True,
            "methodology_changed": False,
            "event_name": "A made-up race",
            "event_day": "2027-03-28",
            # The plan read no event besides its own.
            "events": [],
            "phases": [
                {
                    "name": "build",
                    "first_day": "2027-01-18",
                    "last_day": "2027-01-24",
                    "no_week": None,
                    # The plan read no marker goal (step 16 of stage 3, part 2).
                    "focus": None,
                }
            ],
            "weeks": [
                {
                    "week_start": "2027-01-18",
                    "week_end": "2027-01-24",
                    "phase": "build",
                    "kind": "build",
                    "planned_days": 7,
                    "target_load": 300.0,
                    "set_by": "progression",
                    "generated": True,
                }
            ],
            # No FTP or LTHR is confirmed now, and the plan was made with both:
            # its thresholds have changed. Its copy holds no split. It was made for
            # the race of 28 March, which is still ahead, and no event is in force
            # now: its event has changed.
            "made_from": {
                "ftp_watts": 250.0,
                "lthr_bpm": 160.0,
                "threshold_pace_s_per_km": None,
                "css_s_per_100m": None,
                "reference_load": 280.0,
                "fitness": 42.0,
                "series_last_day": "2027-01-12",
                "own_split": None,
                "thresholds_changed": True,
                "event_changed": True,
            },
            # Its week was made with no brief.
            "brief": None,
            # Its own event, on 28 March, is far from its week.
            "week_events": [],
            # The Polarized file plans no double threshold day.
            "doubles_left_out": [],
            # No marker goal read: no focus and no test.
            "week_focus": None,
            "week_test": None,
        },
    }


def test_the_brief_its_week_was_made_with_is_given_as_planning_shows_it(
    engine: Engine, installed: Installed, api: TestClient
) -> None:
    with Session(engine) as session, session.begin():
        athlete_id = an_athlete(session).id
    store_plan(
        engine,
        athlete_id,
        MONDAY,
        [
            Made(
                MONDAY,
                time(18, 0),
                "Made-up ride",
                50.0,
                ftp_step("work", 3600, (0.6, 0.7), (150, 175)),
            )
        ],
        made_at=NOW,
        parameters={
            "event": None,
            "snapshot": {"ftp": 250.0, "lthr": 160.0},
            "reference_load": 280.0,
            "fitness": 42.0,
            "series_last_day": "2027-01-12",
            "sports": ["bike", "run"],
            # The athlete's own split, as the copy keeps it: the run first here too.
            "split": {"run": 40, "bike": 60},
            # As the copy keeps it: a JSON column holds no order of keys, so the
            # run comes first here and the tool still lists the bike first.
            "brief": {
                "load": 320.5,
                "split": {"run": 30, "bike": 70},
                "bricks": [["sat", "bike_run"]],
                "days": {"tue": ["bike"], "sun": ["bike", "run"]},
                "keys": [
                    {"template": "bike_short_intervals", "level": 2},
                    {"template": "run_long_intervals", "level": None},
                ],
                "long": {"run": 5_400, "bike": 10_800},
            },
            "brief_by": "athlete",
            "brief_why": WHY,
        },
    )
    with Session(engine) as session, session.begin():
        session.execute(update(PlanWeek).values(set_by="brief", target_load=320.5))

    plan = call(engine, installed, athlete_id, GET_PLAN, {})["plan"]

    # Made with the athlete's own split, listed bike first; made for no event, with
    # none in force now: the event has not changed.
    assert plan["made_from"]["own_split"] == [
        {"sport": "bike", "percent": 60},
        {"sport": "run", "percent": 40},
    ]
    assert plan["made_from"]["event_changed"] is False
    assert plan["weeks"][0]["set_by"] == "brief"
    assert plan["weeks"][0]["target_load"] == 320.5
    assert plan["brief"] == {
        "by": "athlete",
        "why": WHY,
        "load": 320.5,
        "split": [{"sport": "bike", "percent": 70}, {"sport": "run", "percent": 30}],
        "bricks": [{"day": "sat", "kind": "bike_run"}],
        "days": [{"day": "tue", "sports": ["bike"]}, {"day": "sun", "sports": ["bike", "run"]}],
        # Named as the plan's own methodology file names them.
        "keys": [
            {"template": "bike_short_intervals", "name": "Short intervals", "level": 2},
            {"template": "run_long_intervals", "name": "Long run intervals", "level": None},
        ],
        "long": [{"sport": "bike", "seconds": 10_800}, {"sport": "run", "seconds": 5_400}],
    }
    (week,) = read(api, "/api/v1/plan/weeks", **{"from": "2027-01-18", "to": "2027-01-18"})["weeks"]
    assert plan["brief"] == week["brief"]


def test_the_events_a_plan_read_and_those_of_its_week_are_given_as_planning_shows_them(
    engine: Engine, installed: Installed, api: TestClient
) -> None:
    with Session(engine) as session, session.begin():
        athlete_id = an_athlete(session).id
    store_plan(
        engine,
        athlete_id,
        MONDAY,
        [
            Made(
                MONDAY,
                time(18, 0),
                "Made-up ride",
                50.0,
                ftp_step("work", 3600, (0.6, 0.7), (150, 175)),
            )
        ],
        made_at=NOW,
        parameters={
            "event": {"name": "A made-up race", "day": "2027-03-28"},
            "snapshot": {"ftp": 250.0, "lthr": 160.0},
            "reference_load": 280.0,
            "fitness": 42.0,
            "series_last_day": "2027-01-12",
            # As the copy keeps them, in day order: a C event on the week's
            # Wednesday, and a B event on the next week's Monday with 4 lighter days.
            "events": [["2027-01-20", "C", 0], ["2027-01-25", "B", 4]],
        },
    )

    plan = call(engine, installed, athlete_id, GET_PLAN, {})["plan"]

    assert plan["events"] == [
        {"day": "2027-01-20", "priority": "C", "light_days": 0},
        {"day": "2027-01-25", "priority": "B", "light_days": 4},
    ]
    # The C event is in the week, with no lighter day. The B event is not; its 4
    # lighter days are Thursday 21 to Sunday 24 January, all in the week. Its own
    # A event, on 28 March, is not near it.
    assert plan["week_events"] == [
        {"day": "2027-01-20", "priority": "C", "in_week": True, "light_days": []},
        {
            "day": "2027-01-25",
            "priority": "B",
            "in_week": False,
            "light_days": ["2027-01-21", "2027-01-22", "2027-01-23", "2027-01-24"],
        },
    ]
    assert plan["events"] == read(api, "/api/v1/plan")["plan"]["events"]
    (week,) = read(api, "/api/v1/plan/weeks", **{"from": "2027-01-18", "to": "2027-01-18"})["weeks"]
    assert plan["week_events"] == week["events"]


def as_the_tool(screen: dict[str, Any], week: dict[str, Any] | None) -> dict[str, Any]:
    """GET /plan's answer, its fields selected and renamed as the tool's, with the brief of
    the generated week as GET /plan/weeks answers that week (`week`)."""
    plan = screen["plan"]
    after = screen["next"]
    return {
        "today": screen["today"],
        # The tool gives the provider these four and no more: a field the screen gains
        # is not a field the tool gained.
        "next_week": None
        if after is None
        else {key: after[key] for key in ("week_start", "week_end", "planned", "edited")},
        "missing": [one["sentence"] for one in screen["missing"]],
        "plan": None
        if plan is None
        else {
            "made_on": plan["made_on"],
            "week_start": plan["week_start"],
            "is_next": plan["is_next"],
            "methodology_name": plan["methodology"]["name"],
            "methodology_installed": plan["methodology"]["installed"],
            "methodology_changed": plan["methodology"]["changed"],
            "event_name": None if plan["event"] is None else plan["event"]["name"],
            "event_day": None if plan["event"] is None else plan["event"]["day"],
            "events": plan["events"],
            "phases": plan["phases"],
            "weeks": plan["weeks"],
            "made_from": {
                "ftp_watts": plan["made_from"]["ftp"],
                "lthr_bpm": plan["made_from"]["lthr"],
                "threshold_pace_s_per_km": plan["made_from"]["threshold_pace"],
                "css_s_per_100m": plan["made_from"]["css"],
                "reference_load": plan["made_from"]["reference_load"],
                "fitness": plan["made_from"]["fitness"],
                "series_last_day": plan["made_from"]["series_last_day"],
                "own_split": plan["made_from"]["own_split"],
                "thresholds_changed": plan["made_from"]["thresholds_changed"],
                "event_changed": plan["made_from"]["event_changed"],
            },
            "brief": None if week is None else week["brief"],
            "week_events": [] if week is None else week["events"],
            "doubles_left_out": [] if week is None else week["doubles_left_out"],
            "week_focus": None if week is None else week["focus"],
            "week_test": None if week is None else week["test"],
        },
    }


def generated_week(api: TestClient) -> dict[str, Any]:
    (week,) = read(
        api, "/api/v1/plan/weeks", **{"from": MONDAY.isoformat(), "to": MONDAY.isoformat()}
    )["weeks"]
    assert isinstance(week, dict)
    return week


def test_a_plan_generated_is_the_one_planning_shows(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    assert call(engine, installed, rows.athlete_id, GET_PLAN, {}) == as_the_tool(
        read(api, "/api/v1/plan"), None
    )
    generated = api.post("/api/v1/plan/generate", json={"week_start": MONDAY.isoformat()})
    assert generated.status_code == 200, generated.text

    plan = call(engine, installed, rows.athlete_id, GET_PLAN, {})

    assert plan == as_the_tool(read(api, "/api/v1/plan"), generated_week(api))
    assert plan["plan"] is not None
    assert plan["plan"]["brief"] is None
    assert plan["missing"] == []


def test_a_plan_with_a_marker_goal_gives_its_focus_and_test_as_planning_shows_them(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    # The world's event set aside and an FTP goal whose day, Wednesday 20 January, names
    # the week of the 18th as its test week (step 16 of stage 3, part 2).
    a_marker_goal(engine, rows.athlete_id, "ftp", None, day=date(2027, 1, 20))
    generated = api.post("/api/v1/plan/generate", json={"week_start": MONDAY.isoformat()})
    assert generated.status_code == 200, generated.text

    plan = call(engine, installed, rows.athlete_id, GET_PLAN, {})

    assert plan == as_the_tool(read(api, "/api/v1/plan"), generated_week(api))
    assert plan["plan"] is not None
    assert [one["focus"] for one in plan["plan"]["phases"]] == ["bike"]
    assert plan["plan"]["week_focus"] == "bike"
    assert plan["plan"]["week_test"] == {"marker": "ftp", "planned": True, "sentence": None}
    # Nothing else of the goal leaves the machine: no marker block, no goal changed.
    assert "marker" not in plan["plan"]
    assert "goal_changed" not in plan["plan"]["made_from"]


def test_a_plan_generated_with_a_brief_is_the_one_planning_shows(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    generated = api.post(
        "/api/v1/plan/generate",
        json={"week_start": MONDAY.isoformat(), "brief": BRIEF},
    )
    assert generated.status_code == 200, generated.text

    plan = call(engine, installed, rows.athlete_id, GET_PLAN, {})

    assert plan == as_the_tool(read(api, "/api/v1/plan"), generated_week(api))
    assert plan["plan"]["brief"] == {
        "by": "athlete",
        "why": WHY,
        "load": None,
        "split": None,
        "bricks": None,
        "days": None,
        "keys": [{"template": "bike_long_intervals", "name": "Long intervals", "level": 1}],
        "long": None,
    }


def test_the_week_generate_makes_now_says_it_was_changed_by_hand(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    generated = api.post("/api/v1/plan/generate", json={"week_start": MONDAY.isoformat()})
    assert generated.status_code == 200, generated.text
    session_id = generated_week(api)["sessions"][0]["id"]
    preview_and_apply(api, [{"type": "skip_session", "session": session_id}])

    plan = call(engine, installed, rows.athlete_id, GET_PLAN, {})

    assert plan == as_the_tool(read(api, "/api/v1/plan"), generated_week(api))
    assert plan["next_week"] == {
        "week_start": "2027-01-18",
        "week_end": "2027-01-24",
        "planned": True,
        "edited": True,
    }


def test_a_plan_generated_with_the_athlete_s_own_split_gives_it(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    # The reference cyclist rides alone: a split of the bike at 100 % names exactly
    # the plan's sports, so Generate reads it. The athlete's row of settings exists.
    with Session(engine) as session, session.begin():
        session.execute(
            update(PlanningSetting)
            .where(PlanningSetting.athlete_id == rows.athlete_id)
            .values(split={"bike": 100})
        )
    generated = api.post("/api/v1/plan/generate", json={"week_start": MONDAY.isoformat()})
    assert generated.status_code == 200, generated.text

    plan = call(engine, installed, rows.athlete_id, GET_PLAN, {})

    assert plan == as_the_tool(read(api, "/api/v1/plan"), generated_week(api))
    assert plan["plan"]["made_from"]["own_split"] == [{"sport": "bike", "percent": 100}]
    assert plan["plan"]["made_from"]["event_changed"] is False


def test_a_plan_whose_event_was_set_aside_says_its_event_changed(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    generated = api.post("/api/v1/plan/generate", json={"week_start": MONDAY.isoformat()})
    assert generated.status_code == 200, generated.text
    # Made for the cycling race of 28 March; then the race is set aside, and the
    # plan's week has no event in force.
    with Session(engine) as session, session.begin():
        session.execute(
            update(Goal).where(Goal.athlete_id == rows.athlete_id).values(status="set_aside")
        )

    plan = call(engine, installed, rows.athlete_id, GET_PLAN, {})

    assert plan == as_the_tool(read(api, "/api/v1/plan"), generated_week(api))
    assert plan["plan"]["made_from"]["own_split"] is None
    assert plan["plan"]["made_from"]["event_changed"] is True


def test_before_the_first_sync_it_refuses(engine: Engine, installed: Installed) -> None:
    assert refusal(engine, installed, uuid.uuid7(), GET_PLAN, {}) == NO_ATHLETE
