"""What the week builder refuses (`app.planner.week`): its inputs, and a week it cannot build.

The Polarized file and the usual week of `tests.planner.week_inputs` unless a
test says otherwise. Each refusal is checked with its exact sentence.
"""

import math
from datetime import date, time
from pathlib import Path
from typing import Any

import pytest

from app.athlete.availability import Limits, Window
from app.athlete.preferences import Preferences
from app.planner.model import Snapshot
from app.planner.sessions import anchors
from app.planner.week import Refusal, build_week, needed_templates
from tests.methodology.documents import lthr
from tests.planner.week_inputs import (
    INDOORS,
    LONG,
    OUTDOORS,
    SHORT,
    USUAL_WISHES,
    built,
    inputs,
    key_at,
    polarized,
    window,
)
from tests.validation.weeks import BEFORE, DAYS, MONDAY, TUESDAY, methodology, set_rule

NO_FTP = "A week cannot be planned without an FTP."
NO_LTHR = "Easy rides outdoors and sessions by heart rate cannot be planned without an LTHR."
NO_WINDOW = "No window of the week is long enough for a key session."
CANNOT_BE_PLACED = (
    "The week's windows cannot hold the key sessions the methodology asks for "
    "and keep its rules between them."
)
NO_WEEK_PASSES = "No week that the windows can hold passes the methodology's rules."

INDOOR_WISHES = Preferences(long_ride_day="sat", rest_day="fri", easy_rides="trainer")


# --- the inputs ---------------------------------------------------------------------------


@pytest.mark.parametrize("level", [-1, 1.5, True, "1"])
def test_a_level_that_is_not_a_whole_number_from_zero_is_refused(level: Any) -> None:
    with pytest.raises(ValueError, match="level"):
        inputs(levels={"bike_short_intervals": level})


@pytest.mark.parametrize("fitness", [math.nan, math.inf, -math.inf, True])
def test_a_fitness_that_is_not_a_finite_number_is_refused(fitness: Any) -> None:
    with pytest.raises(ValueError, match="fitness"):
        inputs(fitness=fitness)


def test_a_level_of_zero_and_a_negative_fitness_are_accepted() -> None:
    # A fitness may be below zero on paper: it is what the caller worked out.
    given = inputs(levels={"bike_short_intervals": 0}, fitness=-1.0)

    assert given.levels == {"bike_short_intervals": 0}


# --- the thresholds -----------------------------------------------------------------------


def test_no_ftp_is_refused() -> None:
    answer = build_week(inputs(snapshot=Snapshot(ftp=None, lthr=160.0)))

    assert answer == Refusal("no_ftp", NO_FTP, ())


def test_no_ftp_comes_before_no_lthr() -> None:
    answer = build_week(inputs(snapshot=Snapshot(ftp=None, lthr=None)))

    assert answer == Refusal("no_ftp", NO_FTP, ())


def test_no_ftp_is_refused_in_a_week_of_no_planned_days() -> None:
    answer = build_week(inputs(target=0.0, planned_days=0, snapshot=Snapshot(ftp=None, lthr=160.0)))

    assert answer == Refusal("no_ftp", NO_FTP, ())


def test_no_lthr_with_easy_rides_outdoors_is_refused() -> None:
    # The usual preferences ride outdoors, and the outdoor ride is by heart rate.
    answer = build_week(inputs(snapshot=Snapshot(ftp=250.0, lthr=None)))

    assert answer == Refusal("no_lthr", NO_LTHR, ())


def test_no_lthr_with_a_key_session_by_heart_rate_is_refused(tmp_path: Path) -> None:
    # The made-up file's tempo session works by heart rate here, which only a
    # file without key_bike_power_sessions_on_trainer may say; easy rides indoors.
    # Every step of it by heart rate, as a workout has one target kind (spec 14.3, R46).
    def tempo_by_heart_rate(data: dict[str, Any]) -> None:
        set_rule(data, "key_bike_power_sessions_on_trainer")
        tempo = data["key_sessions"]["templates"][1]
        tempo["steps"][0]["target"] = lthr(0.6, 0.7, 0.5, 0.6)
        tempo["steps"][1]["target"] = lthr(0.85, 0.9, 0.8, 0.9)
        tempo["steps"][2]["target"] = lthr(0.6, 0.7, 0.5, 0.6)

    loaded = methodology(tmp_path, tempo_by_heart_rate)
    given = inputs(
        loaded,
        snapshot=Snapshot(ftp=250.0, lthr=None),
        preferences=INDOOR_WISHES,
        levels={},
    )

    assert build_week(given) == Refusal("no_lthr", NO_LTHR, ())


def test_the_templates_a_week_needs_are_its_key_ones_and_its_easy_rides_where_preferred() -> None:
    # The Polarized file's build phase: its two key templates, then the easy
    # ride of the environment the athlete prefers.
    phase = polarized().phase("build")

    outdoors = needed_templates(phase, USUAL_WISHES)
    indoors = needed_templates(phase, INDOOR_WISHES)

    assert [one.id for one in outdoors if one.sport == "bike"] == [SHORT, LONG, OUTDOORS]
    assert [one.id for one in indoors if one.sport == "bike"] == [SHORT, LONG, INDOORS]
    # Since step 7 of stage 3 the file holds runs and swims, and the list takes
    # their templates of the phase too: every key one, and the run outdoors
    # beside the outdoor ride. None has a target by heart rate, so what the list
    # is read for, whether a week needs an LTHR (`needs_lthr`), is as it was
    # until the triathlon week builder (step 9) reads the sports.
    others = [one for one in (*outdoors, *indoors) if one.sport != "bike"]
    assert [one.id for one in outdoors if one.sport != "bike"] == [
        "run_short_intervals",
        "run_long_intervals",
        "swim_short_intervals",
        "swim_long_intervals",
        "run_endurance_outdoor",
    ]
    assert all("lthr" not in anchors(one) for one in others)


def test_no_lthr_with_easy_rides_indoors_builds_the_week_on_the_trainer() -> None:
    # The outdoor ride cannot be resolved and is simply not used: every easy
    # ride is the indoor one, by power.
    given = inputs(snapshot=Snapshot(ftp=250.0, lthr=None), preferences=INDOOR_WISHES)

    week = built(build_week(given), given)

    easy = [one for one in week.week.sessions if not one.key]
    assert easy
    assert {one.template_id for one in easy} == {INDOORS}


# --- a week that cannot be built ----------------------------------------------------------

AN_HOUR_A_DAY: dict[date, list[Window]] = {day: [window(time(6, 0), time(7, 0))] for day in DAYS}


def test_no_window_long_enough_for_a_key_session_is_refused() -> None:
    # Every day has an hour, from 06:00; Tuesday has three more hours in the
    # evening, for swimming only. The least count tried is one key session,
    # short intervals at level 1, 70 min: no window that allows the bike lasts
    # that long.
    windows = {
        **AN_HOUR_A_DAY,
        TUESDAY: [window(time(6, 0), time(7, 0)), window(time(18, 0), time(21, 0), "swim")],
    }

    answer = build_week(inputs(windows=windows))

    assert answer == Refusal("no_window_for_a_key_session", NO_WINDOW, ())


def test_key_sessions_the_windows_hold_but_the_rules_do_not_allow_are_refused() -> None:
    # Short intervals on Sunday 22 at 18:00, so this week starts on the long
    # ones, 65 min. Only Monday's window, 18:00 to 20:00, holds them, 24 h
    # after Sunday's: under the 48 h between key sessions (and a second hard
    # day in a row). Every other window lasts an hour.
    windows = {**AN_HOUR_A_DAY, MONDAY: [window(time(18, 0), time(20, 0))]}
    before = (key_at(SHORT, 1, BEFORE[6], time(18, 0)),)

    answer = build_week(inputs(windows=windows, before=before))

    assert answer == Refusal("key_sessions_cannot_be_placed", CANNOT_BE_PLACED, ())


def test_a_week_whose_least_key_sessions_break_the_rules_is_refused_with_what_broke() -> None:
    # Short intervals at level 4: a 20 min warm-up, 6 x (5 min high + 2.5 min
    # easy), a 15 min cool-down: 80 min, 30 high and 50 low. Only Monday's
    # window, 18:00 to 20:00, holds them, so two cannot be placed; every other
    # window lasts 40 min, under the least of either easy ride (45 min
    # indoors, 60 outdoors), so there is no slot and the top is no easy
    # riding. At most 1 h a week.
    # One key session alone, on Monday: a short week of 80 min (under 4 h).
    #   W-DIST: low 50 is under 85% x 80 - 15 = 53; high 30 is over
    #   15% x 80 + 15 = 27. Reported once.
    #   W-HOURS: 80 min is over 60.
    windows = {
        **{day: [window(time(6, 0), time(6, 40))] for day in DAYS},
        MONDAY: [window(time(18, 0), time(20, 0))],
    }
    given = inputs(
        windows=windows,
        levels={SHORT: 4},
        limits=Limits(max_sessions_per_day=2, weekly_minutes_max=60),
    )

    answer = build_week(given)

    assert answer == Refusal("no_week_passes", NO_WEEK_PASSES, ("W-DIST", "W-HOURS"))
