"""A week made and not stored, shown as a stored week is shown (`made_week`; step C3 of the coach).

The coach's draft shows the week `make_plan` built before anything is stored.
`made_week` answers it with the fields of `planned_week` but a session's id
and the week's day it was made, whether it was edited and its warnings, which
only a stored week has. Each test drafts a week, then generates it with the
same brief at the same moment and holds the two equal, field by field. Every
row here is made up, as in `tests.planner.test_store`, whose athletes and
helpers it uses.
"""

import uuid
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.api.plan import (
    MadeWeek,
    PlannedWeek,
    WeekEvent,
    made_week,
    planned_week,
    read_brief_options,
)
from app.api.planned import MadeSession, PlanSession
from app.db.models import Athlete, Goal, Plan, PlanningSetting
from app.planner.benchmarks import LEFT_OUT, REASON
from app.planner.brief import KeyChoice, WeekBrief
from app.planner.plan import BriefBy, MadePlan
from app.planner.store import draft_week, generated_week
from tests.planner.benchmark_plans import with_a_series
from tests.planner.test_store import (
    INSTALLED,
    JAN_4,
    NOW,
    TODAY,
    WHY,
    a_day,
    a_ready_athlete,
    a_ready_triathlete,
    generated,
)
from tests.planner.test_store_goal import a_marker_goal
from tests.strategies import shipped_threshold_tests

pytestmark = pytest.mark.db

# What a stored week has that a week made does not.
STORED_ONLY = {"made_on", "edited", "warnings"}


def a_cyclist(engine: Engine) -> uuid.UUID:
    with Session(engine) as session, session.begin():
        return a_ready_athlete(session).id


def a_triathlete(engine: Engine) -> uuid.UUID:
    """The reference triathlete with a series of the three sports to today, as in
    `tests.planner.test_store`, and a brick day on Saturday, a ride then a run."""
    with Session(engine) as session, session.begin():
        athlete = a_ready_triathlete(session)
        for monday in (date(2026, 12, 21), date(2026, 12, 28), JAN_4):
            a_day(session, athlete, monday + timedelta(days=1), 250.0, sport="bike")
            a_day(session, athlete, monday + timedelta(days=2), 130.0, sport="run")
            a_day(session, athlete, monday + timedelta(days=3), 70.0, sport="swim")
        a_day(session, athlete, date(2027, 1, 12), 250.0, sport="bike")
        a_day(session, athlete, TODAY, 130.0, fitness=17.0, sport="run")
        a_day(session, athlete, TODAY, 0.0, fitness=35.0, sport="bike")
        a_day(session, athlete, TODAY, 0.0, fitness=8.0, sport="swim")
        setting = session.scalars(
            select(PlanningSetting).where(PlanningSetting.athlete_id == athlete.id)
        ).one()
        setting.bricks = {"sat": "bike_run"}
        return athlete.id


def a_cyclist_in_a_block(engine: Engine) -> uuid.UUID:
    """The cyclist with an FTP goal of a block of 8 weeks whose day, Wednesday 24 February,
    names the week of the 22nd: the week of the 18th is in its block (step 16 of stage 3,
    part 2)."""
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        a_marker_goal(session, athlete.id, date(2027, 2, 24))
        return athlete.id


def a_cyclist_in_the_test_week(engine: Engine) -> uuid.UUID:
    """The cyclist with an FTP goal whose day, Wednesday 20 January, names the week of the
    18th, the week Generate makes, as its test week."""
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        a_marker_goal(session, athlete.id, date(2027, 1, 20))
        return athlete.id


def with_a_series_and_no_room(engine: Engine) -> uuid.UUID:
    """The cyclist with her benchmark series running, in a recovery week whose windows have
    no room for the ride (step B4, part 2)."""
    return with_a_series(engine, room=False)


def made_and_stored(
    engine: Engine,
    athlete_id: uuid.UUID,
    brief: WeekBrief | None,
    why: str | None,
    by: BriefBy,
) -> tuple[MadeWeek, PlannedWeek]:
    """The week drafted now with `brief`, as `made_week` shows it, and the same week once
    `generate` stored it, as `planned_week` shows it."""
    with Session(engine) as session:
        athlete = session.get_one(Athlete, athlete_id)
        draft = draft_week(
            session, athlete, INSTALLED, shipped_threshold_tests(), NOW, brief=brief, why=why, by=by
        )
    assert isinstance(draft.made, MadePlan), draft.made
    made = made_week(draft.made, INSTALLED, shipped_threshold_tests())
    plan_id = generated(engine, athlete_id, brief=brief, why=why, by=by)
    with Session(engine) as session:
        stored = planned_week(generated_week(session, session.get_one(Plan, plan_id)), INSTALLED)
    return made, stored


def shared(stored: PlannedWeek) -> dict[str, Any]:
    """The stored week's fields that a week made has too: all but `STORED_ONLY`, and each
    session's but its id."""
    found = stored.model_dump(exclude=STORED_ONLY)
    found["sessions"] = [
        {key: value for key, value in one.items() if key != "id"} for one in found["sessions"]
    ]
    return found


# A brief of the cyclist's week that sets every part a plan of the bike alone takes.
CYCLIST_BRIEF = WeekBrief(
    load=150.0,
    split={"bike": 100},
    bricks=(),
    days={"sat": ("bike",)},
    keys=(KeyChoice("bike_long_intervals"),),
    long={"bike": 10_800},
)
# A brief of the triathlete's week that sets every part, a brick on Saturday among them.
TRIATHLON_BRIEF = WeekBrief(
    load=400.0,
    split={"bike": 60, "run": 25, "swim": 15},
    bricks=(("sat", "bike_run"),),
    days={"sun": ("bike", "run")},
    keys=(KeyChoice("run_long_intervals"),),
    long={"run": 4_800},
)

CASES: dict[str, tuple[Callable[[Engine], uuid.UUID], WeekBrief | None, str | None, BriefBy]] = {
    "a bike plan with no brief": (a_cyclist, None, None, "athlete"),
    "a bike plan with every part set, by the coach": (a_cyclist, CYCLIST_BRIEF, WHY, "coach"),
    "a triathlon plan with no brief": (a_triathlete, None, None, "athlete"),
    "a triathlon plan with every part set and a brick": (
        a_triathlete,
        TRIATHLON_BRIEF,
        WHY,
        "athlete",
    ),
    "a bike plan in a marker goal's block": (a_cyclist_in_a_block, None, None, "athlete"),
    "a bike plan in a marker goal's test week": (
        a_cyclist_in_the_test_week,
        None,
        None,
        "athlete",
    ),
    # Step B4, part 2: a recovery week asked for the benchmark ride, with room and without.
    "a bike plan's recovery week with the benchmark ride": (with_a_series, None, None, "athlete"),
    "a bike plan's recovery week with no room for the benchmark ride": (
        with_a_series_and_no_room,
        None,
        None,
        "athlete",
    ),
}


def test_a_week_made_says_the_benchmark_ride_left_out_as_the_stored_week_does(
    engine: Engine,
) -> None:
    made, stored = made_and_stored(engine, with_a_series_and_no_room(engine), None, None, "athlete")

    assert (made.benchmark_left_out, stored.benchmark_left_out) == (LEFT_OUT, LEFT_OUT)
    assert not [one for one in made.sessions if one.title == "Benchmark ride"]


def test_a_week_made_with_the_benchmark_ride_holds_it_and_says_nothing_left_out(
    engine: Engine,
) -> None:
    made, stored = made_and_stored(engine, with_a_series(engine), None, None, "athlete")

    assert (made.benchmark_left_out, stored.benchmark_left_out) == (None, None)
    (ride,) = [one for one in made.sessions if one.title == "Benchmark ride"]
    assert (ride.day, ride.start, ride.key) == (date(2027, 1, 24), "07:00", False)
    # A week made says the ride's own reason, as the stored week does, its case still
    # `fill`, and no other session of either says it (follow-up to step B4).
    (kept,) = [one for one in stored.sessions if one.title == "Benchmark ride"]
    assert (ride.reason.case, ride.reason.sentence) == ("fill", REASON)
    assert kept.reason == ride.reason
    for sessions in (made.sessions, stored.sessions):
        assert [one.reason.sentence for one in sessions].count(REASON) == 1


def test_a_week_made_in_a_test_week_says_its_focus_and_its_test_as_stored(
    engine: Engine,
) -> None:
    made, stored = made_and_stored(
        engine, a_cyclist_in_the_test_week(engine), None, None, "athlete"
    )

    assert (made.focus, stored.focus) == ("bike", "bike")
    assert made.test is not None
    assert made.test.model_dump() == {"marker": "ftp", "planned": True, "sentence": None}
    assert made.test == stored.test
    (test,) = [one for one in made.sessions if one.key]
    assert test.title == "FTP test, 20 minutes"


@pytest.mark.parametrize("case", list(CASES))
def test_a_week_made_is_the_week_stored_field_by_field(engine: Engine, case: str) -> None:
    setup, brief, why, by = CASES[case]
    athlete_id = setup(engine)

    made, stored = made_and_stored(engine, athlete_id, brief, why, by)

    assert made.model_dump() == shared(stored)
    assert made.sessions
    if brief is None:
        assert made.brief is None
    else:
        assert made.brief is not None
        assert (made.brief.by, made.brief.why) == (by, why)


def test_the_triathlon_week_made_holds_its_brick_and_names_its_key_session(
    engine: Engine,
) -> None:
    made, _ = made_and_stored(engine, a_triathlete(engine), TRIATHLON_BRIEF, WHY, "athlete")

    assert [one.brick.kind for one in made.sessions if one.brick is not None] == [
        "bike_run",
        "bike_run",
    ]
    assert made.left_out == []
    assert made.brief is not None
    assert made.brief.keys is not None
    assert [one.name for one in made.brief.keys] == ["Long run intervals"]


def test_a_week_made_has_the_stored_weeks_fields_but_what_only_storing_gives() -> None:
    assert set(MadeWeek.model_fields) == set(PlannedWeek.model_fields) - STORED_ONLY
    assert set(MadeSession.model_fields) == set(PlanSession.model_fields) - {"id"}


# The triathlete's own split, a standing preference on Settings (events, stage 3): on the
# split's steps of 5, each at least 10, adding up to 100, and not the default 50, 30, 20.
OWN_SPLIT = {"bike": 40, "run": 40, "swim": 20}
# A brief of the triathlete's week that sets no split.
NO_SPLIT_BRIEF = WeekBrief(load=400.0, keys=(KeyChoice("run_long_intervals"),))
# A brief of the triathlete's week whose split is neither the own split nor the default.
SPLIT_BRIEF = WeekBrief(split={"bike": 60, "run": 25, "swim": 15})


def with_own_split(engine: Engine, athlete_id: uuid.UUID, split: dict[str, int] | None) -> None:
    with Session(engine) as session, session.begin():
        setting = session.scalars(
            select(PlanningSetting).where(PlanningSetting.athlete_id == athlete_id)
        ).one()
        setting.split = split


def drafted(engine: Engine, athlete_id: uuid.UUID, brief: WeekBrief | None) -> MadeWeek:
    """The week drafted now with `brief`, filled by the coach, as `made_week` shows it."""
    with Session(engine) as session:
        athlete = session.get_one(Athlete, athlete_id)
        why = None if brief is None else WHY
        draft = draft_week(
            session,
            athlete,
            INSTALLED,
            shipped_threshold_tests(),
            NOW,
            brief=brief,
            why=why,
            by="coach",
        )
    assert isinstance(draft.made, MadePlan), draft.made
    return made_week(draft.made, INSTALLED, shipped_threshold_tests())


def built(week: MadeWeek) -> dict[str, Any]:
    """What a week holds, whose split it was made with aside."""
    return week.model_dump(include={"target_load", "load", "seconds", "by_sport", "sessions"})


@pytest.mark.parametrize("brief", [None, NO_SPLIT_BRIEF], ids=["no brief", "a brief with no split"])
def test_with_the_athletes_own_split_a_draft_with_no_split_is_the_week_generate_stores(
    engine: Engine, brief: WeekBrief | None
) -> None:
    athlete_id = a_triathlete(engine)
    without = drafted(engine, athlete_id, brief)
    with_own_split(engine, athlete_id, OWN_SPLIT)
    why = None if brief is None else WHY

    made, stored = made_and_stored(engine, athlete_id, brief, why, "coach")

    # Same sessions, same sums by sport: the draft is the week Generate stored.
    assert made.model_dump() == shared(stored)
    own = [{"sport": "bike", "percent": 40}, {"sport": "run", "percent": 40}]
    own.append({"sport": "swim", "percent": 20})
    assert [one.model_dump() for one in made.own_split or []] == own
    # The own split is what the week was built with: the default builds another week.
    assert without.own_split is None
    assert made.by_sport != without.by_sport


def test_a_brief_that_sets_a_split_wins_over_the_athletes_own_split_in_a_draft_and_in_generate(
    engine: Engine,
) -> None:
    athlete_id = a_triathlete(engine)
    without = drafted(engine, athlete_id, SPLIT_BRIEF)
    with_own_split(engine, athlete_id, OWN_SPLIT)

    made, stored = made_and_stored(engine, athlete_id, SPLIT_BRIEF, WHY, "coach")

    assert made.model_dump() == shared(stored)
    # The brief's split builds the same week whether or not the athlete has a split of
    # their own: the own split is read, and the brief's wins.
    assert made.own_split is not None
    assert built(made) == built(without)


# --- a draft beside a C event (step 15 of stage 3, part 2) -----------------------------------

# Wednesday 20 January 2027, in the week the draft makes, Monday the 18th to Sunday the 24th.
C_EVENT_DAY = date(2027, 1, 20)


def a_c_event(engine: Engine, athlete_id: uuid.UUID, day: date) -> None:
    """A made-up cycling C event on `day`, stored by hand."""
    with Session(engine) as session, session.begin():
        session.add(
            Goal(
                athlete_id=athlete_id,
                type="event",
                name="A made-up smaller race",
                discipline="cycling",
                sports=["bike"],
                event_date=day,
                distance_m=60_000,
                priority="C",
                status="active",
            )
        )


def keys_offered(engine: Engine, athlete_id: uuid.UUID) -> tuple[int, int]:
    """The least and the most key sessions the coach's options offer for the week."""
    with Session(engine) as session:
        found = read_brief_options(
            session, session.get_one(Athlete, athlete_id), INSTALLED, shipped_threshold_tests(), NOW
        )
    return found.keys.least, found.keys.most


def test_a_draft_beside_a_c_event_holds_nothing_on_its_day_and_says_it(engine: Engine) -> None:
    athlete_id = a_triathlete(engine)
    plain = keys_offered(engine, athlete_id)
    a_c_event(engine, athlete_id, C_EVENT_DAY)

    made, stored = made_and_stored(engine, athlete_id, None, None, "athlete")

    # The draft is the week Generate stores, its events and bricks' sentences included.
    assert made.model_dump() == shared(stored)
    assert made.sessions
    assert all(one.day != C_EVENT_DAY for one in made.sessions)
    assert made.events == [WeekEvent(day=C_EVENT_DAY, priority="C", in_week=True, light_days=[])]
    # One to two key sessions a week; the C event stands for one of them.
    assert plain == (1, 2)
    assert keys_offered(engine, athlete_id) == (0, 1)
    assert sum(1 for one in made.sessions if one.key) <= 1
