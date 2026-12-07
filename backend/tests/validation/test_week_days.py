"""The week's checks across days: W-SPACING, W-HARDROW, W-CROSS (spec 11.1).

The made-up file holds at most 2 hard days in a row and at least 36 hours
between key sessions, unless a test changes it. W-CROSS reads no rule of the
file: its least of 24 hours between a key ride and a key run is spec 10.4's.
Every number is made up.
"""

from datetime import time
from pathlib import Path
from typing import Any

from app.methodology.loader import LoadedMethodology
from app.validation.week import NEVER_ON_ONE_DAY, after_a_long_ride
from tests.validation.weeks import (
    BEFORE,
    DAYS,
    FRIDAY,
    MONDAY,
    SATURDAY,
    SUNDAY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
    check,
    context,
    high,
    key_ride,
    low,
    methodology,
    moderate,
    planned,
    ride,
    run,
    set_rule,
    swim,
)

# --- W-SPACING --------------------------------------------------------------------------


def spaced(tmp_path: Path, hours: int = 48) -> LoadedMethodology:
    return methodology(
        tmp_path, lambda data: set_rule(data, "min_hours_between_key_sessions", hours)
    )


def test_key_sessions_48_hours_apart_pass_a_minimum_of_48(tmp_path: Path) -> None:
    # Tuesday 18:00 to Thursday 18:00: 48 h.
    week = planned(key_ride(TUESDAY, time(18, 0)), key_ride(THURSDAY, time(18, 0)))

    assert check(week, context(spaced(tmp_path)), "W-SPACING") == []


def test_key_sessions_closer_than_the_minimum_fail_at_the_later(tmp_path: Path) -> None:
    # Tuesday 18:00 to Thursday 16:00: 48 - 2 = 46 h, under 48.
    week = planned(key_ride(TUESDAY, time(18, 0)), key_ride(THURSDAY, time(16, 0)))

    assert check(week, context(spaced(tmp_path)), "W-SPACING") == [
        ("too_close", THURSDAY, time(16, 0), 46, 48)
    ]


def test_hours_count_start_to_start_whatever_the_first_sessions_length(tmp_path: Path) -> None:
    # A three-hour key session on Tuesday at 18:00 and one on Thursday at 18:00:
    # still 48 h between the starts.
    long_one = ride(high(3 * 3_600), day=TUESDAY, start=time(18, 0), key=True, category="high")
    week = planned(long_one, key_ride(THURSDAY, time(18, 0)))

    assert check(week, context(spaced(tmp_path)), "W-SPACING") == []


def test_a_pair_across_the_week_before_is_checked(tmp_path: Path) -> None:
    # Sunday 22 at 18:00 to Monday 23 at 10:00: 16 h, under 48.
    before = [key_ride(BEFORE[6], time(18, 0))]
    week = planned(key_ride(MONDAY, time(10, 0)), key_ride(THURSDAY, time(18, 0)))

    assert check(week, context(spaced(tmp_path), before=before), "W-SPACING") == [
        ("too_close", MONDAY, time(10, 0), 16, 48)
    ]


def test_a_pair_wholly_in_the_week_before_is_not_reported(tmp_path: Path) -> None:
    # Friday 20 and Saturday 21, both at 18:00: 24 h apart, in the week before.
    # Saturday 21 at 18:00 to Wednesday 25 at 18:00 is 96 h.
    before = [key_ride(BEFORE[4], time(18, 0)), key_ride(BEFORE[5], time(18, 0))]
    week = planned(key_ride(WEDNESDAY, time(18, 0)))

    assert check(week, context(spaced(tmp_path), before=before), "W-SPACING") == []


def test_a_session_of_the_week_before_dated_in_the_week_is_not_read(tmp_path: Path) -> None:
    # Spec 11.1: `before` holds the week before; a session in it dated Monday 23
    # or later is ignored. Read, a key session on Monday 23 at 08:00 would be
    # 10:00 - 08:00 = 2 h before the week's Monday session, under 48.
    before = [key_ride(MONDAY, time(8, 0))]
    week = planned(key_ride(MONDAY, time(10, 0)), key_ride(THURSDAY, time(18, 0)))

    assert check(week, context(spaced(tmp_path), before=before), "W-SPACING") == []


def test_only_neighbours_are_measured(tmp_path: Path) -> None:
    # Monday 06:00, Tuesday 06:00, Wednesday 06:00 at 36 h: Monday to Tuesday is
    # 24 h and Tuesday to Wednesday 24 h, each reported at the later session.
    week = planned(key_ride(MONDAY), key_ride(TUESDAY), key_ride(WEDNESDAY))

    assert check(week, context(spaced(tmp_path, 36)), "W-SPACING") == [
        ("too_close", TUESDAY, time(6, 0), 24, 36),
        ("too_close", WEDNESDAY, time(6, 0), 24, 36),
    ]


def test_sessions_that_are_not_key_are_not_spaced(tmp_path: Path) -> None:
    week = planned(key_ride(MONDAY), ride(moderate(), day=MONDAY, start=time(18, 0)))

    assert check(week, context(spaced(tmp_path)), "W-SPACING") == []


def test_a_phase_that_does_not_name_the_rule_checks_nothing(tmp_path: Path) -> None:
    loaded = methodology(tmp_path, lambda data: set_rule(data, "min_hours_between_key_sessions"))
    week = planned(key_ride(TUESDAY, time(6, 0)), key_ride(TUESDAY, time(18, 0)))

    assert check(week, context(loaded), "W-SPACING") == []


# --- W-HARDROW --------------------------------------------------------------------------


def hard(day: Any) -> Any:
    return ride(high(), day=day, key=True, category="high")


def easy(day: Any) -> Any:
    return ride(low(), day=day)


def test_two_hard_days_in_a_row_pass_a_maximum_of_two(tmp_path: Path) -> None:
    week = planned(hard(MONDAY), hard(TUESDAY), easy(WEDNESDAY), hard(THURSDAY), hard(FRIDAY))

    assert check(week, context(methodology(tmp_path)), "W-HARDROW") == []


def test_a_run_longer_than_the_maximum_is_reported_once_at_its_first_day_beyond(
    tmp_path: Path,
) -> None:
    # Monday to Thursday hard: a run of 4 over 2, reported at its third day, Wednesday.
    week = planned(hard(MONDAY), hard(TUESDAY), hard(WEDNESDAY), hard(THURSDAY))

    assert check(week, context(methodology(tmp_path)), "W-HARDROW") == [
        ("too_many_in_row", WEDNESDAY, None, 4, 2)
    ]


def test_two_runs_are_reported_each_once(tmp_path: Path) -> None:
    # Monday to Wednesday (3) and Friday to Sunday (3).
    week = planned(
        *(hard(day) for day in (MONDAY, TUESDAY, WEDNESDAY, FRIDAY, SATURDAY, SUNDAY)),
        easy(THURSDAY),
    )

    assert check(week, context(methodology(tmp_path)), "W-HARDROW") == [
        ("too_many_in_row", WEDNESDAY, None, 3, 2),
        ("too_many_in_row", SUNDAY, None, 3, 2),
    ]


def test_a_run_that_starts_in_the_week_before_counts_its_days(tmp_path: Path) -> None:
    # Saturday 21 and Sunday 22 hard, then Monday: a run of 3, at Monday.
    before = [hard(BEFORE[5]), hard(BEFORE[6])]
    week = planned(hard(MONDAY), easy(TUESDAY))

    assert check(week, context(methodology(tmp_path), before=before), "W-HARDROW") == [
        ("too_many_in_row", MONDAY, None, 3, 2)
    ]


def test_a_run_already_too_long_before_the_week_is_reported_at_its_first_day_in_it(
    tmp_path: Path,
) -> None:
    # Friday 20 to Monday 23 hard: a run of 4, whose days beyond 2 are Sunday 22
    # and Monday 23; the first of them in the week is Monday.
    before = [hard(BEFORE[4]), hard(BEFORE[5]), hard(BEFORE[6])]
    week = planned(hard(MONDAY))

    assert check(week, context(methodology(tmp_path), before=before), "W-HARDROW") == [
        ("too_many_in_row", MONDAY, None, 4, 2)
    ]


def test_a_run_wholly_in_the_week_before_is_not_reported(tmp_path: Path) -> None:
    before = [hard(BEFORE[3]), hard(BEFORE[4]), hard(BEFORE[5])]
    week = planned(easy(MONDAY), hard(TUESDAY))

    assert check(week, context(methodology(tmp_path), before=before), "W-HARDROW") == []


def test_a_hard_session_of_the_week_before_dated_in_the_week_is_not_read(tmp_path: Path) -> None:
    # Spec 11.1: hard sessions in `before` dated Tuesday 24 and Wednesday 25 are
    # ignored. Read, Monday to Wednesday would be a run of 3 over 2, reported
    # at Wednesday.
    before = [hard(TUESDAY), hard(WEDNESDAY)]
    week = planned(hard(MONDAY), easy(THURSDAY))

    assert check(week, context(methodology(tmp_path), before=before), "W-HARDROW") == []


def test_a_day_is_hard_through_any_moderate_second_of_a_session_that_is_not_key(
    tmp_path: Path,
) -> None:
    # Wednesday's only session is easy and not key, with five minutes at a
    # moderate target: hard. Monday to Wednesday is a run of 3.
    wednesday = ride(low(), moderate(300), low(), day=WEDNESDAY)
    week = planned(hard(MONDAY), hard(TUESDAY), wednesday)

    assert check(week, context(methodology(tmp_path)), "W-HARDROW") == [
        ("too_many_in_row", WEDNESDAY, None, 3, 2)
    ]


def test_a_day_of_only_low_time_is_not_hard_even_with_a_key_session(tmp_path: Path) -> None:
    # A key session at a low target is not hard.
    easy_key = ride(low(), day=WEDNESDAY, key=True)
    week = planned(hard(MONDAY), hard(TUESDAY), easy_key, hard(THURSDAY), hard(FRIDAY))

    assert check(week, context(methodology(tmp_path)), "W-HARDROW") == []


def test_a_phase_without_the_hard_days_rule_checks_nothing(tmp_path: Path) -> None:
    loaded = methodology(tmp_path, lambda data: set_rule(data, "max_hard_days_in_row"))
    week = planned(*(hard(day) for day in DAYS))

    assert check(week, context(loaded), "W-HARDROW") == []


# --- W-CROSS ----------------------------------------------------------------------------


def test_a_week_with_a_day_without_a_key_session_passes(tmp_path: Path) -> None:
    week = planned(*(key_ride(day) for day in DAYS[:6]), ride(day=SUNDAY))

    assert check(week, context(methodology(tmp_path)), "W-CROSS") == []


def test_a_week_with_a_key_session_every_day_fails(tmp_path: Path) -> None:
    # No day without a key session, and the least is one.
    week = planned(*(key_ride(day) for day in DAYS))

    assert check(week, context(methodology(tmp_path)), "W-CROSS") == [
        ("no_day_without_key", None, None, 0, 1)
    ]


# W-CROSS, a key run after a key ride: at least 24 h, start to start (spec 10.4).


def key_run(day: Any, start: time = time(6, 0)) -> Any:
    return run(day=day, start=start, key=True)


def test_a_key_run_24_hours_after_a_key_ride_passes(tmp_path: Path) -> None:
    # Tuesday 06:00 to Wednesday 06:00: 24 h, on the bound.
    week = planned(key_ride(TUESDAY), key_run(WEDNESDAY))

    assert check(week, context(methodology(tmp_path)), "W-CROSS") == []


def test_a_key_run_less_than_24_hours_after_a_key_ride_fails_at_the_run(tmp_path: Path) -> None:
    # Tuesday 18:00 to Wednesday 06:00: 12 h.
    week = planned(key_ride(TUESDAY, time(18, 0)), key_run(WEDNESDAY))

    assert check(week, context(methodology(tmp_path)), "W-CROSS") == [
        ("key_run_after_key_ride", WEDNESDAY, time(6, 0), 12, 24)
    ]


def test_a_quarter_of_an_hour_short_of_24_hours_fails(tmp_path: Path) -> None:
    # Tuesday 06:00 to Wednesday 05:45: 23.75 h.
    week = planned(key_ride(TUESDAY), key_run(WEDNESDAY, time(5, 45)))

    assert check(week, context(methodology(tmp_path)), "W-CROSS") == [
        ("key_run_after_key_ride", WEDNESDAY, time(5, 45), 23.75, 24)
    ]


def test_a_key_ride_of_the_week_before_counts(tmp_path: Path) -> None:
    # Sunday 22 at 18:00 to Monday 23 at 10:00: 16 h.
    before = [key_ride(BEFORE[6], time(18, 0))]
    week = planned(key_run(MONDAY, time(10, 0)))

    assert check(week, context(methodology(tmp_path), before=before), "W-CROSS") == [
        ("key_run_after_key_ride", MONDAY, time(10, 0), 16, 24)
    ]


def test_a_key_run_of_the_week_before_is_not_reported(tmp_path: Path) -> None:
    # Saturday 21 at 18:00 to Sunday 22 at 06:00 is 12 h, wholly in the week before.
    before = [key_ride(BEFORE[5], time(18, 0)), key_run(BEFORE[6])]
    week = planned(ride(day=WEDNESDAY))

    assert check(week, context(methodology(tmp_path), before=before), "W-CROSS") == []


def test_the_run_is_measured_from_the_latest_key_ride_and_reported_once(tmp_path: Path) -> None:
    # Key rides on Monday and Tuesday at 06:00; the key run on Wednesday at 02:00
    # is 44 h after the first and 20 h after the second: once, at 20 h.
    week = planned(key_ride(MONDAY), key_ride(TUESDAY), key_run(WEDNESDAY, time(2, 0)))

    assert check(week, context(methodology(tmp_path)), "W-CROSS") == [
        ("key_run_after_key_ride", WEDNESDAY, time(2, 0), 20, 24)
    ]


def test_a_key_ride_after_the_key_run_is_not_measured(tmp_path: Path) -> None:
    # The run on Tuesday at 06:00, the ride on Wednesday at 02:00: 20 h after
    # the run, which the rule does not look at.
    week = planned(key_run(TUESDAY), key_ride(WEDNESDAY, time(2, 0)))

    assert check(week, context(methodology(tmp_path)), "W-CROSS") == []


def test_a_key_run_starting_with_a_key_ride_is_zero_hours_after_it(tmp_path: Path) -> None:
    # Both on Tuesday at 06:00 (S-WINDOW reports them as overlapping too): 0 h,
    # and a ride and a run on one day.
    week = planned(key_ride(TUESDAY), key_run(TUESDAY))

    assert check(week, context(methodology(tmp_path)), "W-CROSS") == [
        ("ride_and_run_same_day", TUESDAY, None, None, None),
        ("key_run_after_key_ride", TUESDAY, time(6, 0), 0, 24),
    ]


def test_only_key_sessions_count_for_the_24_hours(tmp_path: Path) -> None:
    # Tuesday 18:00 to Wednesday 06:00 is 12 h, but one of the two is not key.
    after_an_easy_ride = planned(ride(day=TUESDAY, start=time(18, 0)), key_run(WEDNESDAY))
    an_easy_run = planned(key_ride(TUESDAY, time(18, 0)), run(day=WEDNESDAY))
    after_a_key_swim = planned(swim(day=TUESDAY, start=time(18, 0), key=True), key_run(WEDNESDAY))

    for week in (after_an_easy_ride, an_easy_run, after_a_key_swim):
        assert check(week, context(methodology(tmp_path)), "W-CROSS") == []


# W-CROSS, the long run: not on the day after the long ride (spec 10.4).


def long_ride(day: Any, start: time = time(6, 0)) -> Any:
    return ride(low(3 * 3_600), day=day, start=start, reason="long")


def long_run(day: Any, start: time = time(6, 0)) -> Any:
    return run(day=day, start=start, reason="long")


def test_a_long_run_on_the_day_after_the_long_ride_fails_at_the_run(tmp_path: Path) -> None:
    # The long ride on Saturday at 18:00, the long run on Sunday at 06:00.
    week = planned(long_ride(SATURDAY, time(18, 0)), long_run(SUNDAY))

    assert check(week, context(methodology(tmp_path)), "W-CROSS") == [
        ("long_run_after_long_ride", SUNDAY, time(6, 0), None, None)
    ]


def test_a_long_ride_on_the_sunday_before_and_a_long_run_on_monday_fail(tmp_path: Path) -> None:
    before = [long_ride(BEFORE[6])]
    week = planned(long_run(MONDAY))

    assert check(week, context(methodology(tmp_path), before=before), "W-CROSS") == [
        ("long_run_after_long_ride", MONDAY, time(6, 0), None, None)
    ]


def test_a_long_run_the_day_after_counts_by_calendar_day_not_hours(tmp_path: Path) -> None:
    # Saturday 06:00 to Sunday 22:00 is 40 h, still the day after.
    week = planned(long_ride(SATURDAY), long_run(SUNDAY, time(22, 0)))

    assert check(week, context(methodology(tmp_path)), "W-CROSS") == [
        ("long_run_after_long_ride", SUNDAY, time(22, 0), None, None)
    ]


def test_a_long_run_two_days_after_or_before_the_long_ride_passes(tmp_path: Path) -> None:
    two_days_after = planned(long_ride(THURSDAY), long_run(SATURDAY))
    the_day_before = planned(long_run(SATURDAY), long_ride(SUNDAY))
    saturday_before_then_monday = planned(long_run(MONDAY))

    assert check(two_days_after, context(methodology(tmp_path)), "W-CROSS") == []
    assert check(the_day_before, context(methodology(tmp_path)), "W-CROSS") == []
    assert (
        check(
            saturday_before_then_monday,
            context(methodology(tmp_path), before=[long_ride(BEFORE[5])]),
            "W-CROSS",
        )
        == []
    )


def test_only_the_long_ride_and_the_long_run_count(tmp_path: Path) -> None:
    an_easy_run = planned(long_ride(SATURDAY), run(day=SUNDAY))
    after_an_easy_ride = planned(ride(low(3 * 3_600), day=SATURDAY), long_run(SUNDAY))

    assert check(an_easy_run, context(methodology(tmp_path)), "W-CROSS") == []
    assert check(after_an_easy_ride, context(methodology(tmp_path)), "W-CROSS") == []


# W-CROSS, one day: only a swim may share a day with a ride or a run (spec 10.4).


def test_a_ride_and_a_run_on_one_day_fail_once_at_the_day(tmp_path: Path) -> None:
    # Two rides and a run on Tuesday: one violation, at the day.
    week = planned(
        ride(day=TUESDAY, start=time(6, 0)),
        run(day=TUESDAY, start=time(12, 0)),
        ride(day=TUESDAY, start=time(18, 0)),
    )

    assert check(week, context(methodology(tmp_path)), "W-CROSS") == [
        ("ride_and_run_same_day", TUESDAY, None, None, None)
    ]


def test_a_swim_may_share_a_day_with_a_ride_or_a_run(tmp_path: Path) -> None:
    week = planned(
        ride(day=TUESDAY, start=time(6, 0)),
        swim(day=TUESDAY, start=time(18, 0)),
        run(day=WEDNESDAY, start=time(6, 0)),
        swim(day=WEDNESDAY, start=time(18, 0)),
    )

    assert check(week, context(methodology(tmp_path)), "W-CROSS") == []


def test_a_ride_and_a_run_on_neighbouring_days_pass(tmp_path: Path) -> None:
    # Sunday of the week before a run, Monday a ride: the day rule looks at one day.
    week = planned(ride(day=MONDAY), run(day=TUESDAY))

    assert check(week, context(methodology(tmp_path), before=[run(day=BEFORE[6])]), "W-CROSS") == []


def test_the_cases_of_w_cross_come_by_where_then_by_case(tmp_path: Path) -> None:
    # A key ride every day at 06:00: no day without a key session. A key run on
    # Tuesday at 12:00, 6 h after Tuesday's key ride, on a day with a ride; a long
    # ride on Wednesday at 14:00 and a long run on Thursday at 14:00, the day
    # after, on a day with a ride. The day comes before a session on it.
    sessions = [
        *(key_ride(day) for day in DAYS),
        key_run(TUESDAY, time(12, 0)),
        long_ride(WEDNESDAY, time(14, 0)),
        long_run(THURSDAY, time(14, 0)),
    ]
    loaded = methodology(tmp_path)

    found = check(planned(*sessions), context(loaded), "W-CROSS")

    assert check(planned(*reversed(sessions)), context(loaded), "W-CROSS") == found
    assert found == [
        ("no_day_without_key", None, None, 0, 1),
        ("ride_and_run_same_day", TUESDAY, None, None, None),
        ("key_run_after_key_ride", TUESDAY, time(12, 0), 6, 24),
        ("ride_and_run_same_day", THURSDAY, None, None, None),
        ("long_run_after_long_ride", THURSDAY, time(14, 0), None, None),
    ]


def test_the_rules_the_week_builder_reads_from_w_cross() -> None:
    # The two sports that never share a day, and the day after a long ride: what
    # `_cross_sport` and the week builder's slots both read.
    assert set(NEVER_ON_ONE_DAY) == {"bike", "run"}
    assert after_a_long_ride(SUNDAY, {SATURDAY})
    # The Sunday of the week before and the Monday after it.
    assert after_a_long_ride(MONDAY, {BEFORE[6]})
    assert not after_a_long_ride(SATURDAY, {SATURDAY})
    assert not after_a_long_ride(MONDAY, {SATURDAY})
    assert not after_a_long_ride(MONDAY, set())
