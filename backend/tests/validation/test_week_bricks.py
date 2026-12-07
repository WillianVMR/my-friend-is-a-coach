"""Bricks in the checks of a week: S-BRICK, and the exceptions they make in S-WINDOW,
W-CROSS and S-DAYMAX (the brick step of stage 3, as the athlete approved its plan
on 2026-12-07).

Every number is made up. Each session of `tests.validation.weeks` lasts one
hour unless told otherwise, so a leg at 06:00 ends at 07:00, when the next one
starts.
"""

from dataclasses import replace
from datetime import time
from pathlib import Path

from app.athlete.availability import Limits, Window
from app.planner.model import PlannedSession
from app.validation.week import validate_week
from tests.validation.weeks import (
    TUESDAY,
    WEDNESDAY,
    check,
    context,
    high,
    methodology,
    planned,
    ride,
    run,
    swim,
)


def leg(session: PlannedSession, place: int) -> PlannedSession:
    return replace(session, brick=place)


def at(hour: int, minute: int = 0) -> time:
    return time(hour, minute)


def bike_then_run() -> tuple[PlannedSession, PlannedSession]:
    # A ride from 06:00 to 07:00, then a run from 07:00 to 08:00, on Wednesday.
    return leg(ride(start=at(6)), 1), leg(run(start=at(7)), 2)


def one_limit(most: int) -> Limits:
    return Limits(max_sessions_per_day=most, weekly_minutes_max=None)


# --- S-BRICK: bricks that pass ---------------------------------------------------------


def test_a_ride_then_a_run_back_to_back_in_one_window_is_a_brick(tmp_path: Path) -> None:
    week = planned(*bike_then_run())
    ctx = context(methodology(tmp_path))

    assert check(week, ctx, "S-BRICK") == []
    # The legs share the window and touch without overlapping.
    assert check(week, ctx, "S-WINDOW") == []
    assert check(week, ctx, "W-CROSS") == []
    assert check(week, ctx, "S-DAYMAX") == []


def test_a_swim_then_a_ride_then_a_run_is_a_brick(tmp_path: Path) -> None:
    # 06:00 to 07:00, 07:00 to 08:00 and 08:00 to 09:00.
    week = planned(leg(swim(start=at(6)), 1), leg(ride(start=at(7)), 2), leg(run(start=at(8)), 3))
    ctx = context(methodology(tmp_path), limits=one_limit(1))

    assert check(week, ctx, "S-BRICK") == []
    assert check(week, ctx, "S-WINDOW") == []
    assert check(week, ctx, "W-CROSS") == []
    assert check(week, ctx, "S-DAYMAX") == []


def test_a_swim_then_a_ride_and_a_swim_then_a_run_are_bricks(tmp_path: Path) -> None:
    week = planned(
        leg(swim(day=TUESDAY, start=at(6)), 1),
        leg(ride(day=TUESDAY, start=at(7)), 2),
        leg(swim(start=at(6)), 1),
        leg(run(start=at(7)), 2),
    )

    assert check(week, context(methodology(tmp_path)), "S-BRICK") == []


def test_the_legs_are_taken_by_their_place_whatever_order_they_are_given_in(
    tmp_path: Path,
) -> None:
    ride_leg, run_leg = bike_then_run()

    assert check(planned(run_leg, ride_leg), context(methodology(tmp_path)), "S-BRICK") == []


# --- S-BRICK: each case alone ----------------------------------------------------------


def test_legs_numbered_with_a_gap_are_misnumbered(tmp_path: Path) -> None:
    # Places 1 and 3: not 1 to 2.
    week = planned(leg(ride(start=at(6)), 1), leg(run(start=at(7)), 3))

    assert check(week, context(methodology(tmp_path)), "S-BRICK") == [
        ("legs_misnumbered", WEDNESDAY, None, None, None)
    ]


def test_one_leg_alone_is_misnumbered(tmp_path: Path) -> None:
    # A brick has at least two legs.
    week = planned(leg(ride(start=at(6)), 1))

    assert check(week, context(methodology(tmp_path)), "S-BRICK") == [
        ("legs_misnumbered", WEDNESDAY, None, None, None)
    ]


def test_two_legs_in_one_place_are_misnumbered(tmp_path: Path) -> None:
    week = planned(leg(ride(start=at(6)), 1), leg(run(start=at(7)), 1))

    assert check(week, context(methodology(tmp_path)), "S-BRICK") == [
        ("legs_misnumbered", WEDNESDAY, None, None, None)
    ]


def test_misnumbered_legs_are_not_judged_by_their_order_but_by_the_rest(tmp_path: Path) -> None:
    # A run at place 1 and a ride at place 3, three hours apart: misnumbered,
    # and neither a kind nor back to back would hold, but those read the order
    # and are not reported. A key leg, one window and the day alone do not.
    week = planned(
        leg(run(start=at(6)), 1),
        leg(ride(high(), start=at(10), key=True, category="high"), 3),
    )

    assert check(week, context(methodology(tmp_path)), "S-BRICK") == [
        ("legs_misnumbered", WEDNESDAY, None, None, None),
        ("key_leg", WEDNESDAY, at(10), None, None),
    ]


def test_a_run_then_a_ride_is_no_kind_of_brick(tmp_path: Path) -> None:
    # Bike then run is a kind; run then bike is not race order.
    week = planned(leg(run(start=at(6)), 1), leg(ride(start=at(7)), 2))

    assert check(week, context(methodology(tmp_path)), "S-BRICK") == [
        ("unknown_kind", WEDNESDAY, None, None, None)
    ]


def test_two_rides_are_no_kind_of_brick(tmp_path: Path) -> None:
    week = planned(leg(ride(start=at(6)), 1), leg(ride(start=at(7)), 2))

    assert check(week, context(methodology(tmp_path)), "S-BRICK") == [
        ("unknown_kind", WEDNESDAY, None, None, None)
    ]


def test_a_leg_that_starts_after_the_leg_before_it_ends_is_not_back_to_back(
    tmp_path: Path,
) -> None:
    # The ride ends at 07:00 and the run starts at 07:15: no transition time is planned.
    week = planned(leg(ride(start=at(6)), 1), leg(run(start=at(7, 15)), 2))

    assert check(week, context(methodology(tmp_path)), "S-BRICK") == [
        ("not_back_to_back", WEDNESDAY, at(7, 15), None, None)
    ]


def test_a_leg_that_starts_before_the_leg_before_it_ends_is_not_back_to_back(
    tmp_path: Path,
) -> None:
    # The run starts at 06:45, a quarter hour before the ride ends: S-WINDOW
    # reports the overlap too.
    week = planned(leg(ride(start=at(6)), 1), leg(run(start=at(6, 45)), 2))
    ctx = context(methodology(tmp_path))

    assert check(week, ctx, "S-BRICK") == [("not_back_to_back", WEDNESDAY, at(6, 45), None, None)]
    assert check(week, ctx, "S-WINDOW") == [("overlap", WEDNESDAY, at(6, 45), None, None)]


def test_only_the_leg_that_does_not_follow_is_reported(tmp_path: Path) -> None:
    # Swim 06:00 to 07:00, ride 07:00 to 08:00, run at 08:30.
    week = planned(
        leg(swim(start=at(6)), 1), leg(ride(start=at(7)), 2), leg(run(start=at(8, 30)), 3)
    )

    assert check(week, context(methodology(tmp_path)), "S-BRICK") == [
        ("not_back_to_back", WEDNESDAY, at(8, 30), None, None)
    ]


def test_a_key_leg_is_reported_at_the_leg(tmp_path: Path) -> None:
    week = planned(
        leg(ride(high(), start=at(6), key=True, category="high"), 1), leg(run(start=at(7)), 2)
    )

    assert check(week, context(methodology(tmp_path)), "S-BRICK") == [
        ("key_leg", WEDNESDAY, at(6), None, None)
    ]


def test_legs_in_two_windows_that_touch_are_not_in_one_window(tmp_path: Path) -> None:
    # 05:00 to 07:00 holds the ride and 07:00 to 09:00 the run, but none holds both.
    windows = {
        WEDNESDAY: [
            Window(start=at(5), end=at(7), sports=None),
            Window(start=at(7), end=at(9), sports=None),
        ]
    }
    ctx = context(methodology(tmp_path), windows=windows)
    week = planned(*bike_then_run())

    assert check(week, ctx, "S-BRICK") == [("not_one_window", WEDNESDAY, None, None, None)]
    # Each leg is inside a window of its own, so S-WINDOW has nothing to say.
    assert check(week, ctx, "S-WINDOW") == []


def test_a_brick_on_a_day_without_a_window_is_left_to_s_window(tmp_path: Path) -> None:
    ctx = context(methodology(tmp_path), windows={})
    week = planned(*bike_then_run())

    assert check(week, ctx, "S-BRICK") == []
    assert check(week, ctx, "S-WINDOW") == [
        ("no_window_that_day", WEDNESDAY, at(6), None, None),
        ("no_window_that_day", WEDNESDAY, at(7), None, None),
    ]


def test_a_day_with_a_session_besides_its_brick_is_not_alone_once(tmp_path: Path) -> None:
    # Two swims besides the brick, at 18:00 and 20:00: reported once, at the day.
    week = planned(*bike_then_run(), swim(start=at(18)), swim(start=at(20)))

    assert check(week, context(methodology(tmp_path)), "S-BRICK") == [
        ("not_alone", WEDNESDAY, None, None, None)
    ]


def test_a_brick_reads_nothing_of_another_day(tmp_path: Path) -> None:
    # A swim on Tuesday does not keep Wednesday's brick from being alone.
    week = planned(*bike_then_run(), swim(day=TUESDAY, start=at(18)))

    assert check(week, context(methodology(tmp_path)), "S-BRICK") == []


# --- S-WINDOW: legs may share a window ---------------------------------------------------


def test_a_session_that_is_no_leg_sharing_a_window_with_a_brick_is_still_reported(
    tmp_path: Path,
) -> None:
    week = planned(*bike_then_run(), swim(start=at(18)))

    assert check(week, context(methodology(tmp_path)), "S-WINDOW") == [
        ("window_shared", WEDNESDAY, at(18), None, None)
    ]


def test_a_leg_after_a_session_that_is_no_leg_in_its_window_is_reported(tmp_path: Path) -> None:
    # A swim at 05:00 first in the window, then the brick: both legs share the
    # window with the swim.
    week = planned(swim(start=at(5)), *bike_then_run())

    assert check(week, context(methodology(tmp_path)), "S-WINDOW") == [
        ("window_shared", WEDNESDAY, at(6), None, None),
        ("window_shared", WEDNESDAY, at(7), None, None),
    ]


def test_two_sessions_that_are_no_leg_still_share_no_window(tmp_path: Path) -> None:
    week = planned(swim(start=at(6)), ride(start=at(7)))

    assert check(week, context(methodology(tmp_path)), "S-WINDOW") == [
        ("window_shared", WEDNESDAY, at(7), None, None)
    ]


# --- W-CROSS: a ride and a run on one day ----------------------------------------------


def test_a_ride_and_a_run_that_are_both_legs_share_a_day(tmp_path: Path) -> None:
    assert check(planned(*bike_then_run()), context(methodology(tmp_path)), "W-CROSS") == []


def test_a_run_that_is_no_leg_on_a_brick_day_with_a_ride_is_reported(tmp_path: Path) -> None:
    week = planned(*bike_then_run(), run(start=at(18)))

    assert check(week, context(methodology(tmp_path)), "W-CROSS") == [
        ("ride_and_run_same_day", WEDNESDAY, None, None, None)
    ]


def test_a_ride_that_is_no_leg_on_a_day_of_a_swim_then_run_brick_is_reported(
    tmp_path: Path,
) -> None:
    week = planned(leg(swim(start=at(6)), 1), leg(run(start=at(7)), 2), ride(start=at(18)))

    assert check(week, context(methodology(tmp_path)), "W-CROSS") == [
        ("ride_and_run_same_day", WEDNESDAY, None, None, None)
    ]


def test_a_bricks_run_that_is_not_long_is_not_held_after_a_long_ride(tmp_path: Path) -> None:
    # A long ride on Tuesday, a brick on Wednesday whose run is fill.
    long_ride = ride(day=TUESDAY, reason="long")
    week = planned(long_ride, *bike_then_run())

    assert check(week, context(methodology(tmp_path)), "W-CROSS") == []


def test_a_bricks_long_run_after_a_long_ride_is_still_reported(tmp_path: Path) -> None:
    long_ride = ride(day=TUESDAY, reason="long")
    ride_leg = leg(ride(start=at(6)), 1)
    run_leg = leg(run(start=at(7), reason="long"), 2)
    week = planned(long_ride, ride_leg, run_leg)

    assert check(week, context(methodology(tmp_path)), "W-CROSS") == [
        ("long_run_after_long_ride", WEDNESDAY, at(7), None, None)
    ]


# --- S-DAYMAX: a brick counts as one ---------------------------------------------------


def test_a_brick_of_three_legs_counts_as_one_session(tmp_path: Path) -> None:
    week = planned(leg(swim(start=at(6)), 1), leg(ride(start=at(7)), 2), leg(run(start=at(8)), 3))

    assert check(week, context(methodology(tmp_path), limits=one_limit(1)), "S-DAYMAX") == []


def test_a_brick_and_a_session_that_is_no_leg_count_as_two(tmp_path: Path) -> None:
    # The brick is one, the swim another: 2 against a limit of 1.
    week = planned(*bike_then_run(), swim(start=at(18)))

    assert check(week, context(methodology(tmp_path), limits=one_limit(1)), "S-DAYMAX") == [
        ("above_max", WEDNESDAY, None, 2, 1)
    ]


# --- the order of the answer ------------------------------------------------------------


def test_s_brick_is_reported_after_s_window_and_before_s_daymax(tmp_path: Path) -> None:
    # A brick and a swim in the one window of Wednesday, a limit of one a day:
    # the swim shares the window (S-WINDOW), the day is not the brick's alone
    # (S-BRICK) and holds two against one (S-DAYMAX).
    week = planned(*bike_then_run(), swim(start=at(18)))
    found = validate_week(week, context(methodology(tmp_path), limits=one_limit(1)))

    assert [
        (one.invariant, one.case)
        for one in found
        if one.invariant in ("S-WINDOW", "S-BRICK", "S-DAYMAX")
    ] == [
        ("S-WINDOW", "window_shared"),
        ("S-BRICK", "not_alone"),
        ("S-DAYMAX", "above_max"),
    ]


def test_at_one_day_the_cases_of_s_brick_come_in_the_order_of_the_table(tmp_path: Path) -> None:
    # A run then a ride, in two windows, with a swim besides: at the day,
    # unknown_kind, not_one_window and not_alone in that order; the swim at
    # 18:00 has a window of its own.
    windows = {
        WEDNESDAY: [
            Window(start=at(5), end=at(7), sports=None),
            Window(start=at(7), end=at(9), sports=None),
            Window(start=at(18), end=at(19), sports=None),
        ]
    }
    week = planned(leg(run(start=at(6)), 1), leg(ride(start=at(7)), 2), swim(start=at(18)))

    assert check(week, context(methodology(tmp_path), windows=windows), "S-BRICK") == [
        ("unknown_kind", WEDNESDAY, None, None, None),
        ("not_one_window", WEDNESDAY, None, None, None),
        ("not_alone", WEDNESDAY, None, None, None),
    ]
