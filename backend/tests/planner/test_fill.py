"""Where a week's easy rides go and how long each is: `app.planner.fill`.

The made-up file of `tests.methodology.documents` has two fill templates of the
bike: on the trainer by power, 45 min to 1 h 30 min, and outdoors by heart rate,
1 h to 3 h; and a long session's share of 0.4. The week runs from Monday 23 to
Sunday 29 November 2026 (`tests.validation.weeks`). Every expected slot and
length is worked out by hand beside it, in minutes; a length of m minutes is
m x 60 seconds.
"""

from collections.abc import Callable, Mapping, Sequence
from datetime import date, time
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.athlete.availability import Limits, Window
from app.athlete.preferences import Preferences
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import FillTemplate, Methodology, Sport
from app.planner.fill import STEP, Slot, allocate, fill_sessions, fill_slots, furthest_behind
from app.planner.model import PlannedSession, Snapshot
from tests.planner.plans import SNAPSHOT
from tests.validation.weeks import (
    DAYS,
    FRIDAY,
    HOUR,
    MONDAY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
    check,
    context,
    high,
    key_ride,
    low,
    methodology,
    planned,
    ride,
)

MINUTE = 60

TRAINER = "bike_made_up_easy_trainer"
OUTDOOR = "bike_made_up_easy_outdoor"

ON_THE_TRAINER = Preferences(long_ride_day=None, rest_day=None, easy_rides="trainer")
OUTDOORS = Preferences(long_ride_day=None, rest_day=None, easy_rides="outdoor")

TWO_A_DAY = Limits(max_sessions_per_day=2, weekly_minutes_max=None)
ONE_A_DAY = Limits(max_sessions_per_day=1, weekly_minutes_max=None)


@pytest.fixture(scope="module")
def phase(tmp_path_factory: pytest.TempPathFactory) -> Methodology:
    """The merged view of the build phase of the made-up file, which it does not override."""
    loaded: LoadedMethodology = methodology(tmp_path_factory.mktemp("made_up"))
    return loaded.phase("build")


def window(start: time, end: time, *sports: str) -> Window:
    return Window(start=start, end=end, sports=sports or None)


def slots_of(
    phase: Methodology,
    windows: Mapping[date, Sequence[Window]],
    *,
    days: Sequence[date] = DAYS,
    keys: Sequence[PlannedSession] = (),
    limits: Limits = TWO_A_DAY,
    preferences: Preferences = ON_THE_TRAINER,
    snapshot: Snapshot = SNAPSHOT,
) -> tuple[Slot, ...]:
    return fill_slots(
        phase=phase,
        days=days,
        windows=windows,
        keys=keys,
        limits=limits,
        preferences=preferences,
        snapshot=snapshot,
    )


def described(found: Sequence[Slot]) -> list[tuple[date, time, str, int, int]]:
    """Each slot as (day, start of its window, template, least, most), least and most in
    minutes."""
    return [
        (one.day, one.window.start, one.template.id, one.least // MINUTE, one.most // MINUTE)
        for one in found
    ]


# --- which windows ---------------------------------------------------------------------------


def test_a_window_shorter_than_every_templates_least_is_no_slot(phase: Methodology) -> None:
    # 40 min: under the trainer's least of 45 min and the outdoor one's of 1 h.
    found = slots_of(phase, {MONDAY: [window(time(6, 0), time(6, 40))]})

    assert found == ()


def test_a_window_of_exactly_the_least_is_a_slot(phase: Methodology) -> None:
    # 45 min, the trainer's least: least 45, most the lower of 45 and 90, 45.
    found = slots_of(phase, {MONDAY: [window(time(6, 0), time(6, 45))]})

    assert described(found) == [(MONDAY, time(6, 0), TRAINER, 45, 45)]


def test_the_least_rounds_up_and_the_most_down_to_five_minutes(tmp_path: Path) -> None:
    def odd_bounds(data: dict[str, Any]) -> None:
        trainer = data["fill_sessions"]["templates"][0]
        trainer["duration"] = {"min": "47m", "max": "1h58m"}

    odd = methodology(tmp_path, odd_bounds).phase("build")
    found = slots_of(
        odd,
        {
            # 2 h: the most is the lower of 120 and 118, 118, down to 115.
            MONDAY: [window(time(6, 0), time(8, 0))],
            # 1 h 13 min: the lower of 73 and 118, 73, down to 70.
            TUESDAY: [window(time(6, 0), time(7, 13))],
        },
    )

    # The least, 47, up to 50.
    assert described(found) == [
        (MONDAY, time(6, 0), TRAINER, 50, 115),
        (TUESDAY, time(6, 0), TRAINER, 50, 70),
    ]


def test_a_window_that_names_only_another_sport_is_no_slot(phase: Methodology) -> None:
    found = slots_of(
        phase,
        {
            MONDAY: [window(time(6, 0), time(8, 0), "run")],
            # Names the bike among others: 2 h, most the lower of 120 and 90.
            TUESDAY: [window(time(6, 0), time(8, 0), "run", "bike")],
        },
    )

    assert described(found) == [(TUESDAY, time(6, 0), TRAINER, 45, 90)]


def test_a_window_that_holds_a_key_session_is_no_slot_and_the_days_other_is(
    phase: Methodology,
) -> None:
    found = slots_of(
        phase,
        {WEDNESDAY: [window(time(6, 0), time(8, 0)), window(time(18, 0), time(19, 0))]},
        # A key session starts when the first window starts: it sits in it.
        keys=[key_ride(WEDNESDAY, time(6, 0))],
    )

    # The 18:00 window, 1 h: least 45, most 60. Two sessions a day: the key and it.
    assert described(found) == [(WEDNESDAY, time(18, 0), TRAINER, 45, 60)]


def test_the_rest_day_holds_no_slot_even_as_the_only_day_with_a_window(
    phase: Methodology,
) -> None:
    resting_wednesday = Preferences(long_ride_day=None, rest_day="wed", easy_rides="trainer")

    found = slots_of(
        phase, {WEDNESDAY: [window(time(6, 0), time(8, 0))]}, preferences=resting_wednesday
    )

    assert found == ()


def test_the_windows_of_a_day_that_is_not_planned_are_not_read(phase: Methodology) -> None:
    found = slots_of(
        phase,
        {
            MONDAY: [window(time(6, 0), time(7, 0))],
            WEDNESDAY: [window(time(6, 0), time(8, 0))],
        },
        days=[MONDAY, TUESDAY],
    )

    # Monday's 1 h only: least 45, most 60.
    assert described(found) == [(MONDAY, time(6, 0), TRAINER, 45, 60)]


# --- which template --------------------------------------------------------------------------


def test_the_preferred_environment_where_it_fits(phase: Methodology) -> None:
    two_hours = {MONDAY: [window(time(6, 0), time(8, 0))]}

    # The trainer: least 45, most the lower of 120 and 90.
    assert described(slots_of(phase, two_hours)) == [(MONDAY, time(6, 0), TRAINER, 45, 90)]
    # Outdoors: least 60, most the lower of 120 and 180.
    assert described(slots_of(phase, two_hours, preferences=OUTDOORS)) == [
        (MONDAY, time(6, 0), OUTDOOR, 60, 120)
    ]


def test_the_other_environment_where_the_preferred_ones_least_does_not_fit(
    phase: Methodology,
) -> None:
    # 50 min: under the outdoor least of 60; the trainer's least 45, most 50.
    found = slots_of(phase, {MONDAY: [window(time(6, 0), time(6, 50))]}, preferences=OUTDOORS)

    assert described(found) == [(MONDAY, time(6, 0), TRAINER, 45, 50)]


def test_a_template_the_snapshot_cannot_resolve_is_passed_over(phase: Methodology) -> None:
    # No LTHR: the outdoor template, by heart rate, cannot be made; the trainer's,
    # least 45 and most the lower of 120 and 90, can.
    found = slots_of(
        phase,
        {MONDAY: [window(time(6, 0), time(8, 0))]},
        preferences=OUTDOORS,
        snapshot=Snapshot(ftp=250.0, lthr=None),
    )

    assert described(found) == [(MONDAY, time(6, 0), TRAINER, 45, 90)]


def test_no_template_the_snapshot_can_resolve_gives_no_slot(phase: Methodology) -> None:
    found = slots_of(
        phase,
        {MONDAY: [window(time(6, 0), time(8, 0))]},
        snapshot=Snapshot(ftp=None, lthr=None),
    )

    assert found == ()


# --- how many a day --------------------------------------------------------------------------


def test_a_limit_of_one_leaves_no_slot_on_a_day_with_a_key_session(phase: Methodology) -> None:
    found = slots_of(
        phase,
        {
            WEDNESDAY: [window(time(6, 0), time(8, 0)), window(time(18, 0), time(19, 0))],
            # 1 h: least 45, most 60.
            THURSDAY: [window(time(6, 0), time(7, 0))],
        },
        keys=[key_ride(WEDNESDAY, time(6, 0))],
        limits=ONE_A_DAY,
    )

    # The lowest of the athlete's 1, the file's 2 and the default 2 is 1, and the
    # key session takes Wednesday's.
    assert described(found) == [(THURSDAY, time(6, 0), TRAINER, 45, 60)]


def test_a_limit_of_two_keeps_the_two_largest_of_three_free_windows(phase: Methodology) -> None:
    found = slots_of(
        phase,
        {
            MONDAY: [
                # 1 h 30 min: most 90.
                window(time(6, 0), time(7, 30)),
                # 50 min: most 50, the smallest, left out.
                window(time(12, 0), time(12, 50)),
                # 1 h 15 min: most 75.
                window(time(18, 0), time(19, 15)),
            ]
        },
    )

    # The 90 is the long ride's slot; the 75 comes after it, the day's second.
    assert described(found) == [
        (MONDAY, time(6, 0), TRAINER, 45, 90),
        (MONDAY, time(18, 0), TRAINER, 45, 75),
    ]


def test_among_equal_mosts_a_day_keeps_the_earliest_start(phase: Methodology) -> None:
    found = slots_of(
        phase,
        # Both 1 h, most 60; one a day.
        {MONDAY: [window(time(12, 0), time(13, 0)), window(time(18, 0), time(19, 0))]},
        limits=ONE_A_DAY,
    )

    assert described(found) == [(MONDAY, time(12, 0), TRAINER, 45, 60)]


# --- the order -------------------------------------------------------------------------------


def test_the_long_rides_day_comes_first_when_it_has_a_slot(phase: Methodology) -> None:
    long_on_friday = Preferences(long_ride_day="fri", rest_day=None, easy_rides="trainer")

    found = slots_of(
        phase,
        {
            # 2 h: most 90, the largest.
            MONDAY: [window(time(6, 0), time(8, 0))],
            # 1 h: most 60.
            FRIDAY: [window(time(6, 0), time(7, 0))],
        },
        preferences=long_on_friday,
    )

    assert described(found) == [
        (FRIDAY, time(6, 0), TRAINER, 45, 60),
        (MONDAY, time(6, 0), TRAINER, 45, 90),
    ]


def test_on_the_long_rides_day_its_largest_slot_and_the_earliest_among_equals(
    phase: Methodology,
) -> None:
    long_on_friday = Preferences(long_ride_day="fri", rest_day=None, easy_rides="trainer")

    found = slots_of(
        phase,
        {
            # 2 h: most 90, the largest of all, on another day.
            MONDAY: [window(time(6, 0), time(8, 0))],
            # Two of 1 h 30 min, most 90 each.
            FRIDAY: [window(time(6, 0), time(7, 30)), window(time(18, 0), time(19, 30))],
        },
        preferences=long_on_friday,
    )

    # Friday 06:00 first, the earlier of Friday's equals; then Monday's, the first
    # of a day without one; then Friday's second.
    assert described(found) == [
        (FRIDAY, time(6, 0), TRAINER, 45, 90),
        (MONDAY, time(6, 0), TRAINER, 45, 90),
        (FRIDAY, time(18, 0), TRAINER, 45, 90),
    ]


def test_without_a_slot_on_the_long_rides_day_the_largest_comes_first(
    phase: Methodology,
) -> None:
    long_on_friday = Preferences(long_ride_day="fri", rest_day=None, easy_rides="trainer")

    found = slots_of(
        phase,
        {
            # 1 h: most 60.
            MONDAY: [window(time(6, 0), time(7, 0))],
            # 2 h: most 90, the largest.
            TUESDAY: [window(time(6, 0), time(8, 0))],
        },
        preferences=long_on_friday,
    )

    assert described(found) == [
        (TUESDAY, time(6, 0), TRAINER, 45, 90),
        (MONDAY, time(6, 0), TRAINER, 45, 60),
    ]


def test_a_long_rides_day_that_is_not_planned_counts_as_none(phase: Methodology) -> None:
    long_on_friday = Preferences(long_ride_day="fri", rest_day=None, easy_rides="trainer")

    found = slots_of(
        phase,
        {
            # 1 h 15 min: most 75.
            MONDAY: [window(time(6, 0), time(7, 15))],
            # 2 h: most 90, but Friday is not planned and not read.
            FRIDAY: [window(time(6, 0), time(8, 0))],
            # 2 h: most 90, the largest of the planned days.
            THURSDAY: [window(time(6, 0), time(8, 0))],
        },
        days=DAYS[:4],
        preferences=long_on_friday,
    )

    assert described(found) == [
        (THURSDAY, time(6, 0), TRAINER, 45, 90),
        (MONDAY, time(6, 0), TRAINER, 45, 75),
    ]


def test_the_largest_ties_go_to_the_earliest_day_then_the_earliest_start(
    phase: Methodology,
) -> None:
    found = slots_of(
        phase,
        {
            # Every window 1 h 30 min, most 90.
            THURSDAY: [window(time(6, 0), time(7, 30))],
            TUESDAY: [window(time(18, 0), time(19, 30)), window(time(6, 0), time(7, 30))],
        },
    )

    # The long ride: Tuesday before Thursday, and 06:00 before 18:00. Then
    # Thursday, the first of a day without one; then Tuesday's second.
    assert described(found) == [
        (TUESDAY, time(6, 0), TRAINER, 45, 90),
        (THURSDAY, time(6, 0), TRAINER, 45, 90),
        (TUESDAY, time(18, 0), TRAINER, 45, 90),
    ]


def test_each_days_first_by_largest_then_earliest_day_and_key_days_after(
    phase: Methodology,
) -> None:
    found = slots_of(
        phase,
        {
            # The key session at 06:00, and a free 1 h 30 min: most 90.
            MONDAY: [window(time(6, 0), time(7, 0)), window(time(18, 0), time(19, 30))],
            # 50 min: most 50.
            TUESDAY: [window(time(6, 0), time(6, 50))],
            # 2 h: most 90, as large as Monday's free window.
            WEDNESDAY: [window(time(6, 0), time(8, 0))],
            # 1 h 15 min: most 75.
            THURSDAY: [window(time(6, 0), time(7, 15))],
            # 1 h 15 min: most 75, as Thursday's.
            FRIDAY: [window(time(6, 0), time(7, 15))],
        },
        keys=[key_ride(MONDAY, time(6, 0))],
    )

    # The long ride is the largest of all: Monday's 90 and Wednesday's 90 tie, and
    # among equals a day without a key session goes first, so Wednesday's. Then the
    # days with neither a key session nor the long ride's slot: Thursday 75 and
    # Friday 75 (equals, the earlier day first), Tuesday 50. Then what is left:
    # Monday 18:00's 90, after them though larger, on the key session's day.
    assert described(found) == [
        (WEDNESDAY, time(6, 0), TRAINER, 45, 90),
        (THURSDAY, time(6, 0), TRAINER, 45, 75),
        (FRIDAY, time(6, 0), TRAINER, 45, 75),
        (TUESDAY, time(6, 0), TRAINER, 45, 50),
        (MONDAY, time(18, 0), TRAINER, 45, 90),
    ]


def test_among_equal_largest_the_long_ride_goes_to_a_day_without_a_key_session(
    phase: Methodology,
) -> None:
    keys = [key_ride(MONDAY, time(6, 0))]

    equal = slots_of(
        phase,
        {
            # The key session at 06:00, and a free 1 h: most 60.
            MONDAY: [window(time(6, 0), time(7, 0)), window(time(18, 0), time(19, 0))],
            # 1 h: most 60, on a day without a key session.
            TUESDAY: [window(time(6, 0), time(7, 0))],
        },
        keys=keys,
    )
    # 60 and 60 tie: Tuesday, without a key session, before Monday, the earlier day.
    # Then no day has neither a key session nor the long ride's slot, and Monday's
    # 60 is what is left.
    assert described(equal) == [
        (TUESDAY, time(6, 0), TRAINER, 45, 60),
        (MONDAY, time(18, 0), TRAINER, 45, 60),
    ]

    longer = slots_of(
        phase,
        {
            # The free window five minutes longer, 1 h 5 min: most 65.
            MONDAY: [window(time(6, 0), time(7, 0)), window(time(18, 0), time(19, 5))],
            TUESDAY: [window(time(6, 0), time(7, 0))],
        },
        keys=keys,
    )
    # 65 is the largest, and only a tie looks at key sessions: Monday's. Then
    # Tuesday, a day with neither a key session nor the long ride's slot.
    assert described(longer) == [
        (MONDAY, time(18, 0), TRAINER, 45, 65),
        (TUESDAY, time(6, 0), TRAINER, 45, 60),
    ]


def test_a_day_with_a_key_session_comes_after_the_days_without(phase: Methodology) -> None:
    long_on_wednesday = Preferences(long_ride_day="wed", rest_day=None, easy_rides="trainer")

    found = slots_of(
        phase,
        {
            # The key session at 06:00, and a free 1 h 30 min: most 90.
            MONDAY: [window(time(6, 0), time(7, 0)), window(time(18, 0), time(19, 30))],
            # 1 h: most 60.
            TUESDAY: [window(time(6, 0), time(7, 0))],
            # 2 h: most 90, the long ride's day.
            WEDNESDAY: [window(time(6, 0), time(8, 0))],
        },
        keys=[key_ride(MONDAY, time(6, 0))],
        preferences=long_on_wednesday,
    )

    # Wednesday, the long ride; Tuesday, a day without a key session; Monday's
    # 90 last, though larger than Tuesday's 60.
    assert described(found) == [
        (WEDNESDAY, time(6, 0), TRAINER, 45, 90),
        (TUESDAY, time(6, 0), TRAINER, 45, 60),
        (MONDAY, time(18, 0), TRAINER, 45, 90),
    ]


def test_a_days_second_slot_comes_after_every_days_first(phase: Methodology) -> None:
    found = slots_of(
        phase,
        {
            # Two of 1 h 30 min: most 90 each.
            MONDAY: [window(time(6, 0), time(7, 30)), window(time(18, 0), time(19, 30))],
            # 1 h 15 min: most 75, and a second of 1 h: most 60.
            TUESDAY: [window(time(6, 0), time(7, 15)), window(time(18, 0), time(19, 0))],
            # 50 min: most 50.
            WEDNESDAY: [window(time(6, 0), time(6, 50))],
        },
    )

    # Monday 06:00 is the long ride (largest, earliest day, earliest start). Then
    # each other day's first: Tuesday 75, Wednesday 50. Then what is left by
    # largest: Monday 18:00 (90), Tuesday 18:00 (60), both after Wednesday's 50.
    assert described(found) == [
        (MONDAY, time(6, 0), TRAINER, 45, 90),
        (TUESDAY, time(6, 0), TRAINER, 45, 75),
        (WEDNESDAY, time(6, 0), TRAINER, 45, 50),
        (MONDAY, time(18, 0), TRAINER, 45, 90),
        (TUESDAY, time(18, 0), TRAINER, 45, 60),
    ]


def test_what_is_left_ties_go_to_the_earliest_day(phase: Methodology) -> None:
    found = slots_of(
        phase,
        {
            # 1 h 30 min (most 90) and 1 h (most 60) on each.
            TUESDAY: [window(time(6, 0), time(7, 30)), window(time(12, 0), time(13, 0))],
            MONDAY: [window(time(6, 0), time(7, 30)), window(time(18, 0), time(19, 0))],
        },
    )

    # Monday 06:00, the long ride; Tuesday 06:00, the other day's first; then the
    # two of 60, Monday's before Tuesday's.
    assert described(found) == [
        (MONDAY, time(6, 0), TRAINER, 45, 90),
        (TUESDAY, time(6, 0), TRAINER, 45, 90),
        (MONDAY, time(18, 0), TRAINER, 45, 60),
        (TUESDAY, time(12, 0), TRAINER, 45, 60),
    ]


# --- laying out an amount of easy riding -----------------------------------------------------

# A template for the slots `allocate` is given: it reads only their least and most,
# which each test sets on its own.
ANY_TEMPLATE_ID = TRAINER


def slot(phase: Methodology, least: int, most: int, at: int = 0) -> Slot:
    """A slot of `least` to `most` minutes, on the week's day `at`, at 06:00."""
    (template,) = [one for one in phase.fill_sessions.templates if one.id == ANY_TEMPLATE_ID]
    return Slot(
        day=DAYS[at],
        window=window(time(6, 0), time(23, 0)),
        template=template,
        least=least * MINUTE,
        most=most * MINUTE,
    )


def lay_out(
    slots: Sequence[Slot],
    minutes: int,
    *,
    other_sessions: int = 0,
    other_minutes: int = 0,
    long_share: float | None = None,
) -> tuple[int, ...] | None:
    """`allocate` in minutes: the amount and the other sessions' time in, the lengths out."""
    found = allocate(
        slots,
        minutes * MINUTE,
        other_sessions=other_sessions,
        other_seconds=other_minutes * MINUTE,
        long_share=long_share,
    )
    if found is None:
        return None
    assert all(length % STEP == 0 for length in found)
    assert sum(found) == minutes * MINUTE
    return tuple(length // MINUTE for length in found)


def test_one_slot_holds_an_amount_within_its_least_and_most(phase: Methodology) -> None:
    two = [slot(phase, 45, 90), slot(phase, 45, 90, at=1)]

    # 60 is within 45 and 90: one ride.
    assert lay_out(two, 60) == (60,)
    # Both ends included.
    assert lay_out(two, 45) == (45,)
    assert lay_out(two, 90) == (90,)


def test_an_amount_under_the_first_slots_least_is_none(phase: Methodology) -> None:
    two = [slot(phase, 45, 90), slot(phase, 45, 90, at=1)]

    # One ride: 30 is under 45. Two: the first may take at most 30 - 45, under its least.
    assert lay_out(two, 30) is None


def test_an_amount_over_every_slot_together_is_none(phase: Methodology) -> None:
    two = [slot(phase, 45, 90), slot(phase, 45, 90, at=1)]

    # One ride: 185 is over 90. Two: the first takes the lower of 90 and 185 - 45,
    # 90; the second would take 95, over its 90.
    assert lay_out(two, 185) is None
    # 180, both full, is held.
    assert lay_out(two, 180) == (90, 90)


def test_two_slots_the_long_ride_full_and_the_rest_in_the_second(phase: Methodology) -> None:
    two = [slot(phase, 60, 180), slot(phase, 45, 90, at=1)]

    # One ride: 240 is over 180. Two: the first the lower of 180 and 240 - 45 = 195,
    # 180; the second its 45 and the 15 left, 60.
    assert lay_out(two, 240) == (180, 60)


def test_the_long_ride_is_shortened_so_that_the_second_gets_its_least(
    phase: Methodology,
) -> None:
    two = [slot(phase, 60, 180), slot(phase, 45, 90, at=1)]

    # One ride: 200 is over 180. Two: the first the lower of 180 and 200 - 45 = 155,
    # 155; the second its least, 45.
    assert lay_out(two, 200) == (155, 45)


def test_three_slots_the_rest_split_evenly(phase: Methodology) -> None:
    three = [slot(phase, 60, 120), slot(phase, 45, 90, at=1), slot(phase, 45, 90, at=2)]

    # One ride: 240 is over 120. Two: the first the lower of 120 and 240 - 45, 120;
    # the second would take 120, over its 90. Three: the first the lower of 120 and
    # 240 - 45 - 45 = 150, 120; the others 45 each and the 30 left in six steps of 5,
    # one each in turn: 60 and 60.
    assert lay_out(three, 240) == (120, 60, 60)


def test_a_remainder_of_one_step_goes_to_the_earlier_slot(phase: Methodology) -> None:
    three = [slot(phase, 60, 120), slot(phase, 45, 90, at=1), slot(phase, 45, 90, at=2)]

    # As above with 245: three rides, the first 120, the others 45 each and 35 left
    # in seven steps: four to the second and three to the third, 65 and 60.
    assert lay_out(three, 245) == (120, 65, 60)


def test_a_slot_at_its_most_while_the_others_take_more(phase: Methodology) -> None:
    three = [slot(phase, 60, 120), slot(phase, 45, 50, at=1), slot(phase, 45, 90, at=2)]

    # Two rides: the first the lower of 120 and 250 - 45, 120; the second would take
    # 130, over its 50. Three: the first the lower of 120 and 250 - 90 = 160, 120;
    # the others 45 each and 40 left in eight steps: the first to the second, the
    # earlier of two at 45, which is then at its most of 50; the seven others to the
    # third, 45 + 35 = 80.
    assert lay_out(three, 250) == (120, 50, 80)


def test_the_share_caps_every_ride_and_asks_for_more_rides(phase: Methodology) -> None:
    # A window that could hold all three hours, and a second.
    two = [slot(phase, 60, 180), slot(phase, 45, 90, at=1)]

    # Two key sessions of 60 min each and 180 of easy riding: 300 min in the week.
    # One ride: 3 sessions, and a share of 0.4 is checked from ceil(1 / 0.4) = 3, so
    # no ride may last more than 0.4 x 300 = 120; the window's 180 falls to 120,
    # under 180. Two rides: 4 sessions, the same cap; the first the lower of 120
    # and 180 - 45 = 135, 120; the second 45 and 15, 60.
    assert lay_out(two, 180, other_sessions=2, other_minutes=120, long_share=0.4) == (120, 60)


def test_the_share_cap_rounds_down_to_a_step(phase: Methodology) -> None:
    two = [slot(phase, 60, 180), slot(phase, 45, 90, at=1)]

    # Two key sessions of 125 min together and 180 of easy riding: 305 min. The cap
    # is 0.4 x 305 = 122, down to 120. Two rides: the first the lower of 120 and 135,
    # 120; the second 60.
    assert lay_out(two, 180, other_sessions=2, other_minutes=125, long_share=0.4) == (120, 60)


def test_a_share_a_hair_under_a_step_in_floating_point_holds_where_w_long_does(
    phase: Methodology,
) -> None:
    two = [slot(phase, 60, 300), slot(phase, 45, 90, at=1)]

    # One key session of 20 min and 330 of easy riding: 350 min, 21,000 seconds. A
    # share of 0.7 is checked from ceil(1 / 0.7) = 2 sessions. 0.7 x 21,000 is
    # 14,700 seconds, 245 min, on paper, and 14,699.999999999998 in floating point,
    # which W-LONG takes as 14,700 (within its allowance of 1e-9), so the cap is 245.
    # One ride: 330 is over 245. Two: the first the lower of 245 and 330 - 45 = 285,
    # 245; the second 85.
    assert lay_out(two, 330, other_sessions=1, other_minutes=20, long_share=0.7) == (245, 85)


def test_one_key_session_and_one_ride_leave_the_share_unchecked(phase: Methodology) -> None:
    two = [slot(phase, 60, 180), slot(phase, 45, 90, at=1)]

    # One ride makes 2 sessions, under the 3 from which 0.4 is checked: no cap, and
    # the one ride takes all 180.
    assert lay_out(two, 180, other_sessions=1, other_minutes=60, long_share=0.4) == (180,)


def test_too_few_sessions_for_the_share_leave_no_cap(phase: Methodology) -> None:
    two = [slot(phase, 60, 120), slot(phase, 45, 120, at=1)]

    # No key session. One ride: 240 is over 120. Two rides: 2 sessions, under 3, no
    # cap (0.4 x 240 = 96 would have held both under 120); the first the lower of
    # 120 and 240 - 45, 120; the second 120.
    assert lay_out(two, 240, long_share=0.4) == (120, 120)


def test_no_share_no_cap(phase: Methodology) -> None:
    two = [slot(phase, 60, 180), slot(phase, 45, 90, at=1)]

    # As in the test of the share, but without one: one ride of 180.
    assert lay_out(two, 180, other_sessions=2, other_minutes=120) == (180,)


def test_no_slot_holds_nothing(phase: Methodology) -> None:
    assert lay_out([], 60) is None


@pytest.mark.parametrize("seconds", [0, -STEP, STEP + 1, 450, True])
def test_an_amount_that_is_not_a_positive_multiple_of_five_minutes_is_refused(
    phase: Methodology, seconds: Any
) -> None:
    with pytest.raises(ValueError, match="multiple"):
        allocate([slot(phase, 45, 90)], seconds, other_sessions=0, other_seconds=0, long_share=None)


# --- what allocate lays out, judged by W-LONG ------------------------------------------------

# Shares a made-up file is loaded with, each checked from ceil(1 / share) sessions:
# 4, 4, 3, 2 and 2.
SHARES = (0.25, 0.3, 0.4, 0.5, 0.7)


@pytest.fixture(scope="module")
def with_share(tmp_path_factory: pytest.TempPathFactory) -> dict[float, LoadedMethodology]:
    """The made-up file loaded once with each of `SHARES` as the bike's long session share."""

    def sharing(share: float) -> Callable[[dict[str, Any]], None]:
        def change(data: dict[str, Any]) -> None:
            data["fill_sessions"]["long_session"] = {"bike": {"max_share_of_week": share}}

        return change

    return {
        share: methodology(tmp_path_factory.mktemp("share"), sharing(share)) for share in SHARES
    }


@st.composite
def requests(draw: st.DrawFn) -> tuple[float, list[int], list[tuple[int, int]], int]:
    """A share, the key sessions' seconds, the slots' (least, most) in minutes, and an amount
    in seconds."""
    share = draw(st.sampled_from(SHARES))
    keys = draw(st.lists(st.integers(20 * MINUTE, 3 * HOUR), max_size=3))
    bounds = draw(
        st.lists(
            st.tuples(st.integers(9, 18), st.integers(0, 50)).map(
                # Least 45 to 90 min, most from it to 250 min more, in steps of 5.
                lambda pair: (pair[0] * 5, (pair[0] + pair[1]) * 5)
            ),
            min_size=1,
            max_size=5,
        )
    )
    seconds = draw(st.integers(1, 100)) * STEP
    return share, keys, bounds, seconds


def long_violations(
    loaded: LoadedMethodology, keys: Sequence[int], lengths: Sequence[int]
) -> list[tuple[Any, ...]]:
    """W-LONG's violations of a week of the key sessions and easy rides of these seconds."""
    sessions = [
        ride(high(seconds), day=WEDNESDAY, start=time(at, 0), key=True, category="high")
        for at, seconds in enumerate(keys)
    ] + [ride(low(seconds), day=THURSDAY, start=time(at, 0)) for at, seconds in enumerate(lengths)]
    week = planned(*sessions)
    return check(week, context(loaded), "W-LONG")


@settings(max_examples=200, deadline=None)
@given(requests())
def test_allocate_never_breaks_w_long_and_is_never_held_under_it(
    with_share: dict[float, LoadedMethodology],
    phase: Methodology,
    request: tuple[float, list[int], list[tuple[int, int]], int],
) -> None:
    share, keys, bounds, seconds = request
    slots = [slot(phase, least, most, at=at) for at, (least, most) in enumerate(bounds)]
    found = allocate(
        slots, seconds, other_sessions=len(keys), other_seconds=sum(keys), long_share=share
    )
    if found is None:
        return
    assert sum(found) == seconds
    for length, one in zip(found, slots, strict=False):
        assert one.least <= length <= one.most
        assert length % STEP == 0
    loaded = with_share[share]
    assert long_violations(loaded, keys, found) == []
    # The long ride is as long as it may be: when it is under its slot's most and
    # the others hold more than their leasts, one step more for it and one less for
    # another ride is a week W-LONG refuses.
    first, *others = found
    room = [at for at, length in enumerate(others, 1) if length > slots[at].least]
    if first < slots[0].most and room:
        longer = [first + STEP, *others]
        longer[room[0]] -= STEP
        assert long_violations(loaded, keys, longer) != []


# --- the sessions ----------------------------------------------------------------------------

TOLERANCE = 1e-9  # as in test_load: the load carries the float error of a rolling sum


def template_of(phase: Methodology, template_id: str) -> FillTemplate:
    (found,) = [one for one in phase.fill_sessions.templates if one.id == template_id]
    return found


def two_slots(phase: Methodology) -> list[Slot]:
    """Tuesday 07:00 to 10:00 outdoors, Thursday 18:30 to 20:00 on the trainer."""
    return [
        Slot(
            day=TUESDAY,
            window=window(time(7, 0), time(10, 0)),
            template=template_of(phase, OUTDOOR),
            least=60 * MINUTE,
            most=180 * MINUTE,
        ),
        Slot(
            day=THURSDAY,
            window=window(time(18, 30), time(20, 0)),
            template=template_of(phase, TRAINER),
            least=45 * MINUTE,
            most=90 * MINUTE,
        ),
    ]


def test_each_session_takes_its_slots_day_start_template_and_length(
    phase: Methodology,
) -> None:
    long, easy = fill_sessions(two_slots(phase), [2 * HOUR, HOUR], SNAPSHOT)

    assert (long.day, long.start, long.template_id, long.seconds) == (
        TUESDAY,
        time(7, 0),
        OUTDOOR,
        2 * HOUR,
    )
    assert (long.environment, long.key, long.reason) == ("outdoor", False, "long")
    # 2 h at the middle of the power equivalent [0.55, 0.7], 0.625:
    # 2 x 0.625^2 x 100 = 2 x 0.390625 x 100 = 78.125.
    assert long.load == pytest.approx(78.125, rel=TOLERANCE)

    assert (easy.day, easy.start, easy.template_id, easy.seconds) == (
        THURSDAY,
        time(18, 30),
        TRAINER,
        HOUR,
    )
    assert (easy.environment, easy.key, easy.reason) == ("trainer", False, "fill")
    # 1 h at the middle of [0.5, 0.7], 0.6: 1 x 0.36 x 100 = 36.0.
    assert easy.load == pytest.approx(36.0, rel=TOLERANCE)
    assert long.snapshot == easy.snapshot == SNAPSHOT


def test_a_weeks_only_easy_ride_is_not_its_long_ride(phase: Methodology) -> None:
    (only_one,) = fill_sessions(two_slots(phase), [2 * HOUR], SNAPSHOT)

    assert (only_one.day, only_one.seconds, only_one.reason) == (TUESDAY, 2 * HOUR, "fill")


def test_no_length_no_session(phase: Methodology) -> None:
    assert fill_sessions(two_slots(phase), [], SNAPSHOT) == ()


def test_more_lengths_than_slots_are_refused(phase: Methodology) -> None:
    with pytest.raises(ValueError, match="slot"):
        fill_sessions(two_slots(phase), [HOUR, HOUR, HOUR], SNAPSHOT)


# --- a long session asked by a week brief (the week brief, stage 3) --------------------------


def lay_out_long(
    slots: Sequence[Slot],
    minutes: int,
    long_minutes: int,
    *,
    other_sessions: int = 0,
    other_minutes: int = 0,
    long_share: float | None = None,
    at_least: int = 1,
) -> tuple[int, ...] | None:
    """`allocate` in minutes with the first slot's length asked."""
    found = allocate(
        slots,
        minutes * MINUTE,
        other_sessions=other_sessions,
        other_seconds=other_minutes * MINUTE,
        long_share=long_share,
        at_least=at_least,
        first=long_minutes * MINUTE,
    )
    if found is None:
        return None
    assert sum(found) == minutes * MINUTE
    assert found[0] == long_minutes * MINUTE
    return tuple(length // MINUTE for length in found)


def test_a_long_ride_asked_at_its_slots_least(phase: Methodology) -> None:
    two = [slot(phase, 60, 180), slot(phase, 45, 90, at=1)]

    # One ride: the amount is the 60 asked.
    assert lay_out_long(two, 60, 60) == (60,)
    # 150: one ride would be 150, not 60; two: 60, the second its 45 and the 45
    # left, 90, its most.
    assert lay_out_long(two, 150, 60) == (60, 90)
    # 155: the second would take 95, over its 90.
    assert lay_out_long(two, 155, 60) is None


def test_a_long_ride_asked_at_its_slots_most(phase: Methodology) -> None:
    two = [slot(phase, 60, 180), slot(phase, 45, 90, at=1)]

    # Two rides: 180, the second its 45 and the 15 left, 60.
    assert lay_out_long(two, 240, 180) == (180, 60)
    # 200: 180 leaves 20, under the second's least of 45.
    assert lay_out_long(two, 200, 180) is None


def test_a_long_ride_asked_under_or_over_its_slot_is_none(phase: Methodology) -> None:
    two = [slot(phase, 60, 180), slot(phase, 45, 90, at=1)]

    # 55 is under the first slot's 60, and 185 over its 180, at every n.
    assert lay_out_long(two, 55, 55) is None
    assert lay_out_long(two, 120, 55) is None
    assert lay_out_long(two, 185, 185) is None
    assert lay_out_long(two, 240, 185) is None


def test_a_long_ride_over_the_share_at_one_amount_is_allowed_at_a_larger_one(
    phase: Methodology,
) -> None:
    three = [slot(phase, 60, 300), slot(phase, 45, 90, at=1), slot(phase, 45, 90, at=2)]

    # Two key sessions of 60 each, a share of 0.4, checked from 3 sessions: every n.
    # 165 of easy riding: 0.4 x (120 + 165) = 114, down to 110, under the 120
    # asked, at every n.
    assert (
        lay_out_long(three, 165, 120, other_sessions=2, other_minutes=120, long_share=0.4) is None
    )
    # 180: 0.4 x 300 = 120 holds it. One ride would be 180; two: 120, the second its
    # 45 and the 15 left, 60.
    assert lay_out_long(three, 180, 120, other_sessions=2, other_minutes=120, long_share=0.4) == (
        120,
        60,
    )


def test_one_slot_holds_only_the_long_ride_asked(phase: Methodology) -> None:
    one = [slot(phase, 60, 180)]

    assert lay_out_long(one, 120, 120) == (120,)
    assert lay_out_long(one, 150, 120) is None


def test_a_long_ride_asked_with_a_least_of_slots(phase: Methodology) -> None:
    two = [slot(phase, 60, 180), slot(phase, 45, 90, at=1)]

    # At least two slots: 60 and the second's 45, 105.
    assert lay_out_long(two, 105, 60, at_least=2) == (60, 45)
    # 60 alone is one slot, under the least of two: 60 leaves the second nothing.
    assert lay_out_long(two, 60, 60, at_least=2) is None


@pytest.mark.parametrize("first", [0, -STEP, STEP + 1, 450, True])
def test_a_long_session_asked_that_is_not_a_positive_multiple_of_five_minutes_is_refused(
    phase: Methodology, first: Any
) -> None:
    with pytest.raises(ValueError, match="long session asked"):
        allocate(
            [slot(phase, 45, 90)],
            STEP * 12,
            other_sessions=0,
            other_seconds=0,
            long_share=None,
            first=first,
        )


# Shares that turn today's order round: the swim's the largest, the bike's the least.
REVERSED: dict[Sport, Fraction] = {
    "bike": Fraction(1, 5),
    "run": Fraction(3, 10),
    "swim": Fraction(1, 2),
}


def test_a_brief_split_turns_which_sport_is_furthest_behind() -> None:
    # 2,000 seconds each. With 0.5, 0.3 and 0.2: 4,000, 6,666.7 and 10,000, the
    # bike. With 0.2, 0.3 and 0.5: 10,000, 6,666.7 and 4,000, the swim.
    seconds: dict[Any, int] = {"bike": 2_000, "run": 2_000, "swim": 2_000}

    assert furthest_behind(seconds, ("bike", "run", "swim")) == "bike"
    assert furthest_behind(seconds, ("bike", "run", "swim"), REVERSED) == "swim"
    # Among the bike and the run: 10,000 and 6,666.7, the run.
    assert furthest_behind(seconds, ("bike", "run"), REVERSED) == "run"


def test_a_tie_under_a_split_still_goes_to_the_earlier_sport() -> None:
    # 1,000 / 0.2 = 1,500 / 0.3 = 2,500 / 0.5 = 5,000.
    seconds: dict[Any, int] = {"bike": 1_000, "run": 1_500, "swim": 2_500}

    assert furthest_behind(seconds, ("bike", "run", "swim"), REVERSED) == "bike"


def test_a_split_missing_a_sport_or_giving_one_nothing_is_a_value_error() -> None:
    bike_alone: dict[Sport, Fraction] = {"bike": Fraction(1)}
    nothing: dict[Sport, Fraction] = {"bike": Fraction(1), "run": Fraction(0)}
    with pytest.raises(ValueError, match="share above 0"):
        furthest_behind({}, ("bike", "swim"), bike_alone)
    with pytest.raises(ValueError, match="share above 0"):
        furthest_behind({}, ("bike", "run"), nothing)
