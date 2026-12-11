"""The invariants of spec 11.1, the ways each can fail, and what a violation holds.

Every number is made up.
"""

import re
from datetime import date, time
from typing import get_args

import pytest

from app.methodology.primitives import CONSTRAINTS
from app.validation.violation import (
    CASES,
    INVARIANTS,
    Unit,
    Violation,
    Where,
    case_of,
    in_order,
    violation,
)

MONDAY = date(2026, 11, 23)

# The table of spec 11.1, in its order, with the scope of each.
SPEC_TABLE = [
    ("W-DIST", "week"),
    ("W-KEYS", "week"),
    ("W-SPACING", "week"),
    ("W-DOUBLE", "week"),
    ("W-HARDROW", "week"),
    ("W-RAMP", "week"),
    ("W-HOURS", "week"),
    ("W-CROSS", "week"),
    ("W-LONG", "week"),
    ("W-EVENT", "week"),
    ("S-WINDOW", "session"),
    ("S-BRICK", "day"),
    ("S-DAYMAX", "day"),
    ("S-ENV", "session"),
    ("S-LENGTH", "session"),
    ("S-TARGET", "step"),
    ("B-RECOVERY", "block"),
    ("B-TAPER", "block"),
    ("B-FOCUS", "block"),
    ("P-PHASES", "plan"),
]


def test_the_table_holds_exactly_the_invariants_of_spec_11_1_in_their_order() -> None:
    assert [(one.id, one.scope) for one in INVARIANTS] == SPEC_TABLE


def test_the_long_session_fails_one_way_by_its_share() -> None:
    long = case_of("W-LONG", "above_max")

    assert [one.name for one in CASES if one.invariant == "W-LONG"] == ["above_max"]
    assert long.unit == "share"
    assert long.sentence == (
        "This session is a larger share of the week's planned time than the methodology "
        "allows a long session."
    )


def test_the_cross_sport_rules_fail_four_ways() -> None:
    # The day without a key session of stage 2, then the three rules about runs
    # of spec 10.4, in that order: the order of the cases at one place.
    assert [(one.name, one.unit, one.sentence) for one in CASES if one.invariant == "W-CROSS"] == [
        (
            "no_day_without_key",
            "days",
            "Every day of the week has a key session, and a week needs a day without one.",
        ),
        (
            "key_run_after_key_ride",
            "hours",
            "This key run starts too soon after a key ride.",
        ),
        (
            "long_run_after_long_ride",
            None,
            "This long run is on the day after a long ride.",
        ),
        (
            "ride_and_run_same_day",
            None,
            "This day has both a ride and a run, and only a swim may share a day with either.",
        ),
    ]


def test_the_table_holds_twenty_invariants() -> None:
    # Fourteen of step 9, W-LONG and S-LENGTH, which bring back two bounds of
    # the methodology file, S-BRICK of the brick step of stage 3, W-DOUBLE of
    # the double-threshold days of stage 3, W-EVENT of step 15 of stage 3 and
    # B-FOCUS of step 16 of stage 3, part 2.
    assert len(INVARIANTS) == 20


def test_a_double_threshold_day_fails_five_ways() -> None:
    # In the order of the cases at one place: the day's key sessions, then what
    # a double day is held to, then the week's count of them.
    assert [(one.name, one.unit) for one in CASES if one.invariant == "W-DOUBLE"] == [
        ("more_than_two", "sessions"),
        ("not_threshold", None),
        ("above_first_level", None),
        ("too_soon_after_first", "hours"),
        ("too_many_days", "days"),
    ]


def test_the_events_fail_four_ways() -> None:
    # The lighter days before a B event three ways (step 15 of stage 3), then the
    # week after an A event (step 17 of stage 3).
    assert [(one.name, one.unit, one.sentence) for one in CASES if one.invariant == "W-EVENT"] == [
        (
            "key_on_light_day",
            None,
            "A key session on a lighter day before a B event: the days before the event hold "
            "no key session.",
        ),
        (
            "brick_on_light_day",
            None,
            "A brick on a lighter day before a B event: the days before the event hold no brick.",
        ),
        (
            "longer_than_least",
            "seconds",
            "A session on a lighter day before a B event lasts longer than its easy "
            "template's shortest.",
        ),
        (
            "key_after_a_event",
            None,
            "A key session in the week after an A event: that week holds no key session.",
        ),
    ]


def test_a_run_of_hard_days_fails_two_ways_in_days() -> None:
    # The run of stage 2, then a run that holds an event's day (step 15 of stage 3).
    assert [
        (one.name, one.unit, one.sentence) for one in CASES if one.invariant == "W-HARDROW"
    ] == [
        (
            "too_many_in_row",
            "days",
            "Too many hard days in a row: this day is one more than the methodology allows.",
        ),
        (
            "too_many_beside_event",
            "days",
            "Too many hard days in a row: an event's day counts as a hard day, and this day is "
            "one more than the methodology allows.",
        ),
    ]


def test_a_brick_fails_six_ways_with_no_number() -> None:
    assert [(one.name, one.unit) for one in CASES if one.invariant == "S-BRICK"] == [
        ("legs_misnumbered", None),
        ("unknown_kind", None),
        ("not_back_to_back", None),
        ("key_leg", None),
        ("not_one_window", None),
        ("not_alone", None),
    ]


def test_a_session_of_a_fill_template_fails_two_ways_in_minutes() -> None:
    short = case_of("S-LENGTH", "below_min")
    long = case_of("S-LENGTH", "above_max")

    assert [one.name for one in CASES if one.invariant == "S-LENGTH"] == ["below_min", "above_max"]
    assert (short.unit, long.unit) == ("minutes", "minutes")
    assert short.sentence == "This session is shorter than its template allows."
    assert long.sentence == "This session is longer than its template allows."


def test_the_units_are_those_the_cases_count_in() -> None:
    assert get_args(Unit) == (
        "share",
        "sessions",
        "hours",
        "minutes",
        "days",
        "weeks",
        "fitness",
        "load",
        "watts",
        "beats per minute",
        "seconds per kilometre",
        "seconds per 100 m",
        "seconds",
    )


def test_a_target_fails_by_its_anchor_in_its_own_unit() -> None:
    # The cases of S-TARGET in their order: the threshold missing, then by
    # anchor what the snapshot gives, then the sane bounds, then the time of a
    # swim step by distance, then a work step's heart rate ceiling (the
    # Norwegian step of stage 3), after every case that was there before it.
    assert [(one.name, one.unit) for one in CASES if one.invariant == "S-TARGET"] == [
        ("threshold_missing", None),
        ("low_watts_not_derived", "watts"),
        ("high_watts_not_derived", "watts"),
        ("low_beats_not_derived", "beats per minute"),
        ("high_beats_not_derived", "beats per minute"),
        ("watts_below_min", "watts"),
        ("watts_above_max", "watts"),
        ("beats_below_min", "beats per minute"),
        ("beats_above_max", "beats per minute"),
        ("low_run_pace_not_derived", "seconds per kilometre"),
        ("high_run_pace_not_derived", "seconds per kilometre"),
        ("low_swim_pace_not_derived", "seconds per 100 m"),
        ("high_swim_pace_not_derived", "seconds per 100 m"),
        ("run_pace_below_min", "seconds per kilometre"),
        ("run_pace_above_max", "seconds per kilometre"),
        ("swim_pace_below_min", "seconds per 100 m"),
        ("swim_pace_above_max", "seconds per 100 m"),
        ("seconds_not_derived", "seconds"),
        ("hr_ceiling_not_derived", "beats per minute"),
        ("hr_ceiling_below_min", "beats per minute"),
        ("hr_ceiling_above_max", "beats per minute"),
    ]


def test_a_pace_target_speaks_of_its_faster_and_slower_ends() -> None:
    faster = "The faster end of this step's pace target is not what its snapshot gives."
    slower = "The slower end of this step's pace target is not what its snapshot gives."
    too_fast = "This step's pace target is faster than the fastest a target can be."
    too_slow = "This step's pace target is slower than the slowest a target can be."
    for sport in ("run", "swim"):
        assert case_of("S-TARGET", f"low_{sport}_pace_not_derived").sentence == faster
        assert case_of("S-TARGET", f"high_{sport}_pace_not_derived").sentence == slower
        assert case_of("S-TARGET", f"{sport}_pace_below_min").sentence == too_fast
        assert case_of("S-TARGET", f"{sport}_pace_above_max").sentence == too_slow
    assert case_of("S-TARGET", "seconds_not_derived").sentence == (
        "The time of this step by distance is not what its distance takes at its pace."
    )


def test_each_sport_has_its_own_case_of_too_many_key_sessions() -> None:
    assert [one.name for one in CASES if one.invariant == "W-KEYS"] == [
        "below_min",
        "above_max",
        "bike_above_max",
        "run_above_max",
        "swim_above_max",
    ]


def test_every_constraint_primitive_bounds_an_invariant_of_the_table() -> None:
    ids = {one.id for one in INVARIANTS}
    for primitive in CONSTRAINTS.values():
        assert primitive.invariant in ids  # type: ignore[attr-defined]


def test_every_case_belongs_to_an_invariant_of_the_table_and_is_named_once() -> None:
    ids = {one.id for one in INVARIANTS}
    keys = [(one.invariant, one.name) for one in CASES]
    assert len(keys) == len(set(keys))
    assert all(one.invariant in ids for one in CASES)


def test_every_week_invariant_has_at_least_one_case() -> None:
    week_ids = {one.id for one in INVARIANTS if one.scope in ("week", "session", "day", "step")}
    assert week_ids <= {one.invariant for one in CASES}


def test_every_invariant_has_at_least_one_case() -> None:
    assert {one.id for one in INVARIANTS} <= {one.invariant for one in CASES}


def test_no_sentence_holds_a_number() -> None:
    for one in CASES:
        assert not re.search(r"\d", one.sentence), one
        assert one.sentence.endswith(".")
        assert one.sentence[0].isupper()


def test_a_violation_takes_its_sentence_from_the_table() -> None:
    found = violation("W-HOURS", "above_max", Where(MONDAY), measured=10.5, bound=10.0)

    assert found.sentence == case_of("W-HOURS", "above_max").sentence
    assert (found.measured, found.bound) == (10.5, 10.0)
    assert case_of("W-HOURS", "above_max").unit == "hours"


def test_a_violation_refuses_a_case_the_table_does_not_hold() -> None:
    with pytest.raises(ValueError, match="case"):
        violation("W-HOURS", "below_min", Where(MONDAY))
    with pytest.raises(ValueError, match="case"):
        case_of("W-NOPE", "above_max")


def test_a_violation_refuses_a_sentence_that_is_not_its_cases() -> None:
    with pytest.raises(ValueError, match="sentence"):
        Violation(
            invariant="W-HOURS",
            where=Where(MONDAY),
            case="above_max",
            measured=None,
            bound=None,
            sentence="Something else.",
        )


def test_in_order_follows_the_table_then_where_then_the_case() -> None:
    later_session = violation(
        "S-WINDOW", "outside_window", Where(MONDAY, date(2026, 11, 24), time(18, 0))
    )
    earlier_session = violation(
        "S-WINDOW", "overlap", Where(MONDAY, date(2026, 11, 24), time(6, 0))
    )
    on_monday = violation("S-WINDOW", "window_shared", Where(MONDAY, MONDAY, time(20, 0)))
    step_two = violation("S-TARGET", "threshold_missing", Where(MONDAY, MONDAY, time(6, 0), (1, 0)))
    step_one = violation("S-TARGET", "threshold_missing", Where(MONDAY, MONDAY, time(6, 0), (0,)))
    hours = violation("W-HOURS", "above_max", Where(MONDAY), measured=11.0, bound=10.0)
    low = violation("W-DIST", "low_below_min", Where(MONDAY), measured=0.5, bound=0.6)
    high = violation("W-DIST", "high_above_max", Where(MONDAY), measured=0.3, bound=0.2)

    given = [step_two, later_session, hours, high, on_monday, step_one, earlier_session, low]

    assert in_order(given) == [
        low,
        high,
        hours,
        on_monday,
        earlier_session,
        later_session,
        step_one,
        step_two,
    ]
