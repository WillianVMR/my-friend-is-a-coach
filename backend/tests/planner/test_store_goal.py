"""What Generate reads of a marker goal, stores and reads back (step 16 of stage 3, part 2):
`goal_read`, the plan's phases with their focus, the copy's `"marker"`, the week after the
test week, and a test left out.

The athlete is the made-up reference cyclist of `tests.planner.test_store`, on the Polarized
file (a cycle of 3 build weeks and 1 recovery week), in São Paulo. On Wednesday 13 January
2027 (`NOW`) Generate makes the week of Monday 18 January. Every row is made up.
"""

import uuid
from datetime import UTC, date, datetime, time, timedelta

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.athlete import goals
from app.athlete.week import week_of
from app.db.models import Athlete, Goal, Plan, PlanPhase
from app.db.models import PlannedSession as PlannedSessionRow
from app.methodology.loader import INSTALLED_DIR, Installed, load_file
from app.planner import sessions, store
from app.planner.doubles import double_days
from app.planner.model import MarkerGoalRead
from app.planner.plan import Before
from app.planner.store import (
    generated_week,
    goal_read,
    levels_last_planned,
    week_before,
)
from tests.planner.test_store import (
    INSTALLED,
    MONDAY,
    NEXT_MONDAY,
    NOW,
    THIS_MONDAY,
    TODAY,
    a_ready_athlete,
    a_stored_week,
    an_event,
    generated,
    inputs_of,
    ride,
    synced,
)
from tests.strategies import shipped_threshold_tests
from tests.validation.weeks import PACES

pytestmark = pytest.mark.db

TESTS = shipped_threshold_tests()
FTP_TEST = TESTS.by_marker["ftp"]

# Wednesday 20 January, after a sync that day: Generate makes the week of the 25th.
A_WEEK_LATER = NOW + timedelta(days=7)


def a_marker_goal(
    session: Session,
    athlete_id: uuid.UUID,
    day: date,
    *,
    marker: str = "ftp",
    focus_weeks: int = 8,
    status: str = "active",
) -> uuid.UUID:
    sport = {"ftp": "bike", "threshold_pace": "run", "css": "swim"}[marker]
    goal = Goal(
        athlete_id=athlete_id,
        type="marker",
        name="",
        sports=[sport],
        marker=marker,
        event_date=day,
        focus_weeks=focus_weeks,
        status=status,
    )
    session.add(goal)
    session.flush()
    return goal.id


def read_now(
    engine: Engine, athlete_id: uuid.UUID, week_start: date = MONDAY, today: date = TODAY
) -> tuple[MarkerGoalRead, str] | None:
    """What `goal_read` reads for a plan of the bike from `week_start`: the goal and its
    test's id."""
    with Session(engine) as session:
        found = goal_read(session, athlete_id, today, week_of(week_start), ("bike",), TESTS)
    return None if found is None else (found[0], found[1].id)


@pytest.fixture
def cyclist(engine: Engine) -> uuid.UUID:
    with Session(engine) as session, session.begin():
        return a_ready_athlete(session).id


def add_goal(engine: Engine, athlete_id: uuid.UUID, day: date, **given: object) -> uuid.UUID:
    with Session(engine) as session, session.begin():
        return a_marker_goal(session, athlete_id, day, **given)  # type: ignore[arg-type]


# --- goal_read ----------------------------------------------------------------------------


def test_with_no_marker_goal_none_is_read(engine: Engine, cyclist: uuid.UUID) -> None:
    assert read_now(engine, cyclist) is None


def test_a_marker_goal_in_force_of_a_planned_sport_is_read_with_its_test(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    add_goal(engine, cyclist, date(2027, 2, 24))

    assert read_now(engine, cyclist) == (
        MarkerGoalRead("ftp", "bike", date(2027, 2, 24), 8),
        FTP_TEST.id,
    )


def test_a_goal_of_a_sport_not_planned_is_not_read(engine: Engine, cyclist: uuid.UUID) -> None:
    add_goal(engine, cyclist, date(2027, 2, 24), marker="css")
    assert read_now(engine, cyclist) is None


def test_a_goal_set_aside_is_not_read(engine: Engine, cyclist: uuid.UUID) -> None:
    add_goal(engine, cyclist, date(2027, 2, 24), status="set_aside")
    assert read_now(engine, cyclist) is None


def test_with_an_a_event_ahead_a_marker_goal_before_it_is_read(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    # Both in force: the A event of 28 March is the plan's. Before part 2 of step 17 no
    # marker goal was read beside it; now one whose test week, that of 22 February, is
    # not after the event's week, that of 22 March, is (ruling 1).
    with Session(engine) as session, session.begin():
        athlete = session.get_one(Athlete, cyclist)
        an_event(session, athlete, date(2027, 3, 28))
        a_marker_goal(session, cyclist, date(2027, 2, 24))

    assert read_now(engine, cyclist) == (
        MarkerGoalRead("ftp", "bike", date(2027, 2, 24), 8),
        FTP_TEST.id,
    )


def test_a_marker_goal_whose_test_week_is_the_a_events_week_is_read(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    with Session(engine) as session, session.begin():
        an_event(session, session.get_one(Athlete, cyclist), date(2027, 3, 28))
        a_marker_goal(session, cyclist, date(2027, 3, 22))

    found = read_now(engine, cyclist)
    assert found is not None
    assert found[0].day == date(2027, 3, 22)


def test_a_marker_goal_whose_test_week_is_after_the_a_events_week_waits_for_it(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    # Its test week is that of 29 March, the week after the event's (the athlete's pick 1).
    with Session(engine) as session, session.begin():
        an_event(session, session.get_one(Athlete, cyclist), date(2027, 3, 28))
        a_marker_goal(session, cyclist, date(2027, 3, 29))

    assert read_now(engine, cyclist) is None


def test_beside_an_a_event_a_goal_after_it_is_no_candidate_and_one_before_it_is_read(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    # The goal of 5 April would wait for the event; the one of 10 March, stored first and
    # the only candidate, is read whatever the order stored.
    with Session(engine) as session, session.begin():
        an_event(session, session.get_one(Athlete, cyclist), date(2027, 3, 28))
        a_marker_goal(session, cyclist, date(2027, 3, 10))
        a_marker_goal(session, cyclist, date(2027, 4, 5))

    found = read_now(engine, cyclist)
    assert found is not None
    assert found[0].day == date(2027, 3, 10)


def test_beside_an_a_event_of_two_goals_with_one_test_week_the_newest_stored_is_read(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    # Both in the week of 22 February, before the event's: the tie goes to the newest stored.
    with Session(engine) as session, session.begin():
        an_event(session, session.get_one(Athlete, cyclist), date(2027, 3, 28))
    add_goal(engine, cyclist, date(2027, 2, 28), focus_weeks=7)
    add_goal(engine, cyclist, date(2027, 2, 22), focus_weeks=6)

    assert read_now(engine, cyclist) == (
        MarkerGoalRead("ftp", "bike", date(2027, 2, 22), 6),
        FTP_TEST.id,
    )


@pytest.mark.parametrize("priority", ["B", "C"])
def test_with_a_b_or_c_event_in_force_the_marker_goal_is_read(
    engine: Engine, cyclist: uuid.UUID, priority: str
) -> None:
    # A B or a C event does not stop it (ruling 6), wherever its day: here in the goal's
    # block, on Sunday 7 February.
    with Session(engine) as session, session.begin():
        athlete = session.get_one(Athlete, cyclist)
        an_event(session, athlete, date(2027, 2, 7), priority)
        a_marker_goal(session, cyclist, date(2027, 2, 24))

    assert read_now(engine, cyclist) == (
        MarkerGoalRead("ftp", "bike", date(2027, 2, 24), 8),
        FTP_TEST.id,
    )


def test_an_a_event_before_the_weeks_monday_does_not_stop_the_marker_goal(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    # An A event on Sunday 17 January, the day before the week of the 18th: no plan from
    # that week aims at it, so the goal is read.
    with Session(engine) as session, session.begin():
        athlete = session.get_one(Athlete, cyclist)
        an_event(session, athlete, date(2027, 1, 17))
        a_marker_goal(session, cyclist, date(2027, 2, 24))

    found = read_now(engine, cyclist)
    assert found is not None
    assert found[0].day == date(2027, 2, 24)


def test_an_a_event_set_aside_does_not_stop_the_marker_goal(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    with Session(engine) as session, session.begin():
        athlete = session.get_one(Athlete, cyclist)
        an_event(session, athlete, date(2027, 3, 28))
        session.scalars(select(Goal).where(Goal.type == "event")).one().status = "set_aside"
        a_marker_goal(session, cyclist, date(2027, 2, 24))

    assert read_now(engine, cyclist) is not None


def test_a_goal_whose_day_passed_is_read_for_its_own_test_week(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    # Its day, Monday the 18th, has passed on Wednesday the 20th; its test week is the week
    # of the 18th, still read for that week, and not for the week after.
    add_goal(engine, cyclist, MONDAY, focus_weeks=6)
    later = date(2027, 1, 20)

    assert read_now(engine, cyclist, MONDAY, later) == (
        MarkerGoalRead("ftp", "bike", MONDAY, 6),
        FTP_TEST.id,
    )
    assert read_now(engine, cyclist, NEXT_MONDAY, later) is None


def test_of_two_goals_read_the_earliest_test_week_is_the_one(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    # Two goals of the bike read for the week of the 18th, their test weeks those of 1
    # March and of 8 February, and an earlier one set aside, which is not read: the test
    # week of 8 February is the earliest read.
    add_goal(engine, cyclist, date(2027, 3, 3))
    add_goal(engine, cyclist, date(2027, 2, 10), focus_weeks=6)
    add_goal(engine, cyclist, date(2027, 1, 27), status="set_aside")

    found = read_now(engine, cyclist)
    assert found is not None
    assert found[0].day == date(2027, 2, 10)


def test_of_two_goals_in_force_with_one_test_week_the_newest_stored_is_read(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    # Both in the week of 22 February, both in force (step 17 of stage 3, part 1: several
    # goals may be). The tie goes to the newest stored, of Sunday the 28th, stored second
    # (ruling 6); before step 17 it went to "the goal in force", the one of Monday the
    # 22nd. Stored the other way round, the one of the 22nd is read.
    add_goal(engine, cyclist, date(2027, 2, 22), focus_weeks=6)
    add_goal(engine, cyclist, date(2027, 2, 28), focus_weeks=7)
    with Session(engine) as session:
        assert len(goals.all_in_force(goals.goals(session, cyclist), TODAY)) == 2

    assert read_now(engine, cyclist) == (
        MarkerGoalRead("ftp", "bike", date(2027, 2, 28), 7),
        FTP_TEST.id,
    )


def test_of_two_goals_in_force_with_one_test_week_stored_the_other_way_the_newest_is_read(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    add_goal(engine, cyclist, date(2027, 2, 28), focus_weeks=7)
    add_goal(engine, cyclist, date(2027, 2, 22), focus_weeks=6)

    assert read_now(engine, cyclist) == (
        MarkerGoalRead("ftp", "bike", date(2027, 2, 22), 6),
        FTP_TEST.id,
    )


def test_of_two_goals_with_one_test_week_none_in_force_the_newest_is_read(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    # Both in the week of the 11th, today's, on Monday the 11th and Tuesday the 12th: past
    # on Wednesday the 13th, so neither is in force, and both are read for that week. The
    # newest stored, of the 12th, is read.
    add_goal(engine, cyclist, date(2027, 1, 11), focus_weeks=6)
    add_goal(engine, cyclist, date(2027, 1, 12), focus_weeks=7)

    found = read_now(engine, cyclist, THIS_MONDAY)
    assert found is not None
    assert found[0] == MarkerGoalRead("ftp", "bike", date(2027, 1, 12), 7)


# --- Generate with a goal -------------------------------------------------------------------


def phases_of(engine: Engine, plan_id: uuid.UUID) -> list[tuple[str, date, date, str | None]]:
    with Session(engine) as session:
        return [
            (one.name, one.first_day, one.last_day, one.focus)
            for one in session.scalars(
                select(PlanPhase).where(PlanPhase.plan_id == plan_id).order_by(PlanPhase.first_day)
            )
        ]


def copy_of(engine: Engine, plan_id: uuid.UUID) -> dict[str, object]:
    with Session(engine) as session:
        copy: dict[str, object] = session.get_one(Plan, plan_id).parameters
        return copy


def test_generate_stores_the_focus_on_the_phase_and_the_goal_in_the_copy(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    # The test week is the week of 22 February, five weeks after the 18th; the block of 8
    # weeks began on 4 January, so one base phase with the bike's focus from the 18th to
    # Sunday 28 February. The week of the 18th takes the place 4 - 1 - 5 = -2, 2 modulo 4.
    add_goal(engine, cyclist, date(2027, 2, 24))

    plan_id = generated(engine, cyclist)

    assert phases_of(engine, plan_id) == [("base", MONDAY, date(2027, 2, 28), "bike")]
    copy = copy_of(engine, plan_id)
    assert copy["marker"] == {
        "marker": "ftp",
        "day": "2027-02-24",
        "focus_weeks": 8,
        "test": FTP_TEST.id,
        "tests_sha256": TESTS.sha256,
        "place": 2,
    }
    assert copy["first_position"] == 0


def test_the_test_week_holds_the_test_titled_with_its_name(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    add_goal(engine, cyclist, date(2027, 1, 20), focus_weeks=6)

    plan_id = generated(engine, cyclist)

    with Session(engine) as session:
        generated_one = generated_week(session, session.get_one(Plan, plan_id))
        keys = [(one.template_id, one.title) for one in generated_one.rows if one.is_key]
        assert generated_one.week.kind == "recovery"
        assert keys == [(FTP_TEST.id, FTP_TEST.name)]
        assert not store.test_left_out_of(generated_one, INSTALLED)


def test_the_week_after_the_test_week_is_a_base_going_on_from_place_zero(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    # The test week, the 18th, takes the last place, 3; the week of the 25th reads no goal
    # and goes on from it: (3 + 1) modulo 4 = 0, a build week, with no focus.
    add_goal(engine, cyclist, date(2027, 1, 20), focus_weeks=6)
    test_plan = generated(engine, cyclist)
    with Session(engine) as session, session.begin():
        synced(session, session.get_one(Athlete, cyclist), A_WEEK_LATER)

    inputs = inputs_of(engine, cyclist, A_WEEK_LATER)
    assert inputs.goal is None
    assert inputs.before is not None
    assert inputs.before.position == 3
    after = generated(engine, cyclist, A_WEEK_LATER, week_start=NEXT_MONDAY)

    copy = copy_of(engine, after)
    assert "marker" not in copy
    assert copy["first_position"] == 0
    assert all(focus is None for *_, focus in phases_of(engine, after))
    with Session(engine) as session:
        week = generated_week(session, session.get_one(Plan, after))
        assert week.week.kind == "build"
        # The test of the week before has no level: the levels read nothing of it.
        assert (
            levels_last_planned(
                session, cyclist, week_of(NEXT_MONDAY), INSTALLED["polarized_80_20"]
            )
            == {}
        )
    assert test_plan != after


def test_a_goal_of_a_sport_not_practiced_changes_nothing(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    base = inputs_of(engine, cyclist)
    add_goal(engine, cyclist, date(2027, 2, 24), marker="css")

    assert inputs_of(engine, cyclist) == base
    plan_id = generated(engine, cyclist)
    assert "marker" not in copy_of(engine, plan_id)
    assert all(focus is None for *_, focus in phases_of(engine, plan_id))


def test_a_goal_set_aside_changes_nothing(engine: Engine, cyclist: uuid.UUID) -> None:
    base = inputs_of(engine, cyclist)
    add_goal(engine, cyclist, date(2027, 2, 24), status="set_aside")

    assert inputs_of(engine, cyclist) == base


def test_the_same_generate_twice_stores_one_plan(engine: Engine, cyclist: uuid.UUID) -> None:
    add_goal(engine, cyclist, date(2027, 2, 24))

    first = generated(engine, cyclist)
    again = generated(engine, cyclist)

    assert again == first
    with Session(engine) as session:
        assert len(session.scalars(select(Plan.id)).all()) == 1


def test_a_changed_goal_day_makes_a_new_plan(engine: Engine, cyclist: uuid.UUID) -> None:
    goal_id = add_goal(engine, cyclist, date(2027, 2, 24))
    first = generated(engine, cyclist)
    with Session(engine) as session, session.begin():
        session.get_one(Goal, goal_id).event_date = date(2027, 3, 3)

    second = generated(engine, cyclist, replace=True)

    assert second != first
    marker = copy_of(engine, second)["marker"]
    assert isinstance(marker, dict)
    # Six weeks to the test week of 1 March: 4 - 1 - 6 = -3, 1 modulo 4.
    assert (marker["day"], marker["place"]) == ("2027-03-03", 1)


def test_generate_with_an_a_event_and_a_goal_stores_the_focus_on_the_split_phases(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    # Step 17 of stage 3, part 2. The A event of Sunday 28 March: the taper is the weeks of
    # 15 and 22 March, the build of 7 weeks from 25 January to 14 March, the base the week
    # of the 18th, 8 weeks before the taper: place (3 - 8) mod 4 = 3, a recovery week. The
    # goal's test week is that of 22 February and its block of 8 weeks began on 4 January:
    # the focus holds in the base and the build to 28 February, so the build is split
    # there (ruling 6). The copy keeps no place (ruling 7), and its first position is 0.
    with Session(engine) as session, session.begin():
        an_event(session, session.get_one(Athlete, cyclist), date(2027, 3, 28))
    add_goal(engine, cyclist, date(2027, 2, 24))

    plan_id = generated(engine, cyclist)

    assert phases_of(engine, plan_id) == [
        ("base", MONDAY, date(2027, 1, 24), "bike"),
        ("build", NEXT_MONDAY, date(2027, 2, 28), "bike"),
        ("build", date(2027, 3, 1), date(2027, 3, 14), None),
        ("taper", date(2027, 3, 15), date(2027, 3, 28), None),
    ]
    copy = copy_of(engine, plan_id)
    assert copy["event"] == {"name": "A made-up race", "day": "2027-03-28"}
    assert copy["marker"] == {
        "marker": "ftp",
        "day": "2027-02-24",
        "focus_weeks": 8,
        "test": FTP_TEST.id,
        "tests_sha256": TESTS.sha256,
        "place": None,
    }
    assert copy["first_position"] == 0
    with Session(engine) as session:
        assert generated_week(session, session.get_one(Plan, plan_id)).week.kind == "recovery"


def test_generate_with_an_a_event_and_a_goal_twice_stores_one_plan(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    with Session(engine) as session, session.begin():
        an_event(session, session.get_one(Athlete, cyclist), date(2027, 3, 28))
    add_goal(engine, cyclist, date(2027, 2, 24))

    first = generated(engine, cyclist)
    again = generated(engine, cyclist)

    assert again == first
    with Session(engine) as session:
        assert len(session.scalars(select(Plan.id)).all()) == 1


def test_a_goal_after_the_a_events_week_changes_nothing_of_the_plan(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    with Session(engine) as session, session.begin():
        an_event(session, session.get_one(Athlete, cyclist), date(2027, 3, 28))
    base = inputs_of(engine, cyclist)
    add_goal(engine, cyclist, date(2027, 4, 7))

    assert inputs_of(engine, cyclist) == base
    assert "marker" not in copy_of(engine, generated(engine, cyclist))


# --- the week before, with a goal -------------------------------------------------------------


def test_the_week_before_of_a_plan_with_a_goal_has_its_place(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        plan = a_stored_week(
            session,
            athlete,
            THIS_MONDAY,
            (ride(date(2027, 1, 12), 40.0),),
            made_at=datetime(2027, 1, 10, 9, 0, tzinfo=UTC),
            first_position=0,
        )
        plan.parameters = dict(
            plan.parameters,
            marker={
                "marker": "ftp",
                "day": "2027-01-13",
                "focus_weeks": 6,
                "test": FTP_TEST.id,
                "tests_sha256": TESTS.sha256,
                "place": 3,
            },
        )
        session.flush()
        athlete_id, plan_id = athlete.id, plan.id

    with Session(engine) as session:
        found = week_before(session, athlete_id, week_of(MONDAY))
    assert found == Before(plan=str(plan_id), position=3, sessions=(ride(date(2027, 1, 12), 40.0),))


# --- a test left out ----------------------------------------------------------------------------


def a_test_week(engine: Engine, cyclist: uuid.UUID) -> uuid.UUID:
    add_goal(engine, cyclist, date(2027, 1, 20), focus_weeks=6)
    return generated(engine, cyclist)


def test_a_test_week_whose_test_is_deleted_by_hand_is_edited_and_says_nothing(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    plan_id = a_test_week(engine, cyclist)
    with Session(engine) as session, session.begin():
        row = session.scalars(
            select(PlannedSessionRow).where(PlannedSessionRow.template_id == FTP_TEST.id)
        ).one()
        row.status = "deleted"

    with Session(engine) as session:
        week = generated_week(session, session.get_one(Plan, plan_id))
        assert week.edited
        assert not store.test_left_out_of(week, INSTALLED)


def test_a_test_week_stored_without_its_test_left_it_out(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    # As if the builder could not place it: the test's row taken out of the stored week
    # (written by hand; no route deletes a row).
    plan_id = a_test_week(engine, cyclist)
    with Session(engine) as session, session.begin():
        row = session.scalars(
            select(PlannedSessionRow).where(PlannedSessionRow.template_id == FTP_TEST.id)
        ).one()
        session.delete(row)

    with Session(engine) as session:
        week = generated_week(session, session.get_one(Plan, plan_id))
        assert not week.edited
        assert store.test_left_out_of(week, INSTALLED)
        # A file not installed as it was says nothing.
        assert not store.test_left_out_of(week, Installed([]))


# --- a test session beside the other readers --------------------------------------------------


def test_a_test_session_is_never_a_double_days_session() -> None:
    # The test is a key session of category high, never threshold: on Norwegian, which
    # plans double days, a day of the test and a threshold session is no double day.
    norwegian = load_file(INSTALLED_DIR / "norwegian.yaml")
    day = date(2027, 1, 19)
    test = sessions.test_session(FTP_TEST, day=day, start=time(6), snapshot=PACES)
    threshold = next(
        one
        for one in norwegian.phase("build").key_sessions.templates
        if one.category == "moderate" and one.sport == "bike"
    )
    other = sessions.key_session(
        threshold,
        None if threshold.levels is None else 0,
        day=day,
        start=time(18),
        snapshot=PACES,
    )
    assert other.category == "moderate"
    assert dict(double_days((test, other), norwegian.methodology)) == {}


def _stored_with_marker(engine: Engine, *, event: bool, place: int | None) -> tuple[uuid.UUID, str]:
    """A plan of the week of the 11th stored by hand with a marker goal in its copy, with
    or without its A event: the athlete's id and the plan's."""
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        plan = a_stored_week(
            session,
            athlete,
            THIS_MONDAY,
            (ride(date(2027, 1, 12), 40.0),),
            made_at=datetime(2027, 1, 10, 9, 0, tzinfo=UTC),
            event=event,
            first_position=0,
        )
        plan.parameters = dict(
            plan.parameters,
            marker={
                "marker": "ftp",
                "day": "2027-02-24",
                "focus_weeks": 8,
                "test": FTP_TEST.id,
                "tests_sha256": TESTS.sha256,
                "place": place,
            },
        )
        session.flush()
        return athlete.id, str(plan.id)


def test_the_week_before_of_a_plan_with_an_event_and_a_goal_has_no_place(engine: Engine) -> None:
    # Ruling 7: the event is asked first, whether or not the plan read a goal.
    athlete_id, plan_id = _stored_with_marker(engine, event=True, place=None)

    with Session(engine) as session:
        found = week_before(session, athlete_id, week_of(MONDAY))
    assert found == Before(plan=plan_id, position=None, sessions=(ride(date(2027, 1, 12), 40.0),))


def test_the_week_before_of_a_plan_with_a_goal_and_no_event_still_has_its_place(
    engine: Engine,
) -> None:
    athlete_id, plan_id = _stored_with_marker(engine, event=False, place=1)

    with Session(engine) as session:
        found = week_before(session, athlete_id, week_of(MONDAY))
    assert found == Before(plan=plan_id, position=1, sessions=(ride(date(2027, 1, 12), 40.0),))
