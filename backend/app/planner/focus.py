"""What the plan makes of a marker goal (step 16 of stage 3, part 2).

Pure functions of a marker goal as the planner reads it
(`app.planner.model.MarkerGoalRead`), with no table and no clock, like
`app.planner.events`. Every rule of the goal for the planner lives here, and
the outline, the week builder and the store ask it; none of them writes one
again. Approved by the athlete on 2026-12-10:

- the goal's test week is the week that holds its day (`test_week`), and its
  focus block the `focus_weeks` weeks that end with it (`block_first_day`, by
  `app.athlete.week.block_first_day`, the goal's own rule);
- a plan's week reads the goal when its sport is planned and its test week is
  that week or a later one (`read_for`); whether the goal is set aside is the
  store's to say, not this module's;
- a week of the block has the goal's sport as its focus (`focus_of`), and the
  test week holds the goal's test (`holds_test`);
- in a week with a focus, of a count of key sessions about half go to the focus
  sport (`focus_counts`), and the two sides take the week's places in turn,
  the focus sport first (`alternated`; the athlete's picks 1 and 4); the week
  builder walks each side's templates by its own rules
  (`app.planner.week.weeks_by_count`);
- a test that a week cannot hold is left out and said (`TEST_LEFT_OUT`, pick 4),
  and whether a week holds it is `test_held`;
- the day before the test is a light day for the builder's own sessions, when
  the week can be built so (the athlete's decision of 2026-12-10; the week
  builder's `_eve` and `_lighter`);
- once a test is done nothing confirms itself: the test's page says what to do,
  one fixed sentence by marker (`AFTER_TEST`, pick 7 of the approved plan).

Beside an A event (step 17 of stage 3, part 2, approved by the athlete on
2026-12-11): a plan reads a goal whose test week is not after the event's week
(`read_beside_event`); a week has the focus only in a base or a build week of the
event's outline that is not the event's week (`focus_beside_event`), and the test
is asked only in a test week that has it (`asks_test`), else said by
`TEST_IN_LAST_WEEKS`. With no event each is today's rule exactly.
"""

import math
from collections.abc import Collection, Iterable, Sequence
from datetime import date
from typing import Protocol

from app.athlete import week as weeks
from app.athlete.markers import Marker
from app.athlete.week import Week, week_of
from app.methodology.schema import PhaseName, Sport
from app.methodology.threshold_tests import ThresholdTest
from app.planner.model import MarkerGoalRead

# The phases in which a week may have a goal's focus beside an A event (ruling 2 of step
# 17 of stage 3, part 2): never a peak or a taper.
_FOCUSED_PHASES: tuple[PhaseName, ...] = ("base", "build")


def test_week(goal: MarkerGoalRead) -> Week:
    """The goal's test week: the week that holds its day."""
    return week_of(goal.day)


# A name that starts with `test_` is collected by pytest wherever it is imported.
test_week.__test__ = False  # type: ignore[attr-defined]


def block_first_day(goal: MarkerGoalRead) -> date:
    """The first day of the goal's focus block: the Monday `focus_weeks - 1` weeks before
    the test week's Monday."""
    return weeks.block_first_day(goal.day, goal.focus_weeks)


def read_for(goal: MarkerGoalRead, week: Week, sports: Collection[Sport]) -> bool:
    """Whether a plan of `sports` whose week is `week` reads the goal: its sport is planned
    and its test week is `week` or a later one."""
    return goal.sport in sports and test_week(goal).first_day >= week.first_day


def focus_of(goal: MarkerGoalRead, week: Week) -> Sport | None:
    """The week's focus: the goal's sport when the week's Monday is from the block's first
    day to the test week's Monday, both included; else None."""
    if block_first_day(goal) <= week.first_day <= test_week(goal).first_day:
        return goal.sport
    return None


def holds_test(goal: MarkerGoalRead, week: Week) -> bool:
    """Whether the week is the goal's test week, the one that holds its test."""
    return week.first_day == test_week(goal).first_day


def read_beside_event(goal: MarkerGoalRead, event_day: date) -> bool:
    """Whether a plan whose A event is on `event_day` reads the goal (step 17 of stage 3,
    part 2, ruling 1 and the athlete's pick 1): its test week's Monday is not after the
    Monday of the week that holds the event. A goal whose test week is the event's week
    is read, though only its block's earlier weeks may hold the focus
    (`focus_beside_event`); one whose test week comes after waits for the event.
    Whether the plan's week reads it at all is `read_for`'s, asked too."""
    return test_week(goal).first_day <= week_of(event_day).first_day


def focus_beside_event(
    goal: MarkerGoalRead, week: Week, phase: PhaseName, event_day: date | None
) -> Sport | None:
    """The week's focus in a plan whose A event is on `event_day` (step 17 of stage 3,
    part 2, ruling 2): the goal's sport when the week is in the goal's block
    (`focus_of`), its phase in the outline, `phase`, is a base or a build, and it is not
    the week that holds the event's day; else None. Never in a peak or a taper week.

    With no event (`event_day` None) it is `focus_of` exactly, whatever `phase`.
    The outline, the plan and the store ask it, and none of them says it again.
    """
    found = focus_of(goal, week)
    if event_day is None or found is None:
        return found
    if phase not in _FOCUSED_PHASES or week.first_day == week_of(event_day).first_day:
        return None
    return found


def asks_test(goal: MarkerGoalRead, week: Week, phase: PhaseName, event_day: date | None) -> bool:
    """Whether the week's test is asked of the week builder in a plan whose A event is on
    `event_day` (step 17 of stage 3, part 2, rulings 4 and 5): the week is the goal's
    test week (`holds_test`) and `focus_beside_event` gives it the focus. A test week in
    a peak or a taper week, or in the event's own week, asks none, and says
    `TEST_IN_LAST_WEEKS`. With no event it is `holds_test` exactly, whatever `phase`.
    Whether a week after an A event tries it is the builder's rule, not this one's."""
    if event_day is None:
        return holds_test(goal, week)
    return holds_test(goal, week) and focus_beside_event(goal, week, phase, event_day) is not None


def place_of(goal: MarkerGoalRead, week: Week, length: int) -> int:
    """`week`'s place in a cycle of `length` weeks counted back from the goal's test week,
    which takes the cycle's last place, a recovery week (the athlete's pick 5 of the
    step): `(length - 1 - the weeks from week to the test week) % length`. The outline
    places its weeks by it, and a stored plan's copy keeps its week's (`"place"`), so
    the rule is written once. A week after the test week goes on from it."""
    weeks_to_test = (test_week(goal).first_day - week.first_day).days // weeks.DAYS_IN_A_WEEK
    return (length - 1 - weeks_to_test) % length


def focus_counts(count: int, focus_most: int, others_most: int) -> tuple[int, int]:
    """How many of a week's `count` key sessions go to the focus sport and how many to the
    other sports, as (focus, others).

    The focus sport takes half the count, rounded up, never more than its most
    (`focus_most`, its `per_sport_max`); the others take the rest, never more
    than they may hold (`others_most`, the sum of their `per_sport_max`); what
    the others cannot hold goes back to the focus sport, up to its most. A
    count above what both sides may hold together is never asked (the builder's
    counts are within it), and is answered with each side at its most.
    """
    focus = min(math.ceil(count / 2), focus_most)
    others = min(count - focus, others_most)
    return min(count - others, focus_most), others


def alternated[T](focus: Sequence[T], others: Sequence[T]) -> list[T]:
    """The week's key templates in order: the focus sport's and the others' in turn, the
    focus sport's first, and what is left of the longer at the end."""
    found: list[T] = []
    for at in range(max(len(focus), len(others))):
        if at < len(focus):
            found.append(focus[at])
        if at < len(others):
            found.append(others[at])
    return found


# The one sentence of a test week whose test the builder could not plan (the athlete's
# pick 4): no number and nothing of the athlete's, in the style of the bricks' `LEFT_OUT`.
TEST_LEFT_OUT = (
    "The test was left out: no window of the week has room for it, or it could not be"
    " planned within the week's rules."
)

# The sentence of a test week in a peak or a taper week, or in the week of the plan's A
# event, where the test is not asked (step 17 of stage 3, part 2, ruling 5; `asks_test`):
# no number and nothing of the athlete's, beside `TEST_LEFT_OUT`.
TEST_IN_LAST_WEEKS = "The test was left out: its week is in the last weeks before your event."


# What to do once a test is done, by marker, said on the test's page (the athlete's
# pick 7 of the approved plan of step 16: a threshold is only ever confirmed by the
# athlete). Fixed sentences that hold no number and nothing of the athlete's: a number
# there would repeat the tests' file (`tests/threshold_tests.yaml`) and could drift from it.
AFTER_TEST: dict[Marker, str] = {
    "ftp": (
        "After the test, sync and look at What the rides show in Settings: a threshold is"
        " only ever confirmed by you."
    ),
    "threshold_pace": (
        "After the test, confirm the pace you held in its time trial as your threshold pace"
        " in Settings."
    ),
    "css": (
        "After the test, type your two times in Settings to work out your CSS, then confirm it."
    ),
}


class _Named(Protocol):
    """Anything that names its template, as a planned session does: None for a session
    the coach wrote, which is never a test."""

    @property
    def template_id(self) -> str | None: ...


def test_held(sessions: Iterable[_Named], test: ThresholdTest) -> bool:
    """Whether one of `sessions` is the test's: its template is the test's id. The caller
    gives the sessions that stand."""
    return any(one.template_id == test.id for one in sessions)


# A name that starts with `test_` is collected by pytest wherever it is imported.
test_held.__test__ = False  # type: ignore[attr-defined]
