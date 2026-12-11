"""The week of each count of key sessions: `app.planner.week.weeks_by_count`.

The Polarized file, the usual week and the usual preferences of
`tests.planner.week_inputs` unless a test says otherwise: the long ride on
Saturday, Friday to rest, easy rides outdoors (1 h to 5 h, an hour's load
42.9025), short intervals at level 1 (70 min, 20 high) and long intervals at
level 0 (65 min, 24 high). Every count, template, level, day, start and length
expected is worked out by hand beside it, in minutes.

How `allocate` lays easy riding out is its own (`app.planner.fill`), and the
comments only follow it: the long ride's slot first, as long as its most, the
others' leasts and the long ride's share of the week allow (40%, rounded down
to five minutes, once the week has three rides or more of the bike), the rest
handed out five minutes at a time to the shortest ride still under its most.
"""

from datetime import date, time
from pathlib import Path
from typing import Any

import pytest

from app.athlete.availability import Limits, Window
from app.athlete.preferences import Preferences
from app.planner.week import BuiltWeek, CountWeek, Refusal, WeekInputs, weeks_by_count
from app.validation.week import validate_week
from tests.planner.templates import template_of
from tests.planner.week_inputs import (
    LONG,
    OUTDOORS,
    SHORT,
    context_of,
    described,
    easy_load,
    inputs,
    key_at,
    key_load,
    window,
)
from tests.validation.weeks import (
    BEFORE,
    MONDAY,
    SATURDAY,
    SUNDAY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
    key_ride,
    methodology,
    ride,
)

TEMPO = "bike_made_up_tempo"
INTERVALS = "bike_made_up_intervals"

# The days of the week before.
BEFORE_TUESDAY, BEFORE_THURSDAY, BEFORE_SATURDAY, BEFORE_SUNDAY = (
    BEFORE[1],
    BEFORE[3],
    BEFORE[5],
    BEFORE[6],
)


def by_count(
    given: WeekInputs,
    *,
    target: float | None = 300.0,
    judge_ramp: bool = True,
    first: int | None = None,
) -> dict[int, CountWeek]:
    """Each count's week, every week built checked to pass the checks it was judged by."""
    answer = weeks_by_count(given, target=target, judge_ramp=judge_ramp, first=first)
    assert not isinstance(answer, Refusal), answer
    for one in answer:
        if one.built is not None:
            found = validate_week(one.built.week, context_of(given))
            assert [v for v in found if judge_ramp or v.invariant != "W-RAMP"] == []
    return {one.count: one for one in answer}


def made(one: CountWeek) -> list[tuple[str, int | None]]:
    """The key sessions of a count as made: (template, level) in the order made."""
    return [(template_of(session), session.level) for session in one.keys]


def placed(one: CountWeek) -> list[tuple[date, time, str, int | None]] | None:
    if one.placed is None:
        return None
    return [(s.day, s.start, template_of(s), s.level) for s in one.placed]


def week_of(one: CountWeek) -> BuiltWeek:
    assert one.built is not None
    return one.built


# --- how many ---------------------------------------------------------------------------


def test_a_week_of_seven_planned_days_tries_from_the_most_down_to_the_least() -> None:
    # One or two key sessions, at most two on the bike: 2, then 1.
    answer = weeks_by_count(inputs(), target=300.0, judge_ramp=True, first=None)

    assert not isinstance(answer, Refusal)
    assert [one.count for one in answer] == [2, 1]


def test_a_week_of_fewer_planned_days_tries_down_to_none() -> None:
    answer = weeks_by_count(inputs(planned_days=4), target=300.0, judge_ramp=True, first=None)

    assert not isinstance(answer, Refusal)
    assert [one.count for one in answer] == [2, 1, 0]


# --- which ------------------------------------------------------------------------------


def test_with_no_week_before_the_first_template_of_the_file_comes_first() -> None:
    found = by_count(inputs())

    assert made(found[2]) == [(SHORT, 1), (LONG, 0)]
    assert made(found[1]) == [(SHORT, 1)]


def test_the_templates_go_on_from_the_week_before_and_wrap_round() -> None:
    # The week before ended with short intervals: this week starts with the
    # long ones, and the second wraps round to the file's first, the short.
    before = (key_at(SHORT, 0, BEFORE_THURSDAY, time(18, 0)),)

    found = by_count(inputs(before=before))

    assert made(found[2]) == [(LONG, 0), (SHORT, 1)]
    assert made(found[1]) == [(LONG, 0)]


def test_the_latest_key_session_of_the_week_before_by_day_counts_not_the_last_given() -> None:
    # Given last is the long one, on Tuesday; latest is the short one, on
    # Thursday. A key session of a template the file has not, on Saturday,
    # and an easy ride on Sunday are not looked at. So the long ones come first.
    before = (
        key_at(SHORT, 0, BEFORE_THURSDAY, time(18, 0)),
        key_ride(BEFORE_SATURDAY),
        ride(day=BEFORE_SUNDAY),
        key_at(LONG, 0, BEFORE_TUESDAY, time(18, 0)),
    )

    found = by_count(inputs(before=before))

    assert made(found[1]) == [(LONG, 0)]


def test_two_key_sessions_of_one_day_of_the_week_before_go_by_start() -> None:
    # Thursday at 06:00 the long ones, at 18:00 the short ones: the short ones
    # are the latest, so the long ones come first.
    before = (
        key_at(SHORT, 0, BEFORE_THURSDAY, time(18, 0)),
        key_at(LONG, 0, BEFORE_THURSDAY, time(6, 0)),
    )

    found = by_count(inputs(before=before))

    assert made(found[1]) == [(LONG, 0)]


def test_the_caller_may_name_the_template_the_week_starts_from() -> None:
    # The week before ended with the long ones, which would start this week on
    # the short ones; the caller names the second template, the long ones.
    before = (key_at(LONG, 0, BEFORE_THURSDAY, time(18, 0)),)

    found = by_count(inputs(before=before), first=1)

    assert made(found[2]) == [(LONG, 0), (SHORT, 1)]
    assert made(found[1]) == [(LONG, 0)]


@pytest.mark.parametrize("first", [-1, 2, True])
def test_a_first_template_that_is_not_one_of_the_phases_is_refused(first: Any) -> None:
    # The Polarized file has two key templates: indexes 0 and 1.
    with pytest.raises(ValueError, match="first template"):
        weeks_by_count(inputs(), target=300.0, judge_ramp=True, first=first)


def test_a_template_is_taken_at_its_level_and_a_level_past_the_last_is_the_last() -> None:
    # Short intervals have five levels, 0 to 4: level 3. Long intervals have
    # three, 0 to 2: level 9 is past the last, so 2.
    found = by_count(inputs(levels={SHORT: 3, LONG: 9}))

    assert made(found[2]) == [(SHORT, 3), (LONG, 2)]


def test_a_template_the_levels_do_not_name_stands_at_its_first() -> None:
    found = by_count(inputs(levels={}))

    assert made(found[2]) == [(SHORT, 0), (LONG, 0)]


def test_a_template_without_levels_has_none(tmp_path: Path) -> None:
    # The made-up file: intervals, with two levels, then tempo, without. The
    # week before ended with intervals, so tempo comes first, then intervals
    # at its first level.
    loaded = methodology(tmp_path)
    before = (key_at(INTERVALS, 0, BEFORE_THURSDAY, time(18, 0), loaded),)

    found = by_count(inputs(loaded, before=before, levels={}, preferences=INDOORS_WISHES))

    assert made(found[2]) == [(TEMPO, None), (INTERVALS, 0)]
    assert made(found[1]) == [(TEMPO, None)]


INDOORS_WISHES = Preferences(long_ride_day="sat", rest_day="fri", easy_rides="trainer")


# --- where ------------------------------------------------------------------------------


def test_a_key_session_late_on_the_sunday_before_moves_this_weeks_first() -> None:
    # Short intervals on Sunday 22 at 20:00, so this week starts on the long
    # ones (level 0), then the short ones (level 1). The search leaves Friday
    # (the rest day) and Saturday (the long ride's) free, and places the
    # heavier first: short intervals, 82.3 against 76.8.
    #   Monday 18:00 is 22 h after Sunday 20:00 and Tuesday 06:00 is 34 h: under
    #   the 48 h between key sessions. Wednesday 18:00 is 70 h after: it stands.
    #   The long ones then: Monday and Tuesday are too close to Sunday,
    #   Thursday 06:00 is 12 h after Wednesday 18:00, Sunday 08:00 is 86 h after.
    # Alone, the long ones go where the short ones went: Wednesday 18:00.
    before = (key_at(SHORT, 1, BEFORE_SUNDAY, time(20, 0)),)

    found = by_count(inputs(before=before))

    assert placed(found[2]) == [
        (WEDNESDAY, time(18, 0), SHORT, 1),
        (SUNDAY, time(8, 0), LONG, 0),
    ]
    assert placed(found[1]) == [(WEDNESDAY, time(18, 0), LONG, 0)]


# --- how much easy riding, and what stopped it ------------------------------------------
#
# The usual week, the key sessions placed as the search places them: alone,
# short intervals on Monday at 18:00 (the first window, Friday and Saturday left
# free); with the long ones, those on Wednesday at 18:00, 48 h later (Tuesday
# 06:00 is 12 h after Monday 18:00). The slots, outdoors, least 60:
#   two key sessions: Saturday 300 (the long ride's day), then the largest of
#     each day without a key session, Sunday 180, Tuesday 120, Thursday 120.
#   one: Saturday 300, Sunday 180, Tuesday 120, Wednesday 120, Thursday 120.


def test_the_target_stops_the_easy_riding_rounded_down_to_five_minutes() -> None:
    # Target 480.
    # Two key sessions, 135 min, load 82.276 + 76.794 = 159.070. The target
    # leaves 320.930 of load, 320.930 / 42.9025 x 60 = 448.8 min: the top is
    # 450, under the slots' 720. At 450 the load is 159.070 + 7.5 x 42.9025 =
    # 480.839, over 480; at 445, 159.070 + 318.194 = 477.264. So 445 min:
    #   the week is 135 + 445 = 580 min, a ride at most 40% of it, 232 -> 230.
    #   Saturday 230; Sunday and Tuesday from 60, 445 - 230 - 120 = 95 more,
    #   19 steps, Sunday first: Sunday 110, Tuesday 105.
    #   High 44 of 580 min, 7.6%: within 3% to 15%.
    # One key session, 70 min, load 82.276. 397.724 / 42.9025 x 60 = 556.2:
    # the top 560, under the slots' 840. At 560 the load is 482.699; at 555,
    # 479.124. So 555 min:
    #   625 min in all, a ride at most 250. Saturday 250 and Sunday 180 leave
    #   125 under Sunday's 180; with Tuesday too, at most 250 + 180 + 120 = 550:
    #   four rides. Sunday, Tuesday, Wednesday from 60, 125 more, 25 steps:
    #   Sunday 105, Tuesday 100, Wednesday 100. High 20 of 625, 3.2%.
    found = by_count(inputs(), target=480.0)

    two = week_of(found[2])
    assert described(two.week) == [
        (MONDAY, time(18, 0), SHORT, 1, 70, "key"),
        (TUESDAY, time(6, 0), OUTDOORS, None, 105, "fill"),
        (WEDNESDAY, time(18, 0), LONG, 0, 65, "key"),
        (SATURDAY, time(8, 0), OUTDOORS, None, 230, "long"),
        (SUNDAY, time(8, 0), OUTDOORS, None, 110, "fill"),
    ]
    assert two.limited_by == "target"
    assert two.above_target is False
    assert two.load == pytest.approx(
        key_load(SHORT, 1) + key_load(LONG, 0) + easy_load(105) + easy_load(230) + easy_load(110),
        abs=1e-9,
    )
    one = week_of(found[1])
    assert described(one.week) == [
        (MONDAY, time(18, 0), SHORT, 1, 70, "key"),
        (TUESDAY, time(6, 0), OUTDOORS, None, 100, "fill"),
        (WEDNESDAY, time(18, 0), OUTDOORS, None, 100, "fill"),
        (SATURDAY, time(8, 0), OUTDOORS, None, 250, "long"),
        (SUNDAY, time(8, 0), OUTDOORS, None, 105, "fill"),
    ]
    assert one.limited_by == "target"


def test_the_weekly_hours_stop_the_easy_riding() -> None:
    # At most 7 h, 420 min; target 1,000, far off.
    # Two key sessions, 135 min: the top is 420 - 135 = 285, under the slots'
    # 720. A ride at most 40% of 420, 168 -> 165: Saturday 165, Sunday 120.
    # High 44 of 420, 10.5%. 290 would make 425 min, over 420: the hours.
    # One, 70 min: the top 350. Saturday 165; with Sunday, at most 345, so
    # three rides: Sunday and Tuesday from 60, 65 more, 13 steps: Sunday 95,
    # Tuesday 90. 355 would make 425 min: the hours.
    found = by_count(
        inputs(limits=Limits(max_sessions_per_day=2, weekly_minutes_max=420)), target=1_000.0
    )

    two = week_of(found[2])
    assert described(two.week) == [
        (MONDAY, time(18, 0), SHORT, 1, 70, "key"),
        (WEDNESDAY, time(18, 0), LONG, 0, 65, "key"),
        (SATURDAY, time(8, 0), OUTDOORS, None, 165, "long"),
        (SUNDAY, time(8, 0), OUTDOORS, None, 120, "fill"),
    ]
    assert two.limited_by == "hours"
    one = week_of(found[1])
    assert described(one.week) == [
        (MONDAY, time(18, 0), SHORT, 1, 70, "key"),
        (TUESDAY, time(6, 0), OUTDOORS, None, 90, "fill"),
        (SATURDAY, time(8, 0), OUTDOORS, None, 165, "long"),
        (SUNDAY, time(8, 0), OUTDOORS, None, 95, "fill"),
    ]
    assert one.limited_by == "hours"


def test_the_windows_and_the_distribution_stop_the_easy_riding() -> None:
    # Target 2,000, far off; a fitness of 80, so the ramp does not bind.
    # Two key sessions: the top is the slots' 720 min. The week is 855 min, a
    # ride at most 342 -> 340, so Saturday 300, its most, and Sunday 180,
    # Tuesday 120, Thursday 120, each its most. High 44 of 855, 5.1%. 725 is
    # more than the slots hold: the windows.
    # One: the top is the slots' 840, and the week would be 910 min, high 20 of
    # it, 2.2%: under 3%. High at least 3% means 70 + F <= 20 / 0.03 = 666.7:
    # F at most 596.7, so 595, high 20 of 665, 3.008%. 600 would make 670 min,
    # 2.985%: the distribution.
    #   A ride at most 40% of 665, 266 -> 265. Saturday 265; with Sunday and
    #   Tuesday at most 265 + 180 + 120 = 565: four rides. Sunday, Tuesday,
    #   Wednesday from 60, 150 more, 30 steps: 110 each.
    found = by_count(inputs(fitness=80.0), target=2_000.0)

    two = week_of(found[2])
    assert described(two.week) == [
        (MONDAY, time(18, 0), SHORT, 1, 70, "key"),
        (TUESDAY, time(6, 0), OUTDOORS, None, 120, "fill"),
        (WEDNESDAY, time(18, 0), LONG, 0, 65, "key"),
        (THURSDAY, time(6, 0), OUTDOORS, None, 120, "fill"),
        (SATURDAY, time(8, 0), OUTDOORS, None, 300, "long"),
        (SUNDAY, time(8, 0), OUTDOORS, None, 180, "fill"),
    ]
    assert two.limited_by == "windows"
    one = week_of(found[1])
    assert described(one.week) == [
        (MONDAY, time(18, 0), SHORT, 1, 70, "key"),
        (TUESDAY, time(6, 0), OUTDOORS, None, 110, "fill"),
        (WEDNESDAY, time(18, 0), OUTDOORS, None, 110, "fill"),
        (SATURDAY, time(8, 0), OUTDOORS, None, 265, "long"),
        (SUNDAY, time(8, 0), OUTDOORS, None, 110, "fill"),
    ]
    assert one.limited_by == "distribution"


# The ramp: two windows only, Monday 18:00 to 20:00 and Sunday 08:00 to 13:00,
# the long ride on Sunday and no rest day; a fitness of 10.
RAMP_WINDOWS: dict[date, list[Window]] = {
    MONDAY: [window(time(18, 0), time(20, 0))],
    SUNDAY: [window(time(8, 0), time(13, 0))],
}
SUNDAY_LONG = Preferences(long_ride_day="sun", rest_day=None, easy_rides="outdoor")


def ramp_inputs() -> WeekInputs:
    return inputs(windows=RAMP_WINDOWS, preferences=SUNDAY_LONG, fitness=10.0, target=1_000.0)


# Fitness steps a day at a time (spec 8.6), f <- f + (x - f) a with
# a = 1 - e^(-1/42) = 0.0235283. Over the week a day's load counts by
# a (1 - a)^(6 - k), k = 0 on Monday: Monday's by a e^(-6/42) = 0.0203962,
# Sunday's by a. The fitness before loses (1 - e^(-1/6)) = 0.153518 of itself:
# from 10, 1.53518. So the gain is
#   0.0203962 x Monday's load + 0.0235283 x Sunday's - 1.53518.
# With short intervals on Monday, 82.276: 1.67812 + 0.0235283 x Sunday's -
# 1.53518 <= 5 means Sunday's load at most (5 - 0.14294) / 0.0235283 = 206.44,
# which is 206.44 / 42.9025 x 60 = 288.7 min of easy riding.


def test_the_ramp_stops_the_easy_riding() -> None:
    # Two key sessions: the first pass leaves Sunday free and has Monday alone,
    # so the second, with every day, puts short intervals on Monday 18:00 and
    # the long ones on Sunday 08:00. No window is left for easy riding, and the
    # two alone are a short week of 135 min whose high time, 44 min, is over
    # 15% x 135 + 15 = 35.25 and whose low time, 50 + 41 = 91 min, is under
    # 85% x 135 - 15 = 99.75: no week, W-DIST broken.
    # One, on Monday 18:00: the slot is Sunday's, 300 min, the top. The ramp
    # allows 288.7 (above): 285 min, one ride, which is fill, not a long ride.
    # 290 min would load Sunday 207.36: a gain of 5.022, over 5.
    found = by_count(ramp_inputs(), target=1_000.0)

    assert found[2].built is None
    assert found[2].broken == ("W-DIST",)
    one = week_of(found[1])
    assert described(one.week) == [
        (MONDAY, time(18, 0), SHORT, 1, 70, "key"),
        (SUNDAY, time(8, 0), OUTDOORS, None, 285, "fill"),
    ]
    assert one.limited_by == "ramp"


def test_without_a_target_the_easy_riding_goes_to_what_the_rules_allow() -> None:
    # The same week with no target: the ramp still stops it at 285 min.
    found = by_count(ramp_inputs(), target=None)

    one = week_of(found[1])
    assert described(one.week)[1] == (SUNDAY, time(8, 0), OUTDOORS, None, 285, "fill")
    assert one.limited_by == "ramp"
    assert one.above_target is False


def test_with_the_ramp_not_judged_the_easy_riding_goes_to_what_the_windows_hold() -> None:
    # The same week with no target and the ramp left out: the slot's 300 min,
    # and 305 is more than it holds.
    found = by_count(ramp_inputs(), target=None, judge_ramp=False)

    one = week_of(found[1])
    assert described(one.week)[1] == (SUNDAY, time(8, 0), OUTDOORS, None, 300, "fill")
    assert one.limited_by == "windows"


def test_key_sessions_alone_above_the_target_are_tried_and_marked() -> None:
    # Target 50. Two key sessions alone load 159.070, over it: only no easy
    # riding is tried from the top down, the top being 0. That is a short week
    # of 135 min whose shares miss (above). From the top up, the target not
    # looked at, 5 to 55 cannot be laid out (a ride lasts at least 60) and 60,
    # one ride on Saturday 08:00 (the largest slot), makes a short week of 195
    # min: high 44 at most 15% x 195 + 15 = 44.25, low 151 at least 85% x 195
    # - 15 = 150.75. It passes: load 159.070 + 42.9025 = 201.973, above its
    # target; 65 lays out and loads more, over 50: the target. One alone,
    # 82.276, is also over it: a
    # short week of 70 min, high 20 at most 15% x 70 + 15 = 25.5 and low 50 at
    # least 85% x 70 - 15 = 44.5. It passes, above its target. The next
    # amount above none that the slots lay out is 60 min, one ride on
    # Saturday at its least (two rides of the bike, too few for the long
    # ride's share): its load, 82.276 + 42.9025 = 125.179, is over 50: the
    # target.
    found = by_count(inputs(), target=50.0)

    two = week_of(found[2])
    assert described(two.week) == [
        (MONDAY, time(18, 0), SHORT, 1, 70, "key"),
        (WEDNESDAY, time(18, 0), LONG, 0, 65, "key"),
        (SATURDAY, time(8, 0), OUTDOORS, None, 60, "fill"),
    ]
    assert two.load == pytest.approx(
        key_load(SHORT, 1) + key_load(LONG, 0) + easy_load(60), abs=1e-9
    )
    assert two.above_target is True
    assert two.limited_by == "target"
    one = week_of(found[1])
    assert described(one.week) == [(MONDAY, time(18, 0), SHORT, 1, 70, "key")]
    assert one.above_target is True
    assert one.load == pytest.approx(key_load(SHORT, 1), abs=1e-9)
    assert one.limited_by == "target"


def test_key_sessions_that_cannot_be_placed_have_no_week() -> None:
    # Only Monday's window holds a key session: two cannot be placed.
    windows = {MONDAY: [window(time(18, 0), time(20, 0))]}

    found = by_count(inputs(windows=windows))

    assert found[2].placed is None
    assert found[2].built is None
    assert found[2].broken == ()
    assert placed(found[1]) == [(MONDAY, time(18, 0), SHORT, 1)]


# A gap: short intervals on Monday 18:00 (the only window that holds a key
# session, so two cannot be placed) and two windows of an hour, Tuesday and
# Thursday 06:00 to 07:00. Each is a slot of the outdoor ride of exactly 60
# min, least and most; the long ride's day, Saturday, has none, so the long
# ride's slot is the earliest of the equal ones, Tuesday's. 60 min is one ride
# at its most; 65 to 115 cannot be laid out (one ride holds at most 60, two at
# least 120); 120 can, two rides of 60 (the week is 190 min, a ride at most
# 40% of it, 76 -> 75, which holds 60).
GAP_WINDOWS: dict[date, list[Window]] = {
    MONDAY: [window(time(18, 0), time(20, 0))],
    TUESDAY: [window(time(6, 0), time(7, 0))],
    THURSDAY: [window(time(6, 0), time(7, 0))],
}


def test_past_a_gap_the_next_amount_laid_out_over_the_target_is_the_target() -> None:
    # Target 140: it leaves 140 - 82.276 = 57.724, 57.724 / 42.9025 x 60 =
    # 80.7 min, the top 85. 85 to 65 cannot be laid out; 60 loads 82.276 +
    # 42.9025 = 125.179, within 140; a short week of 130 min, high 20 at most
    # 15% x 130 + 15 = 34.5, low 110 at least 85% x 130 - 15 = 95.5: it passes.
    # The next amount the slots lay out, 120, loads 82.276 + 85.805 = 168.081,
    # over 140: the target.
    found = by_count(inputs(windows=GAP_WINDOWS), target=140.0)

    one = week_of(found[1])
    assert described(one.week) == [
        (MONDAY, time(18, 0), SHORT, 1, 70, "key"),
        (TUESDAY, time(6, 0), OUTDOORS, None, 60, "fill"),
    ]
    assert one.limited_by == "target"


def test_past_a_gap_the_next_amount_laid_out_over_the_weekly_hours_is_the_hours() -> None:
    # Target 1,000, far off; at most 3 h. The top is 180 - 70 = 110 min. 110
    # to 65 cannot be laid out; 60 passes (above). The next amount the slots
    # lay out, 120, makes 190 min, over 180: the hours.
    found = by_count(
        inputs(windows=GAP_WINDOWS, limits=Limits(max_sessions_per_day=2, weekly_minutes_max=180)),
        target=1_000.0,
    )

    one = week_of(found[1])
    assert described(one.week)[1] == (TUESDAY, time(6, 0), OUTDOORS, None, 60, "fill")
    assert one.limited_by == "hours"


# Short intervals at level 4: a 20 min warm-up, 6 x (5 min high + 2.5 min
# easy), a 15 min cool-down: 80 min, 30 high and 50 low. Monday 18:00 to 20:00
# holds them; Wednesday 06:00 to 08:00 holds the long ones too, but 36 h after
# Monday 18:00, under 48: two cannot be placed. Wednesday's window is a slot
# of the outdoor ride, 60 to 120 min.
# Alone the session is a short week of 80 min (under 4 h): low 50 is under
# 85% x 80 - 15 = 53 and high 30 over 15% x 80 + 15 = 27: W-DIST. With E min
# of easy riding, low 50 + E at least 85% x (80 + E) - 15 and high 30 at most
# 15% x (80 + E) + 15 both need E at least 20; no ride lasts under 60. With 60,
# 140 min: low 110 at least 104, high 30 at most 36: it passes.
MEND_WINDOWS: dict[date, list[Window]] = {
    MONDAY: [window(time(18, 0), time(20, 0))],
    WEDNESDAY: [window(time(6, 0), time(8, 0))],
}


def test_the_least_easy_riding_that_mends_the_key_sessions_is_planned_above_the_target() -> None:
    # Target 110, a little above the key session's load, 104.923: it leaves
    # 5.077, 5.077 / 42.9025 x 60 = 7.1 min, the top 10. 10 and 5 cannot be laid
    # out and none alone breaks W-DIST: nothing passes from the top down. From the top
    # up, the target not looked at, 10 to 55 cannot be laid out and 60 passes:
    # load 104.923 + 42.903 = 147.825, over 110, marked. The next amount laid
    # out, 65 (one ride, two rides of the bike being too few for the long
    # ride's share), loads 151.401, over 110: the target.
    found = by_count(inputs(windows=MEND_WINDOWS, levels={SHORT: 4}), target=110.0)

    assert found[2].placed is None
    one = week_of(found[1])
    assert described(one.week) == [
        (MONDAY, time(18, 0), SHORT, 4, 80, "key"),
        (WEDNESDAY, time(6, 0), OUTDOORS, None, 60, "fill"),
    ]
    assert one.load == pytest.approx(key_load(SHORT, 4) + easy_load(60), abs=1e-9)
    assert one.above_target is True
    assert one.limited_by == "target"


def test_the_same_week_within_a_larger_target_is_not_marked() -> None:
    # Target 150: it leaves 45.077, 63.0 min, the top 65, whose load 151.401 is
    # over 150; 60 loads 147.825, within 150, and passes. Not marked; 65 is the
    # next amount laid out: the target.
    found = by_count(inputs(windows=MEND_WINDOWS, levels={SHORT: 4}), target=150.0)

    one = week_of(found[1])
    assert described(one.week)[1] == (WEDNESDAY, time(6, 0), OUTDOORS, None, 60, "fill")
    assert one.above_target is False
    assert one.limited_by == "target"


def test_a_count_with_no_week_even_above_its_target_names_what_its_top_attempt_broke() -> None:
    # The mend windows with at most 100 min a week and target 110. The top is
    # the least of what the target leaves, 5 min (above), and the hours' 20:
    # 5, which the slots cannot lay out; nor none passes, W-DIST (above). From
    # the top up to what the slots hold, 120 min: 5 to 55 cannot be laid out,
    # and 60 to 120 make 140 to 200 min, over 100: W-HOURS. Nothing passes.
    # The top cannot be laid out, so broken is what the key session alone
    # breaks, worked out above: W-DIST, not empty.
    found = by_count(
        inputs(
            windows=MEND_WINDOWS,
            levels={SHORT: 4},
            limits=Limits(max_sessions_per_day=2, weekly_minutes_max=100),
        ),
        target=110.0,
    )

    assert found[1].placed is not None
    assert found[1].built is None
    assert found[1].broken == ("W-DIST",)
