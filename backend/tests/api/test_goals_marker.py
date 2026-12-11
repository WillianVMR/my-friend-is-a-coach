"""A marker goal on the goal's routes (spec 3.2, 16; step 16 of stage 3, part 1).

Every day and number here is made up; every expected value is worked out by hand.
"""

import uuid
from datetime import UTC, date, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.db.models import Athlete, Goal, Threshold
from tests.api.test_goals import (
    GOALS,
    NO_MARKER,
    Clock,
    anonymous,
    api,
    athlete,
    clock,
    count,
    every_table,
    refusal,
    stored,
)
from tests.api.test_goals import event as an_event

__all__ = ["anonymous", "api", "athlete", "clock"]

pytestmark = pytest.mark.db

# Raise the FTP to 265 watts, the test in the week of Sunday 31 January 2027.
FTP = {"type": "marker", "marker": "ftp", "date": "2027-01-31", "target": 265}


def marker(**changed: Any) -> dict[str, Any]:
    said: dict[str, Any] = dict(FTP)
    said.update(changed)
    return {key: value for key, value in said.items() if value is not ...}


def post(api: TestClient, body: dict[str, Any]) -> dict[str, Any]:
    response = api.post(GOALS, json=body)
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def put(api: TestClient, goal_id: str, body: dict[str, Any]) -> dict[str, Any]:
    response = api.put(f"{GOALS}/{goal_id}", json=body)
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def confirm(engine: Engine, athlete: Athlete, sport: str, kind: str, value: float) -> None:
    """A value the athlete confirmed, holding from 1 November 2026."""
    with Session(engine) as session, session.begin():
        session.add(
            Threshold(
                athlete_id=athlete.id,
                sport=sport,
                kind=kind,
                value=value,
                source="manual",
                valid_from=date(2026, 11, 1),
                confirmed_at=datetime(2026, 11, 1, 12, 0, tzinfo=UTC),
            )
        )


# --- setting a marker goal -------------------------------------------------------------------


def test_a_marker_goal_set_is_the_one_in_force(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    after = post(api, marker())

    goal_id = after["in_force"][0]["id"]
    assert after["base"] is None
    assert after["in_force"] == [
        {
            "id": goal_id,
            "type": "marker",
            "state": "in_force",
            "name": None,
            "discipline": None,
            "sports": ["bike"],
            "format": None,
            "legs": None,
            "date": "2027-01-31",
            "distance_km": None,
            "duration": None,
            "priority": None,
            "light_days": None,
            "can_take_back": False,
            "not_practiced": [],
            "marker": "ftp",
            "target": 265.0,
            # None said: 8 weeks.
            "focus_weeks": 8,
            # The test week runs from Monday 25 to Sunday 31 January; 7 weeks before it
            # begins Monday 7 December.
            "block_first_day": "2026-12-07",
            "test_week_first_day": "2027-01-25",
            "test_week_last_day": "2027-01-31",
            # No FTP confirmed.
            "threshold_now": None,
            "reached": None,
            # The one goal in force, read by the plan.
            "not_planned_yet": None,
            "test_week_note": None,
        }
    ]
    assert after["earlier"] == []
    assert api.get(GOALS).json() == after
    with Session(engine) as session:
        row = session.get_one(Goal, uuid.UUID(goal_id))
        assert (row.type, row.name, row.marker, row.sports) == ("marker", "", "ftp", ["bike"])
        assert (row.event_date, row.focus_weeks, row.target_value) == (date(2027, 1, 31), 8, 265)


@pytest.mark.parametrize(
    ("weeks", "first_day"),
    # Monday 25 January less 5, 6 and 7 weeks.
    [(6, "2026-12-21"), (7, "2026-12-14"), (8, "2026-12-07")],
)
def test_the_block_ends_with_the_test_week_for_each_length(
    api: TestClient, athlete: Athlete, weeks: int, first_day: str
) -> None:
    # A Wednesday: the test week is still Monday 25 to Sunday 31 January.
    goal = post(api, marker(date="2027-01-27", focus_weeks=weeks))["in_force"][0]

    assert (goal["focus_weeks"], goal["block_first_day"]) == (weeks, first_day)
    assert (goal["test_week_first_day"], goal["test_week_last_day"]) == (
        "2027-01-25",
        "2027-01-31",
    )


def test_a_marker_goal_needs_no_target(api: TestClient, athlete: Athlete) -> None:
    goal = post(api, marker(target=...))["in_force"][0]

    assert (goal["target"], goal["reached"]) == (None, None)


@pytest.mark.parametrize(("confirmed", "reached"), [(264.0, False), (265.0, True), (266.0, True)])
def test_an_ftp_target_is_reached_at_or_above_it(
    api: TestClient, athlete: Athlete, engine: Engine, confirmed: float, reached: bool
) -> None:
    confirm(engine, athlete, "bike", "ftp", confirmed)

    goal = post(api, marker())["in_force"][0]

    assert (goal["threshold_now"], goal["reached"]) == (confirmed, reached)


def test_with_no_target_the_threshold_now_is_said_and_nothing_reached(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    confirm(engine, athlete, "bike", "ftp", 270.0)

    goal = post(api, marker(target=...))["in_force"][0]

    assert (goal["threshold_now"], goal["reached"]) == (270.0, None)


@pytest.mark.parametrize(("confirmed", "reached"), [(244.0, True), (245.0, True), (246.0, False)])
def test_a_threshold_pace_target_typed_as_text_is_reached_at_or_below_it(
    api: TestClient, athlete: Athlete, engine: Engine, confirmed: float, reached: bool
) -> None:
    confirm(engine, athlete, "run", "threshold_pace", confirmed)

    goal = post(api, marker(marker="threshold_pace", target=..., target_pace="4:05"))["in_force"][0]

    # 4 * 60 + 5 = 245 seconds per kilometre.
    assert (goal["marker"], goal["sports"], goal["target"]) == ("threshold_pace", ["run"], 245.0)
    assert (goal["threshold_now"], goal["reached"]) == (confirmed, reached)
    # The profile names the bike alone.
    assert goal["not_practiced"] == ["run"]


def test_a_css_target_on_a_half_second_is_kept_and_compared(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    confirm(engine, athlete, "swim", "css", 101.0)

    goal = post(api, marker(marker="css", target=..., target_pace="1:40.5"))["in_force"][0]

    # 60 + 40 + 0.5 = 100.5 seconds per 100 m; a CSS of 101 is slower.
    assert (goal["sports"], goal["target"], goal["threshold_now"], goal["reached"]) == (
        ["swim"],
        100.5,
        101.0,
        False,
    )


def test_another_sports_threshold_is_not_the_markers(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    confirm(engine, athlete, "bike", "ftp", 270.0)
    confirm(engine, athlete, "run", "lthr", 170.0)

    goal = post(api, marker(marker="threshold_pace", target=..., target_pace="4:05"))["in_force"][0]

    assert (goal["threshold_now"], goal["reached"]) == (None, None)


# --- what cannot be a marker goal ------------------------------------------------------------


@pytest.mark.parametrize(
    ("changed", "sentence"),
    [
        ({"date": "2026-11-30"}, "A marker goal's test cannot be on a day that has passed"),
        # 2026-12-01 + 730 days is 2028-11-30.
        ({"date": "2028-12-01"}, "A marker goal's test can be at most two years ahead"),
        ({"focus_weeks": 5}, "A focus block lasts 6, 7 or 8 weeks"),
        ({"focus_weeks": 9}, "A focus block lasts 6, 7 or 8 weeks"),
        ({"target": 601}, "An FTP is between 50 and 600 watts"),
        ({"target": 49}, "An FTP is between 50 and 600 watts"),
        ({"target": 265.5}, "An FTP is a whole number of watts"),
        (
            {"marker": "threshold_pace", "target": ..., "target_pace": "4.05"},
            "A pace is written as minutes and two digits of seconds, like 4:05",
        ),
        (
            {"marker": "threshold_pace", "target": ..., "target_pace": "10:01"},
            "A threshold pace is between 2:30 and 10:00 per kilometre",
        ),
        (
            {"marker": "css", "target": ..., "target_pace": "1:40.25"},
            "A CSS is written as minutes and two digits of seconds, like 1:40,"
            " or with a half second, like 1:40.5",
        ),
        (
            {"marker": "css", "target": ..., "target_pace": "5:00.5"},
            "A CSS is between 0:50 and 5:00 per 100 m",
        ),
        # The day before the block, the block before the target.
        (
            {"date": "2026-11-30", "focus_weeks": 5},
            "A marker goal's test cannot be on a day that has passed",
        ),
        ({"focus_weeks": 5, "target": 601}, "A focus block lasts 6, 7 or 8 weeks"),
    ],
)
def test_what_cannot_be_a_marker_goal_is_refused_with_its_sentence_and_writes_nothing(
    api: TestClient, athlete: Athlete, engine: Engine, changed: dict[str, Any], sentence: str
) -> None:
    response = api.post(GOALS, json=marker(**changed))

    assert refusal(response) == (422, sentence)
    assert count(engine) == 0


@pytest.mark.parametrize(
    "changed",
    [
        # None of the three markers.
        {"marker": "lthr"},
        # A target in the wrong field.
        {"target": ..., "target_pace": "4:00"},
        {"marker": "threshold_pace", "target": 245},
        {"marker": "css", "target": 100},
        # A number as text, not a number.
        {"target": "265"},
        # No day.
        {"date": ...},
        # Not a whole number of weeks.
        {"focus_weeks": 7.5},
    ],
)
def test_what_the_framework_refuses_is_its_own_list(
    api: TestClient, athlete: Athlete, engine: Engine, changed: dict[str, Any]
) -> None:
    response = api.post(GOALS, json=marker(**changed))

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)
    assert count(engine) == 0


@pytest.mark.parametrize("number", ["NaN", "Infinity", "-Infinity"])
def test_a_target_that_is_not_a_number_is_the_frameworks_to_refuse(
    api: TestClient, athlete: Athlete, engine: Engine, number: str
) -> None:
    # As the thresholds' own route refuses one: text is never a number (strict).
    response = api.post(GOALS, json=marker(target=number))

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)
    assert count(engine) == 0


@pytest.mark.parametrize("number", ["NaN", "Infinity", "-Infinity"])
def test_a_target_that_is_a_literal_not_a_number_is_the_rules_to_refuse(
    api: TestClient, athlete: Athlete, engine: Engine, number: str
) -> None:
    # The literal in the body, not text: it reaches the rule, which says the FTP's
    # sentence. The framework's own answer would repeat it, and cannot be written.
    body = '{"type": "marker", "marker": "ftp", "date": "2027-01-31", "target": ' + number + "}"
    response = api.post(GOALS, content=body, headers={"Content-Type": "application/json"})

    assert refusal(response) == (422, "An FTP is a whole number of watts")
    assert count(engine) == 0


@pytest.mark.parametrize("number", ["NaN", "Infinity", "-Infinity"])
def test_a_change_to_a_literal_not_a_number_is_refused_and_changes_nothing(
    api: TestClient, athlete: Athlete, engine: Engine, number: str
) -> None:
    goal_id = post(api, marker())["in_force"][0]["id"]
    before = stored(engine)
    body = (
        '{"type": "marker", "marker": "ftp", "date": "2027-01-31", "status": "active",'
        ' "target": ' + number + "}"
    )
    response = api.put(
        f"{GOALS}/{goal_id}", content=body, headers={"Content-Type": "application/json"}
    )

    assert refusal(response) == (422, "An FTP is a whole number of watts")
    assert stored(engine) == before


def test_without_an_athlete_no_marker_goal_can_be_set(api: TestClient, engine: Engine) -> None:
    response = api.post(GOALS, json=marker())

    assert refusal(response) == (409, NO_ATHLETE)
    assert count(engine) == 0


# --- one goal in force -----------------------------------------------------------------------


def test_the_same_marker_goal_sent_twice_writes_nothing(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    first = post(api, marker(focus_weeks=7))
    before = every_table(engine)

    again = post(api, marker(focus_weeks=7))

    assert again == first
    assert every_table(engine) == before


@pytest.mark.parametrize(
    "changed", [{"focus_weeks": 6}, {"target": 270}, {"marker": "css", "target": ...}]
)
def test_another_marker_goal_beside_one_in_force_is_set(
    api: TestClient, athlete: Athlete, engine: Engine, changed: dict[str, Any]
) -> None:
    # Step 17 of stage 3: several goals may be in force.
    post(api, marker())

    post(api, marker(**changed))

    assert count(engine) == 2


def test_a_marker_goal_beside_an_event_in_force_is_set(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    post(api, an_event())

    post(api, marker())

    assert count(engine) == 2


def test_an_event_beside_a_marker_goal_in_force_is_set(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    post(api, marker())

    post(api, an_event())

    assert count(engine) == 2


# --- changing a marker goal ------------------------------------------------------------------


def test_a_marker_goal_can_be_changed(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    goal_id = post(api, marker())["in_force"][0]["id"]

    after = put(
        api,
        goal_id,
        marker(marker="css", target=..., target_pace="1:38", focus_weeks=6, status="active"),
    )

    goal = after["in_force"][0]
    # 60 + 38 = 98 seconds per 100 m; a block of 6 weeks ends with the week of the 25th.
    assert (goal["id"], goal["marker"], goal["sports"], goal["target"]) == (
        goal_id,
        "css",
        ["swim"],
        98.0,
    )
    assert (goal["focus_weeks"], goal["block_first_day"]) == (6, "2026-12-21")
    assert count(engine) == 1


def test_a_change_that_changes_nothing_writes_nothing(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    goal_id = post(api, marker())["in_force"][0]["id"]
    before = every_table(engine)

    put(api, goal_id, marker(status="active"))

    assert every_table(engine) == before


def test_set_aside_and_take_back(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    goal_id = post(api, marker())["in_force"][0]["id"]

    aside = put(api, goal_id, marker(status="set_aside"))

    assert (aside["in_force"], aside["base"]["type"]) == ([], "base")
    (earlier,) = aside["earlier"]
    assert (earlier["id"], earlier["type"], earlier["state"], earlier["can_take_back"]) == (
        goal_id,
        "marker",
        "set_aside",
        True,
    )

    back = put(api, goal_id, marker(status="active"))

    assert (back["in_force"][0]["id"], back["in_force"][0]["state"]) == (goal_id, "in_force")
    assert back["earlier"] == []
    assert count(engine) == 1


def test_a_set_aside_marker_goal_is_taken_back_while_an_event_is_in_force(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    # Step 17 of stage 3: no goal in force stands in a marker goal's way.
    goal_id = post(api, marker())["in_force"][0]["id"]
    put(api, goal_id, marker(status="set_aside"))
    post(api, an_event())

    response = api.put(f"{GOALS}/{goal_id}", json=marker(status="active"))

    assert response.status_code == 200, response.text
    with Session(engine) as session:
        assert session.get_one(Goal, uuid.UUID(goal_id)).status == "active"


def test_a_goal_never_changes_its_kind(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    event_id = post(api, an_event())["in_force"][0]["id"]
    put_event = api.put(f"{GOALS}/{event_id}", json=an_event(status="set_aside"))
    assert put_event.status_code == 200
    marker_id = post(api, marker())["in_force"][0]["id"]
    before = stored(engine)

    as_marker = api.put(f"{GOALS}/{event_id}", json=marker(status="active"))
    as_event = api.put(f"{GOALS}/{marker_id}", json=an_event(status="active"))

    assert refusal(as_marker) == (404, "There is no such goal")
    assert refusal(as_event) == (404, "There is no such goal")
    assert stored(engine) == before


def test_an_unknown_marker_goal_is_not_found(api: TestClient, athlete: Athlete) -> None:
    response = api.put(f"{GOALS}/{uuid.uuid4()}", json=marker(status="active"))

    assert refusal(response) == (404, "There is no such goal")


def test_a_marker_goal_whose_test_day_has_passed_cannot_be_changed(
    api: TestClient, athlete: Athlete, engine: Engine, clock: Clock
) -> None:
    goal_id = post(api, marker(date="2026-12-06"))["in_force"][0]["id"]
    clock.now = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)
    before = stored(engine)

    for status in ("active", "set_aside"):
        response = api.put(
            f"{GOALS}/{goal_id}", json=marker(status=status, focus_weeks=5, date="2027-02-07")
        )
        # Before the fields are looked at.
        assert refusal(response) == (409, "This goal's test day has passed")
    assert stored(engine) == before


def test_a_change_is_checked_whatever_the_status(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    goal_id = post(api, marker())["in_force"][0]["id"]
    before = stored(engine)

    response = api.put(f"{GOALS}/{goal_id}", json=marker(status="set_aside", focus_weeks=9))

    assert refusal(response) == (422, "A focus block lasts 6, 7 or 8 weeks")
    assert stored(engine) == before


# --- what came before ------------------------------------------------------------------------


def test_a_marker_goal_is_past_the_day_after_its_day_and_listed_with_the_events(
    api: TestClient, athlete: Athlete, engine: Engine, clock: Clock
) -> None:
    # A set-aside event of 16 May, then a marker goal of Sunday 6 December.
    event_id = post(api, an_event())["in_force"][0]["id"]
    assert api.put(f"{GOALS}/{event_id}", json=an_event(status="set_aside")).status_code == 200
    marker_id = post(api, marker(date="2026-12-06"))["in_force"][0]["id"]

    clock.now = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)
    body = api.get(GOALS).json()

    assert (body["in_force"], body["base"]["type"]) == ([], "base")
    # Latest day first: the event's 16 May 2027, then the marker goal's 6 December.
    assert [(one["id"], one["type"], one["state"]) for one in body["earlier"]] == [
        (event_id, "event", "set_aside"),
        (marker_id, "marker", "past"),
    ]
    # The event, set aside with its day to come and no goal in force, can be taken back.
    assert [one["can_take_back"] for one in body["earlier"]] == [True, False]
    assert body["earlier"][0] | NO_MARKER == body["earlier"][0]
    # Today Monday 7 December: next week begins on the 14th.
    assert body["test_days"] == [
        {"focus_weeks": 6, "date": "2027-01-24"},
        {"focus_weeks": 7, "date": "2027-01-31"},
        {"focus_weeks": 8, "date": "2027-02-07"},
    ]
    with Session(engine) as session:
        assert session.get_one(Goal, uuid.UUID(marker_id)).status == "active"


# --- several goals in force (step 17 of stage 3, part 1) ---------------------------------------


def _on(answer: dict[str, Any], day: str) -> str:
    """The id of the goal in force on `day` in an answer."""
    found: str = next(one["id"] for one in answer["in_force"] if one["date"] == day)
    return found


def test_every_goal_in_force_is_answered_earliest_day_first_and_none_is_earlier(
    api: TestClient, athlete: Athlete, engine: Engine, clock: Clock
) -> None:
    # Made in this order: an A event of 16 May 2027, a marker goal of 31 January
    # 2027, a B event of 7 March 2027, an event of 20 June 2027 then set aside,
    # and an event of 5 December 2026, past once today is Monday 7 December.
    may = _on(post(api, an_event()), "2027-05-16")
    january = _on(post(api, marker()), "2027-01-31")
    march = _on(
        post(api, an_event(name="Made-up Spring Classic", date="2027-03-07", priority="B")),
        "2027-03-07",
    )
    lake = an_event(name="Made-up Lake Ride", date="2027-06-20")
    june = _on(post(api, lake), "2027-06-20")
    put(api, june, lake | {"status": "set_aside"})
    december = _on(post(api, an_event(name="Made-up Winter Ride", date="2026-12-05")), "2026-12-05")
    clock.now = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)

    body = api.get(GOALS).json()

    # 31 January, 7 March, 16 May: by the day, not in the order they were made.
    assert [(one["id"], one["type"], one["state"]) for one in body["in_force"]] == [
        (january, "marker", "in_force"),
        (march, "event", "in_force"),
        (may, "event", "in_force"),
    ]
    assert body["base"] is None
    # The set-aside one and the past one, latest day first; no goal in force among them.
    assert [(one["id"], one["state"]) for one in body["earlier"]] == [
        (june, "set_aside"),
        (december, "past"),
    ]
    # No event in force is on 20 June: it may be taken back.
    assert body["earlier"][0]["can_take_back"] is True
    assert count(engine) == 5
    # A write answers the same model: the same marker goal again writes nothing.
    assert api.post(GOALS, json=marker()).json() == body
    assert count(engine) == 5
