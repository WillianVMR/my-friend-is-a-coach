"""A week whose plan read a marker goal beside its A event, made again (step 17 of stage 3,
part 2, ruling 13).

On the made-up week of `tests.editing.stored_week`, on the test database: the week of
Monday 18 to Sunday 24 January 2027 of the bike alone, made with the shipped Polarized
file. Its plan's copy holds an A event and the marker goal it read beside it, with no
place (ruling 7); the week's stored phase is the one each test names. "Make again" reads
the week's focus and its test from the copy by `stored.focus_read`, with that phase and
the event's day. Every value expected is worked out by hand beside its test.
"""

from datetime import date, time

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.db.models import Athlete
from app.editing.commands import Refusal, RegenerateWeek, apply
from app.planner.sessions import test_session
from tests.api.made_up_plans import store_planned
from tests.editing.stored_week import (
    MADE_AT,
    MONDAY,
    PARAMETERS,
    SNAPSHOT,
    THURSDAY,
    StoredWeek,
    an_athlete,
    polarized,
    sessions,
)
from tests.editing.test_store_marker import TEST_ID, marker_copy, read
from tests.strategies import shipped_threshold_tests

pytestmark = pytest.mark.db

# The goal's day, Thursday the 21st, is in the stored week: it is the goal's test week.
TEST_WEEK_GOAL = "2027-01-21"
# A goal on Thursday 4 February: its test week is two weeks after the stored week, and
# its block of 6 weeks, from Monday 28 December, holds the stored week.
LATER_GOAL = "2027-02-04"


def copy_with(event_day: date, goal_day: str) -> dict[str, object]:
    """The plan's copy with its A event on `event_day` and the FTP goal on `goal_day`, a
    block of 6 weeks, no place: a plan with an A event keeps none."""
    marker = {**marker_copy(shipped_threshold_tests()), "day": goal_day, "place": None}
    return {
        **PARAMETERS,
        "event": {"name": "A made-up race", "day": event_day.isoformat()},
        "marker": marker,
    }


def stored_week(
    engine: Engine, *, phase: str, event_day: date, goal_day: str, with_test: bool
) -> StoredWeek:
    """The athlete and the week stored with `phase`; `with_test` puts the shipped FTP test
    on Thursday at 17:30 in place of the short intervals, as Generate stores a test."""
    tests = shipped_threshold_tests()
    made = sessions()
    if with_test:
        made[2] = test_session(
            tests.by_marker["ftp"], day=THURSDAY, start=time(17, 30), snapshot=SNAPSHOT
        )
    ids = store_planned(
        engine,
        an_athlete(engine),
        MONDAY,
        made,
        polarized(),
        made_at=MADE_AT,
        phase=phase,
        parameters=copy_with(event_day, goal_day),
        tests=tests,
    )
    with Session(engine) as session:
        athlete_id = session.scalars(select(Athlete.id)).one()
    return StoredWeek(athlete_id, *ids)


def test_make_again_of_a_focus_week_in_the_build_beside_an_event_keeps_its_focus(
    engine: Engine,
) -> None:
    # The event on Sunday 28 February, well after the week, a build week of the block.
    week = stored_week(
        engine, phase="build", event_day=date(2027, 2, 28), goal_day=LATER_GOAL, with_test=False
    )

    rebuild = read(engine, week).editing.rebuild

    assert rebuild is not None
    assert (rebuild.focus, rebuild.test) == ("bike", None)


def test_make_again_of_a_week_of_the_block_in_the_taper_has_no_focus(engine: Engine) -> None:
    week = stored_week(
        engine, phase="taper", event_day=date(2027, 2, 28), goal_day=LATER_GOAL, with_test=False
    )

    rebuild = read(engine, week).editing.rebuild

    assert rebuild is not None
    assert (rebuild.focus, rebuild.test) == (None, None)


def test_make_again_of_a_test_week_in_the_build_beside_an_event_plans_the_test(
    engine: Engine,
) -> None:
    week = stored_week(
        engine,
        phase="build",
        event_day=date(2027, 2, 28),
        goal_day=TEST_WEEK_GOAL,
        with_test=True,
    )

    rebuild = read(engine, week).editing.rebuild

    assert rebuild is not None
    assert rebuild.focus == "bike"
    assert rebuild.test == shipped_threshold_tests().by_marker["ftp"]


@pytest.mark.parametrize(
    ("phase", "event_day"),
    [
        # A taper week, the event on Sunday 7 February.
        pytest.param("taper", date(2027, 2, 7), id="taper"),
        # The event's own week, the event on Sunday the 24th, whatever the phase stored.
        pytest.param("build", date(2027, 1, 24), id="the event's week"),
    ],
)
def test_make_again_of_a_test_week_in_the_last_weeks_plans_no_test(
    engine: Engine, phase: str, event_day: date
) -> None:
    week = stored_week(
        engine, phase=phase, event_day=event_day, goal_day=TEST_WEEK_GOAL, with_test=False
    )
    found = read(engine, week)
    rebuild = found.editing.rebuild

    assert rebuild is not None
    assert (rebuild.focus, rebuild.test) == (None, None)
    # Made again, the week holds no test.
    after = apply(found.held, [RegenerateWeek()], found.editing)
    assert not isinstance(after, Refusal), after
    assert all(one.session.template_id != TEST_ID for one in after if one.status == "planned")
