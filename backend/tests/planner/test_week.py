"""The week builder: `app.planner.week.build_week`.

The Polarized file, the usual week and the usual preferences of
`tests.planner.week_inputs` unless a test says otherwise. Every count,
template, level, day, start, length and distance expected is worked out by
hand beside it, in minutes. How much easy riding each count of key sessions
gets, and what stopped it, is worked out in `test_week_counts.py` for the same
weeks; here the counts are compared.

The distance of a week from the phase's shares is the sum over the three zones
of |share - target|. With no moderate time and low the rest, it is twice
|high share - the high target|. The Polarized build phase aims at 7% high.
"""

from datetime import time
from pathlib import Path
from typing import Any

import pytest

from app.athlete.availability import Limits
from app.athlete.preferences import Preferences
from app.planner.model import PlannedWeek
from app.planner.week import BuiltWeek, build_week
from tests.planner.week_inputs import (
    LONG,
    OUTDOORS,
    SHORT,
    Recorded,
    built,
    described,
    easy_load,
    inputs,
    key_load,
    window,
)
from tests.validation.weeks import (
    DAYS,
    MONDAY,
    SATURDAY,
    SUNDAY,
    TUESDAY,
    WEDNESDAY,
    WEEK,
    methodology,
)

INDOORS_WISHES = Preferences(long_ride_day="sat", rest_day="fri", easy_rides="trainer")
INTERVALS = "bike_made_up_intervals"
TEMPO = "bike_made_up_tempo"


def keys_of(week: BuiltWeek) -> int:
    return sum(one.key for one in week.week.sessions)


# --- a whole week -----------------------------------------------------------------------


def test_a_whole_week_of_the_polarized_build_phase() -> None:
    # Target 480, a fitness of 60, no week before, short intervals at level 1
    # and long ones at level 0.
    # Two key sessions, the short ones first by the file's order: short
    # intervals on Monday 18:00, the first window, Friday (rest) and Saturday
    # (long ride) left free; the long ones on Wednesday 18:00, 48 h later.
    # Easy riding 445 min, the target's (`test_week_counts`): Saturday 230,
    # the long ride; Sunday 110; Tuesday 105. High 44 of 580 min: distance
    # 2 x |0.07586 - 0.07| = 0.01172.
    # One key session would have 555 min of easy riding, high 20 of 625:
    # distance 2 x |0.032 - 0.07| = 0.076. Two are nearer.
    given = inputs()

    week = built(build_week(given), given)

    assert described(week.week) == [
        (MONDAY, time(18, 0), SHORT, 1, 70, "key"),
        (TUESDAY, time(6, 0), OUTDOORS, None, 105, "fill"),
        (WEDNESDAY, time(18, 0), LONG, 0, 65, "key"),
        (SATURDAY, time(8, 0), OUTDOORS, None, 230, "long"),
        (SUNDAY, time(8, 0), OUTDOORS, None, 110, "fill"),
    ]
    assert week.week.week == WEEK
    assert week.week.phase == "build"
    # 82.276 + 76.794 + 445 / 60 x 42.9025 = 477.264, at most 480.
    assert week.load == pytest.approx(
        key_load(SHORT, 1) + key_load(LONG, 0) + easy_load(105) + easy_load(230) + easy_load(110),
        abs=1e-9,
    )
    assert week.load <= 480.0
    assert week.limited_by == "target"
    assert week.above_target is False


def test_equal_inputs_give_an_equal_answer() -> None:
    assert build_week(inputs()) == build_week(inputs())


# --- what stopped the easy riding --------------------------------------------------------


def test_the_weekly_hours_stop_the_chosen_week() -> None:
    # At most 7 h, target 1,000 (`test_week_counts`): two key sessions get 285
    # min, high 44 of 420, distance 2 x (0.10476 - 0.07) = 0.0695; one gets
    # 350, high 20 of 420, distance 2 x (0.07 - 0.04762) = 0.0448. One is
    # nearer.
    given = inputs(limits=Limits(max_sessions_per_day=2, weekly_minutes_max=420), target=1_000.0)

    week = built(build_week(given), given)

    assert keys_of(week) == 1
    assert sum(one.seconds for one in week.week.sessions) == 420 * 60
    assert week.limited_by == "hours"


def test_the_windows_stop_the_chosen_week() -> None:
    # Target 2,000, a fitness of 80 (`test_week_counts`): two key sessions get
    # every slot's most, 720 min, high 44 of 855, distance 2 x (0.07 - 0.05146)
    # = 0.0371; one gets 595, stopped by its high share, 20 of 665, distance
    # 2 x (0.07 - 0.03008) = 0.0798. Two are nearer.
    given = inputs(fitness=80.0, target=2_000.0)

    week = built(build_week(given), given)

    assert keys_of(week) == 2
    assert sum(one.seconds for one in week.week.sessions) == 855 * 60
    assert week.limited_by == "windows"


def test_the_ramp_stops_the_chosen_week() -> None:
    # Two windows, Monday 18:00 to 20:00 and Sunday 08:00 to 13:00, a fitness
    # of 10 (`test_week_counts`): two key sessions have no week; one has 285 min
    # of easy riding on Sunday, stopped by the ramp.
    given = inputs(
        windows={
            MONDAY: [window(time(18, 0), time(20, 0))],
            SUNDAY: [window(time(8, 0), time(13, 0))],
        },
        preferences=Preferences(long_ride_day="sun", rest_day=None, easy_rides="outdoor"),
        fitness=10.0,
        target=1_000.0,
    )

    week = built(build_week(given), given)

    assert described(week.week) == [
        (MONDAY, time(18, 0), SHORT, 1, 70, "key"),
        (SUNDAY, time(8, 0), OUTDOORS, None, 285, "fill"),
    ]
    assert week.limited_by == "ramp"


# --- the count chosen -------------------------------------------------------------------


def test_a_small_target_chooses_one_key_session() -> None:
    # Target 300.
    # Two key sessions, load 159.070: (300 - 159.070) / 42.9025 x 60 = 197.1,
    # the top 200; at 200 the load is 302.078, at 195 298.503: 195 min, high 44
    # of 330, distance 2 x (0.13333 - 0.07) = 0.1267.
    # One, 82.276: 217.724 / 42.9025 x 60 = 304.5, the top 305; at 305 the load
    # is 300.364, at 300 296.789: 300 min, high 20 of 370, distance
    # 2 x (0.07 - 0.05405) = 0.0319. One is nearer.
    #   Two rides of the bike are too few for the long ride's share: Saturday
    #   alone holds 300, its most, one ride, which is fill.
    given = inputs(target=300.0)

    week = built(build_week(given), given)

    assert described(week.week) == [
        (MONDAY, time(18, 0), SHORT, 1, 70, "key"),
        (SATURDAY, time(8, 0), OUTDOORS, None, 300, "fill"),
    ]
    assert week.limited_by == "target"


def tie(data: dict[str, Any]) -> None:
    """The made-up file with one key template, intervals, and shares aimed so that one and
    two key sessions tie in a week of 600 min."""
    data["key_sessions"]["templates"] = data["key_sessions"]["templates"][:1]
    data["intensity_distribution"]["zones"] = {
        "low": {"target": 0.9775, "min": 0.5, "max": 1.0},
        "moderate": {"target": 0.0, "min": 0.0, "max": 0.3},
        "high": {"target": 0.0225, "min": 0.0, "max": 0.5},
    }
    del data["phases"]


def test_a_tie_goes_to_more_key_sessions(tmp_path: Path) -> None:
    # The made-up file, its intervals at level 0: a 10 min warm-up, 3 x (3 min
    # high + 2 min easy), a 5 min cool-down, 30 min, 9 of them high. With one
    # template, two key sessions are two of it. At most 10 h a week; target
    # 2,000, far off; easy rides outdoors, 1 h to 3 h.
    # One key session: Monday 18:00; the hours leave 570 min. Two: Monday and
    # Wednesday 18:00 (Tuesday 06:00 is 12 h after Monday 18:00, under the
    # file's 36 h); the hours leave 540. The slots hold both (Saturday 180,
    # Sunday 180 and 120 a weekday): each week is 600 min.
    #   One: high 9 of 600, 0.015, low 0.985: |0.985 - 0.9775| + 0 +
    #   |0.015 - 0.0225| = 0.015.
    #   Two: high 18 of 600, 0.03, low 0.97: 0.0075 + 0 + 0.0075 = 0.015.
    # A tie: two key sessions.
    loaded = methodology(tmp_path, tie)
    given = inputs(
        loaded,
        target=2_000.0,
        limits=Limits(max_sessions_per_day=2, weekly_minutes_max=600),
        levels={},
    )

    week = built(build_week(given), given)

    assert [(one.day, one.template_id) for one in week.week.sessions if one.key] == [
        (MONDAY, INTERVALS),
        (WEDNESDAY, INTERVALS),
    ]
    assert sum(one.seconds for one in week.week.sessions) == 600 * 60
    assert week.limited_by == "hours"


def wide(data: dict[str, Any]) -> None:
    """The made-up file with shares that any week keeps."""
    data["intensity_distribution"]["zones"] = {
        "low": {"target": 0.7, "min": 0.0, "max": 1.0},
        "moderate": {"target": 0.2, "min": 0.0, "max": 1.0},
        "high": {"target": 0.1, "min": 0.0, "max": 1.0},
    }


def test_a_week_within_its_target_comes_before_a_nearer_one_above_it(tmp_path: Path) -> None:
    # The made-up file with wide shares; easy rides indoors, 45 min at least.
    # Intervals at level 0 (30 min: low 21, high 9; load 31.760) then tempo
    # (35 min: low 15, moderate 20; load 33.997). Target 40.
    # Two key sessions alone load 65.757, over 40: only no easy riding, above
    # the target. Shares low 36, moderate 20, high 9 of 65 min: distance
    # |0.5538 - 0.7| + |0.3077 - 0.2| + |0.1385 - 0.1| = 0.2923.
    # One, 31.760: the target leaves 8.240, (8.240 / 36 x 60) = 13.7 min, the
    # top 15, and no easy ride lasts under 45: no easy riding, within the
    # target. Shares low 0.7, high 0.3: distance 0 + 0.2 + 0.2 = 0.4.
    # Two are nearer but above the target: one.
    # What stopped it: the next amount above none that the slots lay out is
    # 45 min, one ride indoors at its least (two rides of the bike, too few
    # for the long ride's share). Its load, 31.760 + 0.75 x 36 = 58.760, is
    # over 40: the target.
    loaded = methodology(tmp_path, wide)
    given = inputs(loaded, target=40.0, preferences=INDOORS_WISHES, levels={})

    week = built(build_week(given), given)

    assert described(week.week) == [(MONDAY, time(18, 0), INTERVALS, 0, 30, "key")]
    assert week.above_target is False
    assert week.limited_by == "target"


def test_when_every_week_is_above_its_target_the_lowest_load_is_chosen(tmp_path: Path) -> None:
    # The same with a target of 20: two key sessions alone load 65.757, one
    # 31.760, both over it. The lower: one, marked, with no easy riding.
    loaded = methodology(tmp_path, wide)
    given = inputs(loaded, target=20.0, preferences=INDOORS_WISHES, levels={})

    week = built(build_week(given), given)

    assert described(week.week) == [(MONDAY, time(18, 0), INTERVALS, 0, 30, "key")]
    assert week.above_target is True
    assert week.load == pytest.approx(key_load(INTERVALS, 0, loaded), abs=1e-9)


def test_the_least_key_sessions_alone_above_the_target_are_built_and_marked() -> None:
    # The Polarized file, target 50 (`test_week_counts`): two key sessions
    # alone are over it and their shares miss; one alone, 82.276, is over it
    # and passes. It is built, marked, with no easy riding.
    given = inputs(target=50.0)

    week = built(build_week(given), given)

    assert described(week.week) == [(MONDAY, time(18, 0), SHORT, 1, 70, "key")]
    assert week.above_target is True
    assert week.load == pytest.approx(key_load(SHORT, 1), abs=1e-9)


# --- planned days -----------------------------------------------------------------------


def test_a_week_of_fewer_planned_days_may_have_no_key_session_and_reads_only_its_days() -> None:
    # An event on Thursday: Monday to Wednesday are planned, target 150. Their
    # windows last an hour each, under either key session (65 min the
    # shorter); Thursday to Sunday hold long windows that are never read.
    # Two and one key session cannot be placed, and with fewer than seven
    # planned days no key session is tried too. The three hours are slots of
    # the outdoor ride (1 h at least). The long ride's day, Saturday, is not
    # planned, so the long ride's slot is the largest, all equal, on the
    # earliest day: Monday. The target allows
    # 150 / 42.9025 x 60 = 209.8 min, up to 210; the slots hold 180: 180 min,
    # three rides of 60. A short week of 3 h, all low: high 0 is at least
    # 3% x 180 - 15, below zero. 185 min is more than the slots hold.
    windows = Recorded(
        {
            MONDAY: [window(time(18, 0), time(19, 0))],
            TUESDAY: [window(time(6, 0), time(7, 0))],
            WEDNESDAY: [window(time(18, 0), time(19, 0))],
            **{day: [window(time(6, 0), time(12, 0))] for day in DAYS[3:]},
        }
    )
    given = inputs(windows=windows, planned_days=3, target=150.0)

    answer = build_week(given)

    assert windows.asked <= {MONDAY, TUESDAY, WEDNESDAY}
    assert not windows.walked
    week = built(answer, given)
    assert described(week.week) == [
        (MONDAY, time(18, 0), OUTDOORS, None, 60, "long"),
        (TUESDAY, time(6, 0), OUTDOORS, None, 60, "fill"),
        (WEDNESDAY, time(18, 0), OUTDOORS, None, 60, "fill"),
    ]
    assert week.load == pytest.approx(3 * easy_load(60), abs=1e-9)
    assert week.limited_by == "windows"


def test_a_week_of_no_planned_days_is_built_empty_and_reads_no_window() -> None:
    windows = Recorded({day: [window(time(6, 0), time(12, 0))] for day in DAYS})
    given = inputs(windows=windows, planned_days=0, target=0.0)

    answer = build_week(given)

    assert answer == BuiltWeek(
        week=PlannedWeek(week=WEEK, phase="build", sessions=()),
        load=0.0,
        limited_by="windows",
        above_target=False,
    )
    assert windows.asked == set()
    assert not windows.walked
