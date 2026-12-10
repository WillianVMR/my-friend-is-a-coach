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
  test week holds the goal's test (`holds_test`).
"""

from collections.abc import Collection
from datetime import date

from app.athlete import week as weeks
from app.athlete.week import Week, week_of
from app.methodology.schema import Sport
from app.planner.model import MarkerGoalRead


def test_week(goal: MarkerGoalRead) -> Week:
    """The goal's test week: the week that holds its day."""
    return week_of(goal.day)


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
