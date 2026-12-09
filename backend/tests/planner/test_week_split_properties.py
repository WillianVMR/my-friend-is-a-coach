"""Properties of the week builder with the athlete's own split (`WeekInputs.shares`; events,
stage 3), over made-up inputs.

The examples come from `tests.strategies`: `sports_week_inputs` and `brief_week_inputs`,
and the athlete's split from `athlete_splits`, on the grid of 5 percent the rule of
`app.athlete.split` holds. Every number in them is made up. The cases worked out by hand
are in `test_week_brief.py`, under the athlete's own split.
"""

from dataclasses import replace

from hypothesis import given
from hypothesis import strategies as st

from app.planner.brief import shares as brief_shares
from app.planner.ceiling import heaviest
from app.planner.fill import planned_shares
from app.planner.week import WeekInputs, build_week
from tests.strategies import athlete_splits, brief_week_inputs, sports_week_inputs


@given(brief_week_inputs())
def test_no_shares_build_the_week_built_without_the_argument(inputs: WeekInputs) -> None:
    """(a) The strategies leave `shares` out, so the week built from them is the week
    built before the argument existed; None said out loud is the same week."""
    assert inputs.shares is None
    assert build_week(replace(inputs, shares=None)) == build_week(inputs)


@given(sports_week_inputs())
def test_the_default_shares_as_the_athletes_build_the_week_none_builds(
    inputs: WeekInputs,
) -> None:
    """(b) `SHARES` rescaled over the week's sports, given as the athlete's own, are read
    as `furthest_behind` reads them when none are given: the same week."""
    assert build_week(replace(inputs, shares=planned_shares(inputs.sports))) == build_week(inputs)


@given(sports_week_inputs())
def test_the_default_shares_as_the_athletes_give_the_heaviest_week_none_gives(
    inputs: WeekInputs,
) -> None:
    """(b) The same for the heaviest week a phase's ceiling is (`ceiling.heaviest`), over
    every start and every count of key sessions."""
    assert heaviest(replace(inputs, shares=planned_shares(inputs.sports))) == heaviest(inputs)


@given(brief_week_inputs())
def test_the_default_shares_with_a_brief_that_sets_no_split_build_the_same_week(
    inputs: WeekInputs,
) -> None:
    """(b) The same with a brief whose split is taken away: its days, bricks, key and long
    sessions read, and the shares the athlete's."""
    assert inputs.brief is not None
    week = replace(inputs, brief=replace(inputs.brief, split=None))

    assert build_week(replace(week, shares=planned_shares(week.sports))) == build_week(week)


@given(st.data())
def test_a_brief_that_sets_a_split_builds_the_same_week_whatever_the_athletes(
    data: st.DataObject,
) -> None:
    """(c) A brief's split comes before the athlete's own: a week whose brief sets one is
    the same with no split of the athlete's and with any. The brief keeps its own split
    when it has one, and is given one drawn on the grid when it has none."""
    inputs = data.draw(brief_week_inputs())
    assert inputs.brief is not None
    split = inputs.brief.split
    if split is None:
        split = dict(data.draw(athlete_splits(inputs.sports)))
    week = replace(inputs, brief=replace(inputs.brief, split=split))
    own = brief_shares(dict(data.draw(athlete_splits(inputs.sports))))

    assert build_week(replace(week, shares=own)) == build_week(week)
