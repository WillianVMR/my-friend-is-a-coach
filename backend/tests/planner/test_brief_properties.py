"""Properties of the week brief (`app.planner.brief`), over made-up inputs.

The limits come from `tests.strategies.brief_limits`, built by `limits_of` from a
week of `bricks_week_inputs`, and the briefs from `tests.strategies.briefs`, asked
of the key templates of the limits' phase; every number in them is made up. The
cases worked out by hand are in `test_brief.py`.
"""

from datetime import date

from hypothesis import given
from hypothesis import strategies as st

from app.athlete.availability import WEEKDAYS, Window
from app.methodology.schema import Sport
from app.planner.brief import (
    SENTENCES,
    BriefLimits,
    WeekBrief,
    allowed,
    bricks_by_default,
    check,
    narrowed,
)
from app.planner.model import PlannedSession
from app.planner.week import WeekInputs
from tests.strategies import (
    SETS_OF_SPORTS,
    bricks_week_inputs,
    brief_limits,
    briefs,
    checked_weeks,
)


@given(st.data())
def test_the_check_never_raises_and_answers_a_case_or_none(data: st.DataObject) -> None:
    limits: BriefLimits = data.draw(brief_limits())
    templates = tuple(one.id for one in limits.phase.key_sessions.templates)
    brief: WeekBrief = data.draw(briefs(templates))
    found = check(brief, limits)
    assert found is None or found in SENTENCES


@given(brief_limits())
def test_a_brief_with_nothing_set_passes_any_limits(limits: BriefLimits) -> None:
    assert check(WeekBrief(), limits) is None


@given(st.data())
def test_narrowed_never_widens_and_keeps_every_date(data: st.DataObject) -> None:
    inputs = data.draw(bricks_week_inputs())
    sports = data.draw(st.sampled_from(SETS_OF_SPORTS))
    days = data.draw(briefs()).days
    windows = inputs.windows
    made = narrowed(windows, days, sports)
    assert list(made) == list(windows)
    for day, of_day in windows.items():
        before: list[Window] = list(of_day)
        after = made[day]
        # Each window kept is one of the day's, at most narrowed, in the order given.
        assert len(after) <= len(before)
        for one in after:
            source = next(
                given_one
                for given_one in before
                if (given_one.start, given_one.end) == (one.start, one.end)
            )
            assert set(allowed((one,), sports)) <= set(allowed((source,), sports))
        assert set(allowed(after, sports)) <= set(allowed(before, sports))
        weekday = WEEKDAYS[day.weekday()]
        if days is None or weekday not in days:
            assert after == tuple(before)
        else:
            assert set(allowed(after, sports)) <= set(days[weekday])


@given(bricks_week_inputs(), st.sampled_from(SETS_OF_SPORTS))
def test_narrowed_with_no_days_answers_the_windows_given(
    inputs: WeekInputs, sports: tuple[Sport, ...]
) -> None:
    windows: dict[date, tuple[Window, ...]] = {
        day: tuple(of_day) for day, of_day in inputs.windows.items()
    }
    assert narrowed(inputs.windows, None, sports) == windows


@given(
    st.lists(st.sampled_from(WEEKDAYS), max_size=3),
    st.none() | checked_weeks(bricks=True).map(lambda checked: checked.week.sessions),
)
def test_bricks_by_default_answers_may_or_nothing(
    may: list[str], before: tuple[PlannedSession, ...] | None
) -> None:
    answer = bricks_by_default(may, before)
    assert answer in ((), tuple(may))
    holds = before is not None and not any(one.brick is not None for one in before)
    assert answer == (tuple(may) if holds else ())
