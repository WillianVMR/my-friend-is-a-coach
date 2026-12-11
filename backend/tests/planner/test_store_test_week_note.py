"""What Settings says of a marker goal's test week in the plan towards the A event (step 17
of stage 3, part 2, ruling 10 and the athlete's pick 2 (a) of 2026-12-11):
`test_week_note_of`, pure, and `test_week_note`, which reads the goal, the event and the
methodology chosen.

The pure tests count weeks as `tests.planner.test_outline_focus_event` does: week 0 is
Monday 4 January 2027 and the A event is on Sunday 28 March, week 11. On the shipped
Polarized file (a build of 7 weeks, no peak, a taper of 2, a cycle of 3 build weeks and
1 recovery week) the taper is weeks 10 and 11, the build weeks 3 to 9 and the base
before; week i before the taper takes the place (i + 1) mod 4, and place 3 is a recovery
week: weeks 2 and 6 are recovery weeks, every other before the taper a build week.

The tests on the database read the made-up reference cyclist of
`tests.planner.test_store`, who practises the bike alone with the Polarized file chosen;
on Wednesday 13 January 2027 (`NOW`) Generate makes the week of Monday 18 January
(week 2). Every row is made up.
"""

import uuid
from datetime import date, timedelta
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.athlete.week import week_of
from app.db.models import Athlete
from app.methodology.loader import Installed
from app.planner import focus
from app.planner.model import MarkerGoalRead
from app.planner.outline import cycle_week
from app.planner.store import (
    TEST_WEEK_IN_LAST_WEEKS,
    TEST_WEEK_NOT_RECOVERY,
    test_week_note,
    test_week_note_of,
)
from tests.planner.outlines import four_phases, loaded, monday, sunday
from tests.planner.test_outline_focus_event import EVENT, POLARIZED
from tests.planner.test_store import EVENT_DAY, INSTALLED, NOW, a_ready_athlete, an_athlete
from tests.planner.test_store_events import an_event
from tests.planner.test_store_goal import a_marker_goal

LAST_WEEKS = "Its test week is in the last weeks before your A event: the plan holds no test there."
NOT_RECOVERY = "Its test week is not a recovery week of the plan towards your A event."


def goal_in(n: int, weeks: int = 6) -> MarkerGoalRead:
    """An FTP goal whose day is the Wednesday of week `n`."""
    return MarkerGoalRead("ftp", "bike", monday(n) + timedelta(days=2), weeks)


# --- the sentences ------------------------------------------------------------------------


def test_the_sentences_are_the_rulings_and_hold_no_digit() -> None:
    assert (TEST_WEEK_IN_LAST_WEEKS, TEST_WEEK_NOT_RECOVERY) == (LAST_WEEKS, NOT_RECOVERY)
    for sentence in (LAST_WEEKS, NOT_RECOVERY):
        assert not any(character.isdigit() for character in sentence)
        assert sentence.endswith(".")


# --- pure ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("n", "note"),
    [
        # A build week of the base and of the build: the test is asked, not in a recovery week.
        (0, NOT_RECOVERY),
        (5, NOT_RECOVERY),
        (9, NOT_RECOVERY),
        # A recovery week of the base and of the build: nothing to say.
        (2, None),
        (6, None),
        # The taper's first week, and the event's own week: no test there.
        (10, LAST_WEEKS),
        (11, LAST_WEEKS),
    ],
)
def test_the_note_of_a_test_week_on_polarized(n: int, note: str | None) -> None:
    assert test_week_note_of(goal_in(n), EVENT, POLARIZED) == note


def test_the_note_reads_the_events_week_not_its_day() -> None:
    # The event on Monday of week 11 is in the same week as on its Sunday.
    assert test_week_note_of(goal_in(11), monday(11), POLARIZED) == LAST_WEEKS
    assert test_week_note_of(goal_in(6), monday(11), POLARIZED) is None


def test_on_a_file_with_a_peak_a_peak_week_is_in_the_last_weeks(tmp_path: Path) -> None:
    # Build 3, peak 2, taper 2, a cycle of 2 build weeks and 1 recovery week; the event on
    # Sunday of week 9: taper 8 and 9, peak 6 and 7, build 3 to 5, base 0 to 2, place 2
    # (weeks 2 and 5) a recovery week.
    methodology = loaded(tmp_path, four_phases)
    found = [test_week_note_of(goal_in(n), sunday(9), methodology) for n in range(10)]

    assert found == [
        NOT_RECOVERY,
        NOT_RECOVERY,
        None,
        NOT_RECOVERY,
        NOT_RECOVERY,
        None,
        LAST_WEEKS,
        LAST_WEEKS,
        LAST_WEEKS,
        LAST_WEEKS,
    ]


@pytest.mark.parametrize("n", range(12))
def test_the_last_weeks_are_where_the_rule_asks_no_test(n: int) -> None:
    goal = goal_in(n)
    week = focus.test_week(goal)
    phase = cycle_week(POLARIZED, EVENT, week).phase

    asked = focus.asks_test(goal, week, phase, EVENT)

    assert (test_week_note_of(goal, EVENT, POLARIZED) == LAST_WEEKS) is (not asked)


# --- read from the tables -------------------------------------------------------------------


@pytest.fixture
def cyclist(engine: Engine) -> uuid.UUID:
    with Session(engine) as session, session.begin():
        return a_ready_athlete(session).id


def noted(
    engine: Engine, athlete_id: uuid.UUID, installed: Installed = INSTALLED
) -> dict[uuid.UUID, str]:
    with Session(engine) as session:
        return test_week_note(session, session.get_one(Athlete, athlete_id), installed, NOW)


def with_event(engine: Engine, athlete_id: uuid.UUID) -> None:
    with Session(engine) as session, session.begin():
        an_event(session, session.get_one(Athlete, athlete_id), EVENT_DAY, "A")


def goal(engine: Engine, athlete_id: uuid.UUID, day: date) -> uuid.UUID:
    with Session(engine) as session, session.begin():
        return a_marker_goal(session, athlete_id, day)


@pytest.mark.db
def test_with_no_a_event_nothing_is_said(engine: Engine, cyclist: uuid.UUID) -> None:
    # The FTP goal of Wednesday 10 February, week 5, would be a build week beside the event.
    goal(engine, cyclist, date(2027, 2, 10))

    assert noted(engine, cyclist) == {}


@pytest.mark.db
@pytest.mark.parametrize(
    ("day", "note"),
    [
        # Week 5, a build week.
        (date(2027, 2, 10), NOT_RECOVERY),
        # Week 6, a recovery week.
        (date(2027, 2, 17), None),
        # Week 10, the taper's first.
        (date(2027, 3, 17), LAST_WEEKS),
        # Week 11, the event's own.
        (date(2027, 3, 24), LAST_WEEKS),
    ],
)
def test_the_goal_read_beside_the_event_says_its_test_week(
    engine: Engine, cyclist: uuid.UUID, day: date, note: str | None
) -> None:
    with_event(engine, cyclist)
    goal_id = goal(engine, cyclist, day)

    assert noted(engine, cyclist) == ({} if note is None else {goal_id: note})


@pytest.mark.db
def test_only_the_goal_read_says_it(engine: Engine, cyclist: uuid.UUID) -> None:
    # Two goals before the event's week: the one of week 5 is read (the earlier test week),
    # the one of week 10 waits for it and says nothing here.
    with_event(engine, cyclist)
    goal(engine, cyclist, date(2027, 3, 17))
    read = goal(engine, cyclist, date(2027, 2, 10))

    assert noted(engine, cyclist) == {read: NOT_RECOVERY}


@pytest.mark.db
def test_a_goal_after_the_events_week_is_not_read_and_says_nothing(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    # Its test week, that of 26 April, waits for the event (`not_planned_yet` says it).
    with_event(engine, cyclist)
    goal(engine, cyclist, date(2027, 4, 28))

    assert noted(engine, cyclist) == {}


@pytest.mark.db
def test_with_no_methodology_installed_as_chosen_nothing_is_said(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    with_event(engine, cyclist)
    goal(engine, cyclist, date(2027, 2, 10))

    assert noted(engine, cyclist, Installed([])) == {}


@pytest.mark.db
def test_with_no_methodology_chosen_nothing_is_said(engine: Engine) -> None:
    # An athlete with no planning settings has chosen none.
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        an_event(session, athlete, EVENT_DAY, "A")
        a_marker_goal(session, athlete.id, date(2027, 2, 10))
        athlete_id = athlete.id

    assert noted(engine, athlete_id) == {}


def test_the_weeks_are_those_the_docstring_counts() -> None:
    assert week_of(date(2027, 2, 10)).first_day == monday(5)
    assert week_of(EVENT_DAY).first_day == monday(11)
    assert EVENT == EVENT_DAY
