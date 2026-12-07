"""Where a week's key sessions go (spec 10.3): `app.planner.schedule.place_keys`.

The made-up file of `tests.methodology.documents` holds at least 36 hours
between key sessions, at most 2 hard days in a row and at most 2 sessions a
day, unless a test changes a rule. The week runs from Monday 23 to Sunday 29
November 2026 (`tests.validation.weeks`). Every key session is made on the
Sunday at 22:00 to show that where it was made is never read, and every
expected day and start is worked out by hand beside it.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, time
from itertools import permutations
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.athlete.availability import WEEKDAYS, Limits, Window
from app.athlete.preferences import Preferences
from app.methodology.loader import LoadedMethodology, load_file
from app.methodology.schema import KeyTemplate, Sport
from app.planner import schedule
from app.planner.model import PlannedSession, PlannedWeek
from app.planner.schedule import place_keys
from app.planner.sessions import key_session
from app.validation.week import WeekContext, validate_week
from tests.methodology.documents import document, write
from tests.planner.plans import SNAPSHOT
from tests.validation.weeks import (
    ALL_DAY,
    BEFORE,
    DAYS,
    FRIDAY,
    HOUR,
    MONDAY,
    SUNDAY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
    WEEK,
    context,
    high,
    key_ride,
    methodology,
    ride,
    run,
    set_rule,
    swim,
    three_sport_methodology,
)

# The five invariants the placement is judged by; the rest are the caller's.
JUDGED = ("W-SPACING", "W-HARDROW", "W-CROSS", "S-WINDOW", "S-DAYMAX")

NO_WISHES = Preferences(long_ride_day=None, rest_day=None, easy_rides="trainer")

# Where a key session is made before it is placed: never read.
MADE_ON = SUNDAY
MADE_AT = time(22, 0)


def key(load: float = 60.0, seconds: int = HOUR) -> PlannedSession:
    """A made-up key session of `seconds` of high riding on the trainer."""
    return ride(high(seconds), day=MADE_ON, start=MADE_AT, key=True, category="high", load=load)


def window(start: time, end: time, *sports: str) -> Window:
    return Window(start=start, end=end, sports=sports or None)


def clean(sessions: Sequence[PlannedSession], ctx: WeekContext, phase: Any = "build") -> bool:
    """Whether the judge finds none of the five invariants in the sessions as a week."""
    found = validate_week(PlannedWeek(WEEK, phase, tuple(sessions)), ctx)
    return not [one for one in found if one.invariant in JUDGED]


def place(
    keys: Sequence[PlannedSession],
    ctx: WeekContext,
    preferences: Preferences = NO_WISHES,
    sports: Sequence[Sport] = ("bike",),
) -> tuple[PlannedSession, ...] | None:
    """The answer of `place_keys`, checked to pass the judge whenever there is one."""
    answer = place_keys(
        keys, week=WEEK, phase="build", context=ctx, preferences=preferences, sports=sports
    )
    if answer is not None:
        assert clean(answer, ctx)
    return answer


def at(answer: Iterable[PlannedSession] | None) -> list[tuple[date, time]] | None:
    """Each placed session's day and start, in the answer's order."""
    return None if answer is None else [(one.day, one.start) for one in answer]


def no_spacing(tmp_path: Path) -> LoadedMethodology:
    return methodology(tmp_path, lambda data: set_rule(data, "min_hours_between_key_sessions"))


# --- one session ------------------------------------------------------------------------


def test_no_keys_give_an_empty_tuple(tmp_path: Path) -> None:
    assert place([], context(methodology(tmp_path))) == ()


def test_one_session_goes_to_mondays_first_window_that_holds_it(tmp_path: Path) -> None:
    # Every day has one window from 05:00 to 23:00: Monday's comes first, and a
    # session starts at its window's start, 05:00. The day it was made on is
    # Sunday, and that is not read.
    session = key()

    answer = place([session], context(methodology(tmp_path)))

    assert answer == (replace(session, day=MONDAY, start=time(5, 0)),)


def test_a_window_too_short_is_passed_over_and_one_exactly_as_long_holds(tmp_path: Path) -> None:
    # Monday 05:00 to 05:59 is 59 minutes, under the hour; Monday 18:00 to 19:00
    # is exactly the hour, which holds it.
    windows = {MONDAY: [window(time(5, 0), time(5, 59)), window(time(18, 0), time(19, 0))]}

    answer = place([key()], context(methodology(tmp_path), windows=windows))

    assert at(answer) == [(MONDAY, time(18, 0))]


def test_a_key_session_of_a_template_fits_a_window_of_its_length(tmp_path: Path) -> None:
    # bike_made_up_intervals at level 0: 10 m + 3 x (3 m + 2 m) + 5 m = 30 m.
    # Monday 06:00 to 06:29 is 29 minutes; 07:00 to 07:30 is 30, which holds it.
    loaded = methodology(tmp_path)
    templates = loaded.methodology.key_sessions.templates
    (template,) = [one for one in templates if one.id == "bike_made_up_intervals"]
    assert isinstance(template, KeyTemplate)
    session = key_session(template, 0, day=MADE_ON, start=MADE_AT, snapshot=SNAPSHOT)
    windows = {MONDAY: [window(time(6, 0), time(6, 29)), window(time(7, 0), time(7, 30))]}

    answer = place([session], context(loaded, windows=windows))

    assert answer == (replace(session, day=MONDAY, start=time(7, 0)),)


def test_a_window_that_names_only_another_sport_is_passed_over(tmp_path: Path) -> None:
    # Monday's one window is for running only; Tuesday's names running and the
    # bike, so the ride goes there, at 05:00.
    windows = {
        MONDAY: [window(time(5, 0), time(23, 0), "run")],
        TUESDAY: [window(time(5, 0), time(23, 0), "run", "bike")],
    }

    answer = place([key()], context(methodology(tmp_path), windows=windows))

    assert at(answer) == [(TUESDAY, time(5, 0))]


def test_windows_are_tried_by_start_whatever_their_order(tmp_path: Path) -> None:
    # Given 18:00 first, Monday's windows by start are 06:00, then 18:00.
    windows = {MONDAY: [window(time(18, 0), time(20, 0)), window(time(6, 0), time(8, 0))]}

    answer = place([key()], context(methodology(tmp_path), windows=windows))

    assert at(answer) == [(MONDAY, time(6, 0))]


def test_no_window_that_holds_the_session_gives_none(tmp_path: Path) -> None:
    # The only window is 45 minutes, under the hour.
    windows = {WEDNESDAY: [window(time(6, 0), time(6, 45))]}

    assert place([key()], context(methodology(tmp_path), windows=windows)) is None


# --- several sessions --------------------------------------------------------------------


def test_two_key_sessions_36_hours_apart_stand_on_the_bound(tmp_path: Path) -> None:
    # The first goes to Monday 06:00. Tuesday 06:00 is 24 h after it, under
    # 36; Tuesday 18:00 is 24 + 12 = 36 h, on the bound, and stands.
    windows = {
        MONDAY: [window(time(6, 0), time(7, 0))],
        TUESDAY: [window(time(6, 0), time(7, 0)), window(time(18, 0), time(19, 0))],
    }

    answer = place([key(), key()], context(methodology(tmp_path), windows=windows))

    assert at(answer) == [(MONDAY, time(6, 0)), (TUESDAY, time(18, 0))]


def test_two_key_sessions_24_hours_apart_do_not_stand(tmp_path: Path) -> None:
    # Monday 06:00 and Tuesday 06:00 are the only windows: 24 h, under 36.
    windows = {MONDAY: [window(time(6, 0), time(7, 0))], TUESDAY: [window(time(6, 0), time(7, 0))]}

    assert place([key(), key()], context(methodology(tmp_path), windows=windows)) is None


def test_the_hardest_goes_first_even_when_given_second(tmp_path: Path) -> None:
    # Load 80 before load 40: the heavier gets Monday 06:00, the first window;
    # the lighter Wednesday 06:00, 48 h later (Tuesday has no window).
    windows = {
        MONDAY: [window(time(6, 0), time(8, 0))],
        WEDNESDAY: [window(time(6, 0), time(8, 0))],
    }
    light, heavy = key(load=40.0), key(load=80.0)

    answer = place([light, heavy], context(methodology(tmp_path), windows=windows))

    assert answer == (
        replace(heavy, day=MONDAY, start=time(6, 0)),
        replace(light, day=WEDNESDAY, start=time(6, 0)),
    )


def test_equals_keep_the_order_given(tmp_path: Path) -> None:
    # Two sessions of load 60, one of 50 minutes and one of an hour: whichever
    # is given first gets Monday 06:00, the other Wednesday 06:00 (48 h later).
    windows = {
        MONDAY: [window(time(6, 0), time(8, 0))],
        WEDNESDAY: [window(time(6, 0), time(8, 0))],
    }
    ctx = context(methodology(tmp_path), windows=windows)
    shorter, longer = key(seconds=50 * 60), key(seconds=HOUR)

    assert place([shorter, longer], ctx) == (
        replace(shorter, day=MONDAY, start=time(6, 0)),
        replace(longer, day=WEDNESDAY, start=time(6, 0)),
    )
    assert place([longer, shorter], ctx) == (
        replace(longer, day=MONDAY, start=time(6, 0)),
        replace(shorter, day=WEDNESDAY, start=time(6, 0)),
    )


def test_the_search_goes_back_when_a_later_session_finds_no_place(tmp_path: Path) -> None:
    # The heavier is an hour long; the lighter two hours, so it fits only the
    # one window of two hours, Tuesday 06:00 to 08:00.
    # - The heavier at Monday 06:00: the lighter at Tuesday 06:00 is 24 h after
    #   it, under 36. No other place: back.
    # - The heavier at Tuesday 06:00: the lighter has no window left. Back.
    # - The heavier at Wednesday 18:00: the lighter at Tuesday 06:00 is
    #   24 + 12 = 36 h before it, on the bound. It stands.
    windows = {
        MONDAY: [window(time(6, 0), time(7, 0))],
        TUESDAY: [window(time(6, 0), time(8, 0))],
        WEDNESDAY: [window(time(18, 0), time(19, 0))],
    }
    heavy, light = key(load=80.0, seconds=HOUR), key(load=40.0, seconds=2 * HOUR)

    answer = place([heavy, light], context(methodology(tmp_path), windows=windows))

    # In time order: the lighter, placed second, comes first.
    assert answer == (
        replace(light, day=TUESDAY, start=time(6, 0)),
        replace(heavy, day=WEDNESDAY, start=time(18, 0)),
    )


def test_a_key_session_late_on_the_sunday_before_pushes_the_first_later(tmp_path: Path) -> None:
    # A key session on the Sunday before at 20:00. Every day has windows at
    # 05:00 and 08:00. Monday 05:00 is 9 h after it, Monday 08:00 12 h,
    # Tuesday 05:00 24 + 9 = 33 h: all under 36. Tuesday 08:00 is 36 h.
    two_a_day = [window(time(5, 0), time(6, 0)), window(time(8, 0), time(9, 0))]
    before = [replace(key(), day=BEFORE[6], start=time(20, 0))]
    ctx = context(methodology(tmp_path), windows=dict.fromkeys(DAYS, two_a_day), before=before)

    assert at(place([key()], ctx)) == [(TUESDAY, time(8, 0))]


def test_no_two_hard_days_in_a_row_with_the_rule_at_1(tmp_path: Path) -> None:
    # No spacing rule, so only the hard days decide. A key session on the
    # Sunday before makes Sunday hard, so Monday would be a second hard day.
    # The first goes to Tuesday 05:00. The second: Monday next to Sunday,
    # Tuesday's one window taken, Wednesday next to Tuesday; Thursday 05:00.
    def change(data: dict[str, Any]) -> None:
        set_rule(data, "min_hours_between_key_sessions")
        set_rule(data, "max_hard_days_in_row", 1)

    before = [replace(key(), day=BEFORE[6], start=time(20, 0))]
    ctx = context(methodology(tmp_path, change), before=before)

    assert at(place([key(), key()], ctx)) == [(TUESDAY, time(5, 0)), (THURSDAY, time(5, 0))]


def test_a_window_holds_one_session(tmp_path: Path) -> None:
    # No spacing rule. Monday's window, 06:00 to 12:00, could hold both rides
    # one after the other, but holds one; the second goes to Tuesday 06:00.
    windows = {MONDAY: [window(time(6, 0), time(12, 0))], TUESDAY: [window(time(6, 0), time(7, 0))]}

    answer = place([key(), key()], context(no_spacing(tmp_path), windows=windows))

    assert at(answer) == [(MONDAY, time(6, 0)), (TUESDAY, time(6, 0))]


def test_the_days_limit_decides_between_two_windows_of_a_day(tmp_path: Path) -> None:
    # No spacing rule. Monday has windows at 06:00 and 18:00. With the athlete's
    # limit of 2, both go on Monday; with a limit of 1, the second is refused
    # Monday 18:00 and goes to Tuesday 06:00.
    windows = {
        MONDAY: [window(time(6, 0), time(7, 0)), window(time(18, 0), time(19, 0))],
        TUESDAY: [window(time(6, 0), time(7, 0))],
    }
    loaded = no_spacing(tmp_path)

    def limited(most: int) -> WeekContext:
        limits = Limits(max_sessions_per_day=most, weekly_minutes_max=None)
        return context(loaded, windows=windows, limits=limits)

    assert at(place([key(), key()], limited(2))) == [(MONDAY, time(6, 0)), (MONDAY, time(18, 0))]
    assert at(place([key(), key()], limited(1))) == [(MONDAY, time(6, 0)), (TUESDAY, time(6, 0))]


def test_only_the_planned_days_are_used(tmp_path: Path) -> None:
    # Monday to Wednesday have half-hour windows, too short for the hour;
    # Thursday is the only day with room. With 3 planned days Thursday is not
    # planned, so nothing is placed; with 4 it is, at 05:00.
    short = [window(time(6, 0), time(6, 30))]
    windows = {MONDAY: short, TUESDAY: short, WEDNESDAY: short, THURSDAY: [ALL_DAY]}
    loaded = methodology(tmp_path)

    assert place([key()], context(loaded, windows=windows, planned_days=3)) is None
    answer = place([key()], context(loaded, windows=windows, planned_days=4))
    assert at(answer) == [(THURSDAY, time(5, 0))]


def test_at_least_one_day_without_a_key_session(tmp_path: Path) -> None:
    # No spacing or hard-day rule, a limit of 1 a day, one window a day: six
    # sessions take Monday to Saturday; a seventh would leave no day without
    # one (W-CROSS), so seven cannot be placed.
    def change(data: dict[str, Any]) -> None:
        set_rule(data, "min_hours_between_key_sessions")
        set_rule(data, "max_hard_days_in_row")

    limits = Limits(max_sessions_per_day=1, weekly_minutes_max=None)
    ctx = context(methodology(tmp_path, change), limits=limits)

    assert at(place([key()] * 6, ctx)) == [(day, time(5, 0)) for day in DAYS[:6]]
    assert place([key()] * 7, ctx) is None


def test_the_answer_is_in_time_order_and_the_same_every_time(tmp_path: Path) -> None:
    # Loads 40, 80, 60 placed hardest first, each 48 h after the one before:
    # 80 on Monday, 60 on Wednesday, 40 on Friday, all at 05:00; answered in
    # that order, which is also time order.
    def change(data: dict[str, Any]) -> None:
        data["key_sessions"]["per_week"]["max"] = 3
        data["key_sessions"]["per_sport_max"]["bike"] = 3
        set_rule(data, "min_hours_between_key_sessions", 48)

    keys = [key(load=40.0), key(load=80.0), key(load=60.0)]
    ctx = context(methodology(tmp_path, change))

    answer = place(keys, ctx)

    assert answer is not None
    assert [one.load for one in answer] == [80.0, 60.0, 40.0]
    assert at(answer) == [(MONDAY, time(5, 0)), (WEDNESDAY, time(5, 0)), (FRIDAY, time(5, 0))]
    assert place(keys, ctx) == answer


# --- the athlete's wishes ---------------------------------------------------------------


def wishes(rest_day: Any = None, long_ride_day: Any = None) -> Preferences:
    return Preferences(long_ride_day=long_ride_day, rest_day=rest_day, easy_rides="trainer")


def test_the_rest_day_and_the_long_rides_day_are_left_free_when_the_week_allows(
    tmp_path: Path,
) -> None:
    # Rest on Monday, the long ride on Tuesday; a window from 05:00 every day.
    # The first pass leaves both out: the first goes to Wednesday 05:00;
    # Thursday 05:00 is 24 h after it, under 36; Friday 05:00 is 48 h.
    ctx = context(methodology(tmp_path))

    answer = place([key(), key()], ctx, wishes(rest_day="mon", long_ride_day="tue"))

    assert at(answer) == [(WEDNESDAY, time(5, 0)), (FRIDAY, time(5, 0))]


def test_the_long_rides_day_is_used_when_nothing_else_holds_the_sessions(tmp_path: Path) -> None:
    # Rest on Sunday, the long ride on Monday; windows on Monday, Wednesday and
    # Sunday only. The first pass has Wednesday alone, which holds one of the
    # two. The second leaves out only Sunday: Monday 05:00 and Wednesday 05:00,
    # 48 h apart. Sunday, the rest day, stays free.
    windows = {MONDAY: [ALL_DAY], WEDNESDAY: [ALL_DAY], SUNDAY: [ALL_DAY]}
    ctx = context(methodology(tmp_path), windows=windows)

    answer = place([key(), key()], ctx, wishes(rest_day="sun", long_ride_day="mon"))

    assert at(answer) == [(MONDAY, time(5, 0)), (WEDNESDAY, time(5, 0))]


def test_the_rest_day_is_used_only_when_nothing_else_does(tmp_path: Path) -> None:
    # Rest on Monday, no long-ride day. With windows on Monday, Wednesday and
    # Friday, the first pass holds both, Wednesday and Friday 05:00 (48 h).
    # With windows on Monday and Wednesday only, the passes without Monday
    # have Wednesday alone; every day gives Monday and Wednesday 05:00.
    loaded = methodology(tmp_path)
    rest_on_monday = wishes(rest_day="mon")
    three = {MONDAY: [ALL_DAY], WEDNESDAY: [ALL_DAY], FRIDAY: [ALL_DAY]}
    two = {MONDAY: [ALL_DAY], WEDNESDAY: [ALL_DAY]}

    answer = place([key(), key()], context(loaded, windows=three), rest_on_monday)
    assert at(answer) == [(WEDNESDAY, time(5, 0)), (FRIDAY, time(5, 0))]
    answer = place([key(), key()], context(loaded, windows=two), rest_on_monday)
    assert at(answer) == [(MONDAY, time(5, 0)), (WEDNESDAY, time(5, 0))]


def test_none_when_even_every_day_does_not_hold_the_sessions(tmp_path: Path) -> None:
    # Windows on Monday and Tuesday only, both wished free: on every day, Monday
    # 05:00 and Tuesday 05:00 are 24 h apart, under 36.
    windows = {MONDAY: [ALL_DAY], TUESDAY: [ALL_DAY]}
    ctx = context(methodology(tmp_path), windows=windows)

    assert place([key(), key()], ctx, wishes(rest_day="mon", long_ride_day="tue")) is None


@pytest.fixture
def judged(monkeypatch: pytest.MonkeyPatch) -> list[tuple[tuple[date, time, float], ...]]:
    """Every week the search hands the judge, as its sessions' days, starts and loads."""
    weeks: list[tuple[tuple[date, time, float], ...]] = []

    def spy(week: PlannedWeek, ctx: WeekContext) -> Any:
        weeks.append(tuple(sorted((one.day, one.start, one.load) for one in week.sessions)))
        return validate_week(week, ctx)

    monkeypatch.setattr(schedule, "validate_week", spy)
    return weeks


def test_a_pass_that_allows_the_same_days_as_the_one_before_is_skipped(
    tmp_path: Path, judged: list[Any]
) -> None:
    # No wishes, so the three passes allow the same days and only the first
    # runs. No spacing rule and at most 1 hard day in a row: loads 80 and 40 on
    # Monday 06:00 and Tuesday 06:00 cannot both stand. The judge sees 80 on
    # Monday; 80 on Monday with 40 on Tuesday; 80 on Tuesday; 80 on Tuesday
    # with 40 on Monday. Each once.
    def change(data: dict[str, Any]) -> None:
        set_rule(data, "min_hours_between_key_sessions")
        set_rule(data, "max_hard_days_in_row", 1)

    windows = {MONDAY: [window(time(6, 0), time(7, 0))], TUESDAY: [window(time(6, 0), time(7, 0))]}
    ctx = context(methodology(tmp_path, change), windows=windows)

    assert place([key(load=80.0), key(load=40.0)], ctx) is None
    monday, tuesday = (MONDAY, time(6, 0)), (TUESDAY, time(6, 0))
    assert judged == [
        ((*monday, 80.0),),
        ((*monday, 80.0), (*tuesday, 40.0)),
        ((*tuesday, 80.0),),
        ((*monday, 40.0), (*tuesday, 80.0)),
    ]


# --- an impossible request is answered quickly -------------------------------------------


def test_sessions_alike_but_for_day_and_start_are_never_tried_in_both_orders(
    tmp_path: Path, judged: list[Any]
) -> None:
    # No spacing rule, a limit of 1 a day, windows Monday 06:00 and 18:00 and
    # Tuesday 06:00: three sessions alike need three days and have two, so
    # None. Tried in both orders, the first at Tuesday 06:00 and the second at
    # Monday 06:00 would be the week of the first at Monday 06:00 and the
    # second at Tuesday 06:00 again; the judge sees no week twice.
    windows = {
        MONDAY: [window(time(6, 0), time(7, 0)), window(time(18, 0), time(19, 0))],
        TUESDAY: [window(time(6, 0), time(7, 0))],
    }
    limits = Limits(max_sessions_per_day=1, weekly_minutes_max=None)
    ctx = context(no_spacing(tmp_path), windows=windows, limits=limits)

    assert place([key(), key(), key()], ctx) is None
    assert judged
    assert len(judged) == len(set(judged))


def test_six_sessions_48_hours_apart_in_a_week_of_many_windows_give_none_unsearched(
    tmp_path: Path, judged: list[Any]
) -> None:
    # Four windows on each of the seven days, 06:00, 10:00, 14:00 and 18:00.
    # Six key sessions need five gaps of 48 h, 240 h, between the earliest
    # start and the latest; Monday 06:00 to Sunday 18:00 is 6 x 24 + 12 =
    # 156 h. The count settles it before the judge is asked anything.
    four = [window(time(hour, 0), time(hour + 1, 0)) for hour in (6, 10, 14, 18)]
    ctx = context(
        methodology(tmp_path, lambda data: set_rule(data, "min_hours_between_key_sessions", 48)),
        windows=dict.fromkeys(DAYS, four),
    )

    assert place([key()] * 6, ctx) is None
    assert judged == []


def test_the_count_measures_start_to_start_of_windows_that_hold_a_session(
    tmp_path: Path, judged: list[Any]
) -> None:
    # 36 h between key sessions. Monday 05:00 to 05:30 holds no hour-long
    # session and is not counted. From Monday 06:00, a window on Tuesday at
    # 17:59 starts 35 h 59 m later, short of 36 h: settled, unsearched. One at
    # Tuesday 18:00 starts 36 h later, on the bound: searched, and placed.
    def windows(tuesday: time) -> dict[date, list[Window]]:
        return {
            MONDAY: [window(time(5, 0), time(5, 30)), window(time(6, 0), time(7, 0))],
            TUESDAY: [window(tuesday, time(20, 0))],
        }

    loaded = methodology(tmp_path)

    assert place([key(), key()], context(loaded, windows=windows(time(17, 59)))) is None
    assert judged == []
    answer = place([key(), key()], context(loaded, windows=windows(time(18, 0))))
    assert at(answer) == [(MONDAY, time(6, 0)), (TUESDAY, time(18, 0))]


def test_a_pass_the_count_settles_leaves_the_next_pass_to_search(tmp_path: Path) -> None:
    # Rest on Tuesday. Without Tuesday, the only window is Monday 06:00: one
    # start, no room for a gap of 36 h, so the first pass has no answer. With
    # every day: Monday 06:00 and Tuesday 18:00, 36 h apart.
    windows = {
        MONDAY: [window(time(6, 0), time(7, 0))],
        TUESDAY: [window(time(18, 0), time(19, 0))],
    }
    ctx = context(methodology(tmp_path), windows=windows)

    answer = place([key(), key()], ctx, wishes(rest_day="tue"))

    assert at(answer) == [(MONDAY, time(6, 0)), (TUESDAY, time(18, 0))]


# --- key sessions of several sports -----------------------------------------------------

THE_THREE: tuple[Sport, ...] = ("bike", "run", "swim")


def all_wishes(rest: Any = None, long_ride: Any = None, long_run: Any = None) -> Preferences:
    return Preferences(
        long_ride_day=long_ride, rest_day=rest, easy_rides="trainer", long_run_day=long_run
    )


def test_with_the_bike_alone_the_passes_leave_the_long_runs_day_in(tmp_path: Path) -> None:
    # Rest on Monday, the long ride on Tuesday, the long run on Wednesday: a week
    # of the bike alone leaves out Monday and Tuesday, then Monday, then nothing,
    # as with no long run's day.
    ctx = context(three_sport_methodology(tmp_path))
    with_long_run = all_wishes("mon", "tue", "wed")
    without = all_wishes("mon", "tue")

    passes = schedule._passes(WEEK, ctx, with_long_run, ("bike",))

    assert passes == [DAYS[2:], DAYS[1:], DAYS]
    assert passes == schedule._passes(WEEK, ctx, without, ("bike",))


def test_the_first_pass_leaves_the_long_runs_day_free_when_the_run_is_planned(
    tmp_path: Path,
) -> None:
    # As above. The bike and the run: the first pass leaves out Monday, Tuesday
    # and Wednesday. The run alone: Monday and Wednesday, the long ride's day
    # being nothing to a week without the bike.
    ctx = context(three_sport_methodology(tmp_path))
    wishes_of_three = all_wishes("mon", "tue", "wed")

    assert schedule._passes(WEEK, ctx, wishes_of_three, ("bike", "run")) == [
        DAYS[3:],
        DAYS[1:],
        DAYS,
    ]
    assert schedule._passes(WEEK, ctx, wishes_of_three, ("run",)) == [
        [DAYS[1], *DAYS[3:]],
        DAYS[1:],
        DAYS,
    ]
    assert schedule._passes(WEEK, ctx, wishes_of_three, ("swim",)) == [DAYS[1:], DAYS]


def test_a_key_run_does_not_share_a_day_with_a_key_ride_and_starts_24_hours_after_it(
    tmp_path: Path,
) -> None:
    # No spacing rule. The ride, the harder, goes first: Monday 05:00. The run
    # cannot take Monday 18:00 (a ride and a run on one day), nor Tuesday 04:00,
    # 23 h after the ride's start, under 24; Tuesday 06:00 is 25 h after it.
    windows = {
        MONDAY: [window(time(5, 0), time(7, 0)), window(time(18, 0), time(20, 0))],
        TUESDAY: [window(time(4, 0), time(5, 30)), window(time(6, 0), time(8, 0))],
    }
    loaded = three_sport_methodology(
        tmp_path, lambda data: set_rule(data, "min_hours_between_key_sessions")
    )
    a_ride = key_ride(MADE_ON, MADE_AT, load=60.0)
    a_run = run(day=MADE_ON, start=MADE_AT, key=True, category="high")

    answer = place([a_run, a_ride], context(loaded, windows=windows), sports=("bike", "run"))

    assert answer is not None
    assert [(one.sport, one.day, one.start) for one in answer] == [
        ("bike", MONDAY, time(5, 0)),
        ("run", TUESDAY, time(6, 0)),
    ]


def test_a_key_swim_goes_to_a_window_that_allows_only_the_swim(tmp_path: Path) -> None:
    # Monday's window names the bike and the run; Tuesday's the swim alone.
    windows = {
        MONDAY: [window(time(5, 0), time(7, 0), "bike", "run")],
        TUESDAY: [window(time(5, 0), time(7, 0), "swim")],
    }
    a_swim = swim(day=MADE_ON, start=MADE_AT, key=True, category="high")

    answer = place(
        [a_swim], context(three_sport_methodology(tmp_path), windows=windows), sports=THE_THREE
    )

    assert at(answer) == [(TUESDAY, time(5, 0))]


def test_the_long_runs_day_is_left_free_of_a_key_run_when_the_week_allows(
    tmp_path: Path,
) -> None:
    # The long run on Monday, a window from 05:00 every day: a week of the run
    # leaves Monday free, Tuesday 05:00. A week of the bike alone does not read
    # the long run's day: its key ride goes to Monday 05:00.
    ctx = context(three_sport_methodology(tmp_path))
    long_run_on_monday = all_wishes(long_run="mon")
    a_run = run(day=MADE_ON, start=MADE_AT, key=True, category="high")

    assert at(place([a_run], ctx, long_run_on_monday, sports=("run",))) == [(TUESDAY, time(5, 0))]
    assert at(place([key()], ctx, long_run_on_monday)) == [(MONDAY, time(5, 0))]


def test_the_long_runs_day_is_used_when_nothing_else_holds_the_key_run(tmp_path: Path) -> None:
    windows = {MONDAY: [ALL_DAY]}
    ctx = context(three_sport_methodology(tmp_path), windows=windows)
    a_run = run(day=MADE_ON, start=MADE_AT, key=True, category="high")

    answer = place([a_run], ctx, all_wishes(long_run="mon"), sports=("run",))

    assert at(answer) == [(MONDAY, time(5, 0))]


# --- against the definition, on small made-up weeks --------------------------------------

SPACINGS = (None, 24, 36)
HARD_ROWS = (None, 1, 2)


class Files(dict[tuple[Any, Any], LoadedMethodology]):
    """The loaded files by their rules, shown short when an example fails."""

    def __repr__(self) -> str:
        return "Files(...)"


@pytest.fixture(scope="module")
def files(tmp_path_factory: pytest.TempPathFactory) -> Files:
    """The made-up file with each spacing and hard-day rule, none for no rule."""
    loaded = Files()
    for spacing in SPACINGS:
        for hard_row in HARD_ROWS:
            data = document()
            data["key_sessions"]["per_week"]["max"] = 3
            data["key_sessions"]["per_sport_max"]["bike"] = 3
            set_rule(data, "min_hours_between_key_sessions", spacing)
            set_rule(data, "max_hard_days_in_row", hard_row)
            directory = tmp_path_factory.mktemp("schedule")
            loaded[(spacing, hard_row)] = load_file(write(directory, data))
    return loaded


MORNINGS = (window(time(6, 0), time(7, 0)), window(time(6, 0), time(8, 0), "bike"))
EVENINGS = (window(time(18, 0), time(19, 0), "run"), window(time(18, 0), time(20, 0)))


@dataclass(frozen=True)
class Request:
    """A small request, drawn as plain values so that a failing example reads short.

    `keys` holds each key session as (load, hours); `windows` each day's
    morning and evening as an index into `MORNINGS` and `EVENINGS`, or None.
    """

    keys: tuple[tuple[float, int], ...]
    windows: tuple[tuple[int | None, int | None], ...]
    rules: tuple[int | None, int | None]
    limit: int
    planned_days: int
    sunday_before: bool
    rest_day: Any
    long_ride_day: Any

    def sessions(self) -> list[PlannedSession]:
        return [key(load=load, seconds=hours * HOUR) for load, hours in self.keys]

    def context(self, files: Mapping[tuple[Any, Any], LoadedMethodology]) -> WeekContext:
        windows = {
            day: [
                *([MORNINGS[morning]] if morning is not None else []),
                *([EVENINGS[evening]] if evening is not None else []),
            ]
            for day, (morning, evening) in zip(DAYS, self.windows, strict=True)
        }
        before = [replace(key(), day=BEFORE[6], start=time(20, 0))] if self.sunday_before else []
        return context(
            files[self.rules],
            windows=windows,
            limits=Limits(max_sessions_per_day=self.limit, weekly_minutes_max=None),
            before=before,
            planned_days=self.planned_days,
        )


slot = st.sampled_from((None, 0, 1, 1))
requests = st.builds(
    Request,
    keys=st.lists(
        st.tuples(st.sampled_from((40.0, 60.0, 80.0)), st.integers(1, 2)), min_size=1, max_size=3
    ).map(tuple),
    windows=st.lists(st.tuples(slot, slot), min_size=7, max_size=7).map(tuple),
    rules=st.tuples(st.sampled_from(SPACINGS), st.sampled_from(HARD_ROWS)),
    limit=st.integers(1, 2),
    # Most weeks plan all seven days, as every week but an event's.
    planned_days=st.sampled_from((7, 7, 7, 6, 4, 2, 0)),
    sunday_before=st.booleans(),
    rest_day=st.none() | st.sampled_from(WEEKDAYS),
    long_ride_day=st.none() | st.sampled_from(WEEKDAYS),
)


def days_of_passes(ctx: WeekContext, preferences: Preferences) -> list[list[date]]:
    """The days each pass may use: without the rest day and the long ride's day, without
    the rest day, then every planned day. A pass like the one before is kept here,
    so that the search skipping it is shown to change nothing."""
    planned = DAYS[: ctx.planned_days]

    def without(*left_out: str | None) -> list[date]:
        return [day for day in planned if WEEKDAYS[day.weekday()] not in left_out]

    rest, long = preferences.rest_day, preferences.long_ride_day
    return [without(rest, long), without(rest), planned]


def by_brute_force(
    keys: Sequence[PlannedSession], ctx: WeekContext, preferences: Preferences
) -> tuple[PlannedSession, ...] | None:
    """The definition, tried in full: the sessions hardest first, each assignment of
    distinct windows in the fixed order, the first whose complete week fits and
    passes the judge, in time order."""
    ordered = sorted(keys, key=lambda one: -one.load)
    for days in days_of_passes(ctx, preferences):
        places = [
            (day, one)
            for day in days
            for one in sorted(ctx.windows.get(day, ()), key=lambda w: (w.start, w.end))
        ]
        for chosen in permutations(range(len(places)), len(ordered)):
            week = []
            for session, index in zip(ordered, chosen, strict=True):
                day, held = places[index]
                week.append(replace(session, day=day, start=held.start))
            if not all(
                fits(one, places[index][1]) for one, index in zip(week, chosen, strict=True)
            ):
                continue
            if clean(week, ctx):
                return tuple(sorted(week, key=lambda one: (one.day, one.start)))
    return None


def fits(session: PlannedSession, held: Window) -> bool:
    end = held.end.hour * HOUR + held.end.minute * 60
    allowed = held.sports is None or session.sport in held.sports
    return allowed and session.end_seconds <= end


@given(drawn=requests)
def test_the_answer_is_the_first_placement_in_the_fixed_order(files: Files, drawn: Request) -> None:
    ctx = drawn.context(files)
    keys = drawn.sessions()
    preferences = wishes(drawn.rest_day, drawn.long_ride_day)

    assert place(keys, ctx, preferences) == by_brute_force(keys, ctx, preferences)
