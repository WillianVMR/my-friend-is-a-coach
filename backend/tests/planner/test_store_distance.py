"""Generate, the plan's copy, its event changed and "Make again" read the plan's distance
(long distance, stage 3, piece 2), on the test database.

The reference cyclist of `tests.planner.test_store`, with an A event on Sunday 28 March
2027: a half distance triathlon, unless a test says otherwise. Generate runs on Wednesday
13 January 2027 and makes the week of Monday the 18th. The methodology installed is the
shipped Polarized file with a family of key templates for the half distance laid on
(`distances_laid`: right after each key template, a copy of it for the half distance,
its id given `half_` before it), under the id and the hash of the Polarized file, or the
shipped file itself. Every row is made up.
"""

import uuid
from datetime import date

import pytest
from sqlalchemy import Engine, update
from sqlalchemy.orm import Session

from app.api.plan import read_plan
from app.athlete.week import week_of
from app.db.models import Athlete, Goal, Plan, PlanningSetting
from app.editing.commands import RegenerateWeek
from app.editing.store import CommandsRefused, preview_change, read_week
from app.methodology.loader import INSTALLED_DIR, Installed, load_file
from app.planner.store import (
    NOT_MEANT_FOR_GOAL,
    distance_read,
    generated_week,
    not_meant_for_goal,
    session_values,
)
from app.planner.stored import distance_planned
from tests.planner.test_store import (
    EVENT_DAY,
    EVENT_NAME,
    HASH,
    INSTALLED,
    MONDAY,
    NOW,
    TODAY,
    a_ready_athlete,
    generated,
    reading,
)
from tests.strategies import (
    Shown,
    distances_laid,
    family_id,
    shipped_threshold_tests,
    shown_polarized,
)

pytestmark = pytest.mark.db

LAID = distances_laid(shown_polarized())
WITH_FAMILIES = Installed([LAID])
KEY_IDS = frozenset(
    one.id
    for name in ("base", "build", "peak", "taper")
    for one in shown_polarized().phase(name).key_sessions.templates
)
FAMILY_IDS = frozenset(family_id("half", one) for one in KEY_IDS)

# The file with families under another hash: not the plan's file as it was.
ANOTHER_HASH = Installed(
    [
        Shown(
            methodology=LAID.methodology,
            sha256=HASH,
            file_name=LAID.file_name,
            phases=LAID.phases,
        )
    ]
)

# The legs of the half distance in `app.athlete.goals.FORMATS`, made up for a row.
LEGS = {"swim_m": 1_900, "bike_m": 90_000, "run_m": 21_100}


def an_athlete_with(engine: Engine, discipline: str, format: str | None) -> uuid.UUID:
    """The reference cyclist, ready, with an A event of `discipline` and `format`."""
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        legs = LEGS if format is not None else {}
        session.add(
            Goal(
                athlete_id=athlete.id,
                type="event",
                name=EVENT_NAME,
                discipline=discipline,
                sports=["swim", "bike", "run"] if discipline == "triathlon" else ["bike"],
                event_date=EVENT_DAY,
                distance_m=113_000,
                priority="A",
                status="active",
                format=format,
                **legs,
            )
        )
        return athlete.id


def the_format(engine: Engine, athlete_id: uuid.UUID, format: str) -> None:
    with Session(engine) as session, session.begin():
        session.execute(update(Goal).where(Goal.athlete_id == athlete_id).values(format=format))


def test_generate_reads_the_format_of_a_triathlon_on_a_file_that_reads_a_distance(
    engine: Engine,
) -> None:
    athlete_id = an_athlete_with(engine, "triathlon", "half")

    found = reading(engine, athlete_id, installed=WITH_FAMILIES)

    assert found.inputs is not None, found.missing
    assert found.inputs.distance == "half"


@pytest.mark.parametrize(
    ("discipline", "format", "installed"),
    [
        ("triathlon", "half", INSTALLED),
        ("triathlon", "custom", WITH_FAMILIES),
        ("cycling", None, WITH_FAMILIES),
    ],
)
def test_generate_reads_no_distance_otherwise(
    engine: Engine, discipline: str, format: str | None, installed: Installed
) -> None:
    athlete_id = an_athlete_with(engine, discipline, format)

    found = reading(engine, athlete_id, installed=installed)

    assert found.inputs is not None, found.missing
    assert found.inputs.distance is None


@pytest.mark.parametrize("format", ["olympic", "full"])
def test_a_format_with_no_family_in_the_file_reads_and_stores_no_distance(
    engine: Engine, format: str
) -> None:
    # The file has a half family alone.
    athlete_id = an_athlete_with(engine, "triathlon", format)

    found = reading(engine, athlete_id, installed=WITH_FAMILIES)
    assert found.inputs is not None, found.missing
    assert found.inputs.distance is None
    plan_id = generated(engine, athlete_id, installed=WITH_FAMILIES)

    with Session(engine) as session:
        week = generated_week(session, session.get_one(Plan, plan_id))
        assert "distance" not in week.plan.parameters
        keys = [one for one in session_values(week.standing) if one.key]
        assert keys
        assert all(one.template_id in KEY_IDS for one in keys)


def test_a_change_between_two_formats_with_no_family_is_no_change(engine: Engine) -> None:
    athlete_id = an_athlete_with(engine, "triathlon", "olympic")
    generated(engine, athlete_id, installed=WITH_FAMILIES)

    the_format(engine, athlete_id, "sprint")

    assert event_changed_now(engine, athlete_id, WITH_FAMILIES) is False


def test_a_plan_of_a_distance_stores_it_and_plans_its_family_alone(engine: Engine) -> None:
    athlete_id = an_athlete_with(engine, "triathlon", "half")

    plan_id = generated(engine, athlete_id, installed=WITH_FAMILIES)

    with Session(engine) as session:
        week = generated_week(session, session.get_one(Plan, plan_id))
        assert distance_planned(week.plan.parameters) == "half"
        keys = [one for one in session_values(week.standing) if one.key]
        assert keys
        assert all(one.template_id in FAMILY_IDS for one in keys)


def test_the_same_generate_again_answers_the_plan_stored(engine: Engine) -> None:
    athlete_id = an_athlete_with(engine, "triathlon", "half")
    first = generated(engine, athlete_id, installed=WITH_FAMILIES)

    assert generated(engine, athlete_id, installed=WITH_FAMILIES) == first


def event_changed_now(engine: Engine, athlete_id: uuid.UUID, installed: Installed) -> bool:
    with Session(engine) as session:
        athlete = session.get_one(Athlete, athlete_id)
        plan = read_plan(session, athlete, installed, shipped_threshold_tests(), NOW).plan
        assert plan is not None
        return plan.made_from.event_changed


def test_the_event_changed_when_the_distance_read_now_is_not_the_plans(engine: Engine) -> None:
    athlete_id = an_athlete_with(engine, "triathlon", "half")
    generated(engine, athlete_id, installed=WITH_FAMILIES)
    assert event_changed_now(engine, athlete_id, WITH_FAMILIES) is False

    the_format(engine, athlete_id, "full")

    assert event_changed_now(engine, athlete_id, WITH_FAMILIES) is True
    # The plan's file not installed as it was: nothing is read now of the distance.
    assert event_changed_now(engine, athlete_id, ANOTHER_HASH) is False


def test_make_again_takes_the_distance_of_the_plan_as_made(engine: Engine) -> None:
    # Made again with the half family, the week is the week stored, which changes
    # nothing; with the templates of no distance it would hold others.
    athlete_id = an_athlete_with(engine, "triathlon", "half")
    generated(engine, athlete_id, installed=WITH_FAMILIES)
    # The event as it is now names another distance, which has no family: a plan read
    # now would take the templates with none.
    the_format(engine, athlete_id, "custom")

    with Session(engine) as session:
        athlete = session.get_one(Athlete, athlete_id)
        read = read_week(session, athlete, WITH_FAMILIES, shipped_threshold_tests(), NOW, MONDAY)
        assert read.editing.distance == "half"
        assert read.editing.rebuild is not None
        assert read.editing.rebuild.distance == "half"
        with pytest.raises(CommandsRefused) as refused:
            preview_change(
                session,
                athlete,
                WITH_FAMILIES,
                shipped_threshold_tests(),
                NOW,
                MONDAY,
                [RegenerateWeek()],
            )
    assert refused.value.refusal.case == "changes_nothing"


# --- two A events: the plan's distance and what its file is meant for follow the nearer --
# (step 17 of stage 3, part 1, the merge of main at f4f5cc4: one reader of the plan's own
# A event, `_own_event`, for `event_and_closed`, `distance_read` and `not_meant_for_goal`)

LONG_DISTANCE = load_file(INSTALLED_DIR / "long_distance.yaml")
WITH_LONG_DISTANCE = Installed([LONG_DISTANCE])
# Two Sundays after the week of the 18th: 28 February and 28 March 2027.
NEARER_DAY = date(2027, 2, 28)
LATER_DAY = EVENT_DAY

# The legs of the formats in `app.athlete.goals.FORMATS`, made up for a row.
FORMAT_LEGS = {
    "olympic": {"swim_m": 1_500, "bike_m": 40_000, "run_m": 10_000},
    "half": LEGS,
    "full": {"swim_m": 3_800, "bike_m": 180_000, "run_m": 42_200},
}


def a_triathlon(session: Session, athlete: Athlete, day: date, format: str) -> None:
    session.add(
        Goal(
            athlete_id=athlete.id,
            type="event",
            name=EVENT_NAME,
            discipline="triathlon",
            sports=["swim", "bike", "run"],
            event_date=day,
            # A triathlon's distance is its legs added up (`ck_goal_event`).
            distance_m=sum(FORMAT_LEGS[format].values()),
            priority="A",
            status="active",
            format=format,
            **FORMAT_LEGS[format],
        )
    )
    session.flush()


def two_a_events(
    engine: Engine, nearer: str, later: str, *, later_stored_first: bool = False
) -> uuid.UUID:
    """The reference cyclist, ready, the Long distance file chosen, with two A events, a
    triathlon of `nearer` on 28 February 2027 and one of `later` on 28 March 2027, the
    nearer stored first unless `later_stored_first`."""
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        session.execute(
            update(PlanningSetting)
            .where(PlanningSetting.athlete_id == athlete.id)
            .values(methodology_id=LONG_DISTANCE.methodology.id)
        )
        stored = [(NEARER_DAY, nearer), (LATER_DAY, later)]
        for day, format in reversed(stored) if later_stored_first else stored:
            a_triathlon(session, athlete, day, format)
        return athlete.id


def distance_now(engine: Engine, athlete_id: uuid.UUID) -> str | None:
    with Session(engine) as session:
        return distance_read(session, athlete_id, TODAY, week_of(MONDAY), LONG_DISTANCE)


def meant_for_now(engine: Engine, athlete_id: uuid.UUID) -> str | None:
    with Session(engine) as session:
        athlete = session.get_one(Athlete, athlete_id)
        return not_meant_for_goal(session, athlete, WITH_LONG_DISTANCE, NOW)


def test_the_long_distance_file_carries_the_half_and_the_full() -> None:
    assert LONG_DISTANCE.distances() == frozenset({"half", "full"})


@pytest.mark.parametrize("later_stored_first", [False, True])
@pytest.mark.parametrize(("nearer", "later"), [("half", "full"), ("full", "half")])
def test_of_two_a_events_the_plans_distance_is_the_nearer_ones(
    engine: Engine, nearer: str, later: str, later_stored_first: bool
) -> None:
    # Read by its day, whichever was stored first.
    athlete_id = two_a_events(engine, nearer, later, later_stored_first=later_stored_first)

    assert distance_now(engine, athlete_id) == nearer
    found = reading(engine, athlete_id, installed=WITH_LONG_DISTANCE)
    assert found.inputs is not None, found.missing
    assert found.inputs.distance == nearer
    assert found.inputs.event is not None
    assert found.inputs.event.day == NEARER_DAY


def test_a_nearer_a_event_the_file_is_not_meant_for_warns_whatever_the_later_one(
    engine: Engine,
) -> None:
    athlete_id = two_a_events(engine, "olympic", "half", later_stored_first=True)

    assert meant_for_now(engine, athlete_id) == NOT_MEANT_FOR_GOAL
    assert distance_now(engine, athlete_id) is None


def test_a_nearer_a_event_the_file_is_meant_for_does_not_warn_whatever_the_later_one(
    engine: Engine,
) -> None:
    athlete_id = two_a_events(engine, "half", "olympic", later_stored_first=True)

    assert meant_for_now(engine, athlete_id) is None
    assert distance_now(engine, athlete_id) == "half"
