"""The tool `get_brief_options` (spec 15; step C3 of the coach). Every row and number here
is made up."""

import uuid
from datetime import date, time
from itertools import pairwise
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, update
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.athlete.availability import WEEKDAYS, clock_text, stored_week
from app.chat.tools.brief_options import GET_BRIEF_OPTIONS
from app.db.models import AvailabilityOverride, AvailabilityWindow, PlanningSetting
from app.methodology.loader import Installed
from app.planner.brief import LEAST_PERCENT, STEP_PERCENT
from app.planner.ready import MISSING
from tests.api.test_plan import an_athlete
from tests.chat.tools.world import MONDAY, Rows, call, refusal

pytestmark = pytest.mark.db


def as_the_tool(screen: dict[str, Any]) -> dict[str, Any]:
    """GET /plan/brief's answer, its fields selected and renamed as the tool's."""
    split, keys = screen["split"], screen["keys"]
    return {
        "week_start": screen["week_start"],
        "week_end": screen["week_end"],
        "phase": screen["phase"],
        "kind": screen["kind"],
        "planned_days": screen["planned_days"],
        "sports": screen["sports"],
        "refused": screen["refused"],
        # What becomes of a load above the most, the screen's own: since step C4 of the coach
        # a draft is taken above it as the athlete's brief is, so the tool sends it too.
        "load": screen["load"],
        "split": {
            "step_percent": split["step"],
            "least_percent": split["least"],
            "with_no_brief": split["methodology"],
            "source": split["source"],
            "suggested": split["suggested"],
        },
        "bricks": screen["bricks"],
        "days": [
            {"day": one["day"], "date": one["date"], "sports": one["allowed"]}
            for one in screen["days"]
        ],
        # Whether a template is its sport's long session is the screen's: the tool does not
        # send it (long distance, stage 3).
        "keys": {
            **keys,
            "templates": [
                {key: value for key, value in one.items() if key != "long"}
                for one in keys["templates"]
            ],
        },
        "long": [
            {
                "sport": one["sport"],
                "least_seconds": one["least"],
                "most_seconds": one["most"],
                "lengths_seconds": one["lengths"],
                "methodology_seconds": one["methodology"],
            }
            for one in screen["long"]
        ],
    }


def without_windows(options: dict[str, Any]) -> dict[str, Any]:
    """The tool's options without each day's windows, which the screen does not give (step
    C4 of the coach)."""
    return {
        **options,
        "days": [
            {key: value for key, value in one.items() if key != "windows"}
            for one in options["days"]
        ],
    }


def brief_screen(api: TestClient) -> Any:
    response = api.get("/api/v1/plan/brief", params={"week_start": MONDAY.isoformat()})
    assert response.status_code == 200, response.text
    return response.json()


def test_the_options_are_what_planning_reads_for_the_week_generate_makes_now(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    options = call(engine, installed, rows.athlete_id, GET_BRIEF_OPTIONS, {})

    assert without_windows(options) == as_the_tool(brief_screen(api))
    # On a Wednesday Generate makes the next Monday's week, of the bike alone.
    assert (options["week_start"], options["week_end"]) == ("2027-01-18", "2027-01-24")
    assert options["sports"] == ["bike"]
    assert options["refused"] is None
    # The planner's own steps of a split.
    assert (options["split"]["step_percent"], options["split"]["least_percent"]) == (
        STEP_PERCENT,
        LEAST_PERCENT,
    )
    # The bike alone: its whole share, and its whole percent on the steps.
    assert options["split"]["with_no_brief"] == [{"sport": "bike", "share": 1.0}]
    assert options["split"]["source"] == "default"
    assert options["split"]["suggested"] == [{"sport": "bike", "percent": 100}]
    # Monday is the reference cyclist's day of rest: no window allows a sport.
    assert options["days"][0] == {"day": "mon", "date": "2027-01-18", "sports": [], "windows": []}
    # The lengths of the long ride run from its least to its most, one step apart.
    (long,) = options["long"]
    lengths = long["lengths_seconds"]
    assert (lengths[0], lengths[-1]) == (long["least_seconds"], long["most_seconds"])
    assert len({b - a for a, b in pairwise(lengths)}) == 1


def a_split_of_her_own(engine: Engine, rows: Rows, split: dict[str, int]) -> None:
    with Session(engine) as session, session.begin():
        session.execute(
            update(PlanningSetting)
            .where(PlanningSetting.athlete_id == rows.athlete_id)
            .values(split=split)
        )


def test_with_the_athlete_s_own_split_the_shares_with_no_brief_are_hers(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    # The reference cyclist rides alone: a split of the bike at 100 % names exactly the
    # plan's sports, so the plan reads it.
    a_split_of_her_own(engine, rows, {"bike": 100})

    options = call(engine, installed, rows.athlete_id, GET_BRIEF_OPTIONS, {})

    assert without_windows(options) == as_the_tool(brief_screen(api))
    assert options["split"]["source"] == "athlete"
    assert options["split"]["with_no_brief"] == [{"sport": "bike", "share": 1.0}]
    assert options["split"]["suggested"] == [{"sport": "bike", "percent": 100}]


def test_an_own_split_of_other_sports_is_not_read_and_the_shares_are_the_default(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    # A split of the bike and the run does not name exactly the plan's one sport.
    a_split_of_her_own(engine, rows, {"bike": 60, "run": 40})

    options = call(engine, installed, rows.athlete_id, GET_BRIEF_OPTIONS, {})

    assert without_windows(options) == as_the_tool(brief_screen(api))
    assert options["split"]["source"] == "default"
    assert options["split"]["with_no_brief"] == [{"sport": "bike", "share": 1.0}]


# --- each planned day's windows (step C4 of the coach) ---------------------------------------


def test_each_planned_days_windows_are_the_athletes_hours_with_the_plans_sports(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    options = call(engine, installed, rows.athlete_id, GET_BRIEF_OPTIONS, {})
    with Session(engine) as session:
        template = stored_week(session, rows.athlete_id)

    # Only the planned days are listed, as before; each with the template's windows of
    # its weekday that allow a sport of the plan, by start.
    assert [one["day"] for one in options["days"]] == list(WEEKDAYS[: len(options["days"])])
    for day in options["days"]:
        assert day["windows"] == [
            {
                "start": clock_text(one.start),
                "end": clock_text(one.end),
                "sports": [s for s in options["sports"] if one.sports is None or s in one.sports],
            }
            for one in template[day["day"]]
            if one.sports is None or set(one.sports) & set(options["sports"])
        ]
        # A day's sports are those its windows allow.
        assert day["sports"] == sorted(
            {s for one in day["windows"] for s in one["sports"]}, key=options["sports"].index
        )


def test_a_day_of_two_windows_gives_both_by_start_and_one_of_no_plan_sport_is_left_out(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    # Made-up hours on the Tuesday: a morning ride, an evening window of any sport, and
    # a window for the swim alone, which the plan of the bike alone does not plan.
    with Session(engine) as session, session.begin():
        session.execute(
            delete(AvailabilityWindow).where(
                AvailabilityWindow.athlete_id == rows.athlete_id,
                AvailabilityWindow.weekday == "tue",
            )
        )
        for start, end, sports in (
            (time(18, 30), time(20, 0), None),
            (time(6, 15), time(7, 45), ["bike"]),
            (time(12, 0), time(13, 0), ["swim"]),
        ):
            session.add(
                AvailabilityWindow(
                    athlete_id=rows.athlete_id,
                    weekday="tue",
                    start_time=start,
                    end_time=end,
                    sports=sports,
                )
            )

    options = call(engine, installed, rows.athlete_id, GET_BRIEF_OPTIONS, {})

    (tuesday,) = [one for one in options["days"] if one["day"] == "tue"]
    assert tuesday == {
        "day": "tue",
        "date": "2027-01-19",
        "sports": ["bike"],
        "windows": [
            {"start": "06:15", "end": "07:45", "sports": ["bike"]},
            {"start": "18:30", "end": "20:00", "sports": ["bike"]},
        ],
    }


def test_a_dates_own_windows_are_given_in_place_of_the_template(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    # The planner honours a date's override; so do the hours given.
    with Session(engine) as session, session.begin():
        session.add(
            AvailabilityOverride(
                athlete_id=rows.athlete_id,
                local_date=date(2027, 1, 19),
                windows=[{"start": "05:30", "end": "06:30", "sports": ["bike"]}],
            )
        )

    options = call(engine, installed, rows.athlete_id, GET_BRIEF_OPTIONS, {})

    (tuesday,) = [one for one in options["days"] if one["day"] == "tue"]
    assert tuesday["windows"] == [{"start": "05:30", "end": "06:30", "sports": ["bike"]}]


def test_before_the_first_sync_it_refuses(engine: Engine, installed: Installed) -> None:
    assert refusal(engine, installed, uuid.uuid7(), GET_BRIEF_OPTIONS, {}) == NO_ATHLETE


def test_what_is_missing_is_refused_with_generates_sentences_as_its_route_writes_them(
    engine: Engine, installed: Installed, api: TestClient
) -> None:
    with Session(engine) as session, session.begin():
        athlete_id = an_athlete(session).id
    route = api.get("/api/v1/plan/brief", params={"week_start": MONDAY.isoformat()})

    sentence = refusal(engine, installed, athlete_id, GET_BRIEF_OPTIONS, {})

    # The athlete has no sync, no FTP, no window and no methodology: the four sentences
    # in the planner's order, joined by a space, the last full stop dropped.
    assert sentence == " ".join(
        MISSING[case] for case in ("stale_sync", "no_ftp", "no_window", "no_methodology")
    ).removesuffix(".")
    assert (route.status_code, route.json()["detail"]) == (409, sentence)
