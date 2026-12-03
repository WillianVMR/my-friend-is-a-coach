"""Where a week's easy rides go and how long each is: `app.planner.fill`.

The made-up file of `tests.methodology.documents` has two fill templates of the
bike: on the trainer by power, 45 min to 1 h 30 min, and outdoors by heart rate,
1 h to 3 h; and a long session's share of 0.4. The week runs from Monday 23 to
Sunday 29 November 2026 (`tests.validation.weeks`). Every expected slot and
length is worked out by hand beside it, in minutes; a length of m minutes is
m x 60 seconds.
"""

from collections.abc import Mapping, Sequence
from datetime import date, time
from pathlib import Path
from typing import Any

import pytest

from app.athlete.availability import Limits, Window
from app.athlete.preferences import Preferences
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import Methodology
from app.planner.fill import Slot, fill_slots
from app.planner.model import PlannedSession, Snapshot
from tests.planner.plans import SNAPSHOT
from tests.validation.weeks import (
    DAYS,
    FRIDAY,
    MONDAY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
    key_ride,
    methodology,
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

    # The long ride is the largest of all, earliest day among equals: Monday's 90.
    # Then the days with neither a key session nor the long ride's slot: Monday
    # has both, so Wednesday 90, Thursday 75 and Friday 75 (equals, the earlier
    # day first), Tuesday 50. Nothing is left for the third part.
    assert described(found) == [
        (MONDAY, time(18, 0), TRAINER, 45, 90),
        (WEDNESDAY, time(6, 0), TRAINER, 45, 90),
        (THURSDAY, time(6, 0), TRAINER, 45, 75),
        (FRIDAY, time(6, 0), TRAINER, 45, 75),
        (TUESDAY, time(6, 0), TRAINER, 45, 50),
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
