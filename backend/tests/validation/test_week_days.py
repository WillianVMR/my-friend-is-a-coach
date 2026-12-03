"""The week's checks across days: W-SPACING, W-HARDROW, W-CROSS (spec 11.1).

The made-up file holds at most 2 hard days in a row and at least 36 hours
between key sessions, unless a test changes it. Every number is made up.
"""

from datetime import time
from pathlib import Path
from typing import Any

from app.methodology.loader import LoadedMethodology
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
    set_rule,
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
