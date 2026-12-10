"""The warning when the methodology chosen is not meant for the goal (spec 9.6; long distance,
stage 3, piece 6), on the two routes that answer it: `GET /methodologies` (and the choice's
answer, `PUT /methodologies/chosen`), which Settings' Methodology reads, and `GET /plan`.

Both ask `store.not_meant_for_goal` for the week Generate makes now. The application is
given the shipped Long distance file, meant for a half or a full distance triathlon, and the
shipped Polarized file, meant for anything. Generate runs on Wednesday 13 January 2027 and
makes the week of Monday the 18th; the goal is on Sunday 28 March 2027. Every row is made up.
"""

import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.db.models import Athlete, Goal
from app.main import create_app
from app.methodology.loader import INSTALLED_DIR, Installed, load_file
from app.planner.store import NOT_MEANT_FOR_GOAL
from tests.api.test_plan import (
    BRIEF,
    MONDAY,
    a_day_of_the_sports,
    a_ready_triathlete,
    generate,
    the_plan,
)
from tests.conftest import TEST_PASSWORD, make_settings

pytestmark = pytest.mark.db

METHODOLOGIES = "/api/v1/methodologies"
CHOSEN = "/api/v1/methodologies/chosen"
PLAN = "/api/v1/plan"

LONG_DISTANCE = "long_distance"
POLARIZED = "polarized_80_20"
NOW = datetime(2027, 1, 13, 15, 0, tzinfo=UTC)
GOAL_DAY = date(2027, 3, 28)

# The legs of the two named formats in `app.athlete.goals.FORMATS`, and made-up custom
# ones, for a row.
LEGS = {
    "olympic": {"swim_m": 1_500, "bike_m": 40_000, "run_m": 10_000},
    "half": {"swim_m": 1_900, "bike_m": 90_000, "run_m": 21_100},
    "full": {"swim_m": 3_800, "bike_m": 180_000, "run_m": 42_200},
    "custom": {"swim_m": 2_000, "bike_m": 60_000, "run_m": 15_000},
}


@pytest.fixture
def api(migrated_database: str) -> Iterator[TestClient]:
    app = create_app(make_settings(database_url=migrated_database))
    app.state.clock = lambda: NOW
    app.state.methodologies = Installed(
        [
            load_file(INSTALLED_DIR / "long_distance.yaml"),
            load_file(INSTALLED_DIR / "polarized_80_20.yaml"),
        ]
    )
    with TestClient(app) as client:
        assert client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
        yield client


@pytest.fixture
def athlete_id(engine: Engine) -> uuid.UUID:
    with Session(engine) as session, session.begin():
        athlete = Athlete(name="Test Athlete", intervals_athlete_id="i0001")
        session.add(athlete)
        session.flush()
        return athlete.id


def an_event(
    engine: Engine,
    athlete_id: uuid.UUID,
    discipline: str,
    format: str | None = None,
    priority: str = "A",
) -> None:
    sports = {
        "cycling": ["bike"],
        "running": ["run"],
        "swimming": ["swim"],
        "triathlon": ["bike", "run", "swim"],
    }[discipline]
    with Session(engine) as session, session.begin():
        session.add(
            Goal(
                athlete_id=athlete_id,
                type="event",
                name="A made-up race",
                discipline=discipline,
                sports=sports,
                event_date=GOAL_DAY,
                # A triathlon's distance is its legs added up.
                distance_m=sum(LEGS[format].values()) if format is not None else 40_000,
                priority=priority,
                light_days=3 if priority == "B" else None,
                status="active",
                format=format,
                **(LEGS[format] if format is not None else {}),
            )
        )


def a_marker_goal(engine: Engine, athlete_id: uuid.UUID) -> None:
    with Session(engine) as session, session.begin():
        session.add(
            Goal(
                athlete_id=athlete_id,
                type="marker",
                name="",
                sports=["bike"],
                marker="ftp",
                event_date=date(2027, 2, 28),
                focus_weeks=8,
                target_value=265.0,
                status="active",
            )
        )


def choose(api: TestClient, methodology_id: str) -> dict[str, Any]:
    response = api.put(CHOSEN, json={"id": methodology_id})
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def warnings(api: TestClient) -> tuple[object, object]:
    """The warning of `GET /methodologies` and of `GET /plan`, which never differ."""
    methodologies = api.get(METHODOLOGIES)
    plan = api.get(PLAN)
    assert methodologies.status_code == 200, methodologies.text
    assert plan.status_code == 200, plan.text
    return methodologies.json()["not_meant_for_goal"], plan.json()["not_meant_for_goal"]


def test_with_no_athlete_neither_route_warns(api: TestClient) -> None:
    assert warnings(api) == (None, None)


def test_with_no_methodology_chosen_neither_route_warns(
    api: TestClient, athlete_id: uuid.UUID
) -> None:
    assert warnings(api) == (None, None)


@pytest.mark.parametrize("format", ["half", "full"])
def test_a_triathlon_of_a_format_the_file_names_is_what_it_is_meant_for(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID, format: str
) -> None:
    an_event(engine, athlete_id, "triathlon", format)

    assert choose(api, LONG_DISTANCE)["not_meant_for_goal"] is None
    assert warnings(api) == (None, None)


@pytest.mark.parametrize(
    ("discipline", "format"),
    [
        ("triathlon", "olympic"),
        ("triathlon", "custom"),
        ("cycling", None),
        ("running", None),
    ],
)
def test_another_format_a_custom_triathlon_or_another_discipline_warns_on_both_routes(
    api: TestClient,
    engine: Engine,
    athlete_id: uuid.UUID,
    discipline: str,
    format: str | None,
) -> None:
    an_event(engine, athlete_id, discipline, format)

    assert choose(api, LONG_DISTANCE)["not_meant_for_goal"] == NOT_MEANT_FOR_GOAL
    assert warnings(api) == (NOT_MEANT_FOR_GOAL, NOT_MEANT_FOR_GOAL)


def test_no_goal_warns(api: TestClient, athlete_id: uuid.UUID) -> None:
    choose(api, LONG_DISTANCE)

    assert warnings(api) == (NOT_MEANT_FOR_GOAL, NOT_MEANT_FOR_GOAL)


def test_a_marker_goal_warns(api: TestClient, engine: Engine, athlete_id: uuid.UUID) -> None:
    a_marker_goal(engine, athlete_id)
    choose(api, LONG_DISTANCE)

    assert warnings(api) == (NOT_MEANT_FOR_GOAL, NOT_MEANT_FOR_GOAL)


def test_a_half_distance_b_event_is_not_the_plans_own_goal_and_warns(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    # The plan's own goal is its A event, the one its distance is read from.
    an_event(engine, athlete_id, "triathlon", "half", priority="B")
    choose(api, LONG_DISTANCE)

    assert warnings(api) == (NOT_MEANT_FOR_GOAL, NOT_MEANT_FOR_GOAL)


def test_a_file_meant_for_anything_never_warns(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    an_event(engine, athlete_id, "triathlon", "olympic")

    assert choose(api, POLARIZED)["not_meant_for_goal"] is None
    assert warnings(api) == (None, None)


def test_the_warning_follows_the_choice(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    an_event(engine, athlete_id, "cycling")

    assert choose(api, LONG_DISTANCE)["not_meant_for_goal"] == NOT_MEANT_FOR_GOAL
    assert choose(api, POLARIZED)["not_meant_for_goal"] is None
    assert warnings(api) == (None, None)


# --- what a plan was made for, and the brief's long sessions ----------------------------------


def a_triathlete_on_long_distance(engine: Engine, format: str | None) -> uuid.UUID:
    """The ready triathlete of `test_plan` on the Long distance file, with a series of the
    three sports to today and, unless `format` is None, a triathlon of that format as her A
    event on 28 March."""
    with Session(engine) as session, session.begin():
        athlete = a_ready_triathlete(session, methodology_id=LONG_DISTANCE)
        a_day_of_the_sports(
            session,
            athlete,
            date(2027, 1, 12),
            {"bike": (250.0, 34.0), "run": (130.0, 17.0), "swim": (70.0, 8.0)},
        )
        athlete_id = athlete.id
    if format is not None:
        an_event(engine, athlete_id, "triathlon", format)
    return athlete_id


@pytest.mark.parametrize("format", ["half", "full"])
def test_a_plan_made_for_a_distance_says_it_in_made_from(
    api: TestClient, engine: Engine, format: str
) -> None:
    a_triathlete_on_long_distance(engine, format)

    answer = generate(api)

    assert answer["not_meant_for_goal"] is None
    assert answer["plan"]["made_from"]["distance"] == format
    assert the_plan(api)["plan"]["made_from"]["distance"] == format


def test_a_plan_made_for_no_distance_says_none_and_warns(api: TestClient, engine: Engine) -> None:
    a_triathlete_on_long_distance(engine, "olympic")

    answer = generate(api)

    assert answer["not_meant_for_goal"] == NOT_MEANT_FOR_GOAL
    assert answer["plan"]["made_from"]["distance"] is None


def test_a_plan_that_reads_a_marker_goal_is_of_no_distance_and_warns(
    api: TestClient, engine: Engine
) -> None:
    # A marker goal is read only with no event in force, and a distance comes only from
    # the plan's own A event: a plan with a marker goal on Long distance reads the goal,
    # is made for no distance, takes the key templates with none, and is warned of
    # (merge of part 2 of step 16 into step 20 of stage 3).
    athlete_id = a_triathlete_on_long_distance(engine, None)
    a_marker_goal(engine, athlete_id)

    answer = generate(api)

    assert answer["not_meant_for_goal"] == NOT_MEANT_FOR_GOAL
    assert answer["plan"]["marker"] is not None
    assert answer["plan"]["marker"]["marker"] == "ftp"
    assert answer["plan"]["made_from"]["distance"] is None
    brief = api.get(BRIEF, params={"week_start": MONDAY.isoformat()})
    assert brief.status_code == 200, brief.text
    loaded = load_file(INSTALLED_DIR / "long_distance.yaml")
    of_no_distance = {
        one.id
        for one in loaded.phase(brief.json()["phase"]).key_sessions.templates
        if one.distance is None
    }
    assert {one["id"] for one in brief.json()["keys"]["templates"]} <= of_no_distance


def test_the_brief_says_which_key_templates_are_their_sports_long_session(
    api: TestClient, engine: Engine
) -> None:
    # The week of the 18th is in the peak of a plan towards a half on 28 March: the half's
    # key templates of the file, its two durability sessions marked long.
    a_triathlete_on_long_distance(engine, "half")

    response = api.get(BRIEF, params={"week_start": MONDAY.isoformat()})

    assert response.status_code == 200, response.text
    brief = response.json()
    assert brief["phase"] == "peak"
    assert [(one["id"], one["long"]) for one in brief["keys"]["templates"]] == [
        ("bike_half_durability", True),
        ("run_half_race_pace", False),
        ("swim_half_race_pace", False),
        ("bike_half_race_pace", False),
        ("run_half_durability", True),
    ]
