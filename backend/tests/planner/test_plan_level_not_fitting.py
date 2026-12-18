"""A key template's level that no longer fits the athlete's windows (R315; step 7 of stage 4,
ruling 6 of the checker: no special case, the week builder's answer said).

The reference cyclist's build week of 8 February 2027 (`tests.planner.test_plan`) with
its weekday windows cut to 06:00 to 07:15, 4,500 s. The Polarized short intervals at level
4 last 4,800 s, so no weekday window holds them; at level 3, 4,350 s. Saturday is the long
ride's day; Sunday's window, 07:00 to 10:00, holds either.
"""

from dataclasses import replace
from datetime import time

from app.athlete.availability import Window
from app.planner.plan import MadePlan, PlanInputs, make_plan
from tests.planner.test_plan import BUILD_MONDAY, reference_inputs

SHORT, LONG = "bike_short_intervals", "bike_long_intervals"
SHORTER = Window(start=time(6, 0), end=time(7, 15), sports=None)


def inputs(level: int, *, sunday: bool) -> PlanInputs:
    base = reference_inputs(BUILD_MONDAY)
    windows = {
        day: ((SHORTER,) if held else held)
        if day.isoweekday() in (2, 3, 4, 5)
        else (held if sunday or day.isoweekday() != 7 else ())
        for day, held in base.windows.items()
    }
    return replace(base, levels={SHORT: level}, windows=windows)


def keys(level: int, *, sunday: bool) -> list[tuple[str | None, int | None, int, int]]:
    made = make_plan(inputs(level, sunday=sunday))
    assert isinstance(made, MadePlan), made
    return [
        (one.template_id, one.level, one.day.isoweekday(), one.seconds)
        for one in made.built.week.sessions
        if one.reason == "key"
    ]


def test_a_level_no_weekday_window_holds_goes_to_a_day_whose_window_does() -> None:
    assert keys(4, sunday=True) == [(LONG, 0, 2, 3900), (SHORT, 4, 7, 4800)]


def test_a_level_no_window_holds_leaves_its_session_out_and_never_plans_a_lower_one() -> None:
    """No window of the week holds the level: the week is made with the other key session
    alone. The level is not lowered to fit, and nothing is refused."""
    found = keys(4, sunday=False)

    assert found == [(LONG, 0, 2, 3900)]
    assert all(template != SHORT for template, *_ in found)
