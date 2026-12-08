"""Where the easy sessions of each sport go: `app.planner.fill.slots_by_sport` (step 9 of
stage 3).

The shipped Polarized file's build phase (spec 9.3), whose fill templates are, by
sport, in minutes:

    bike  trainer     45 to 120      run  outdoor     30 to 150
    bike  outdoor     60 to 300      run  treadmill   30 to 60
                                     swim pool        30 to 75

(the swim in open water is never used), at most two sessions a day, and the
thresholds of `PACES` (an FTP, an LTHR, a threshold pace and a CSS). The week
runs from Monday 23 to Sunday 29 November 2026 (`tests.validation.weeks`).
Each sport's share of the week is 0.50, 0.30 and 0.20 (`SHARES`), and how far
behind its share a sport is, is its seconds over its share. A slot is written
(day, start of its window, template, least, most), least and most in minutes,
and every expected slot is worked out by hand beside it.
"""

from collections.abc import Mapping, Sequence
from datetime import date, time
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
import yaml

from app.athlete.availability import Limits, Window
from app.athlete.preferences import Preferences
from app.methodology.loader import INSTALLED_DIR, load_file
from app.methodology.schema import Methodology, Sport
from app.planner.fill import (
    LONG_SPORTS,
    RUN_FILL_ENVIRONMENTS,
    SHARES,
    SWIM_FILL_ENVIRONMENTS,
    Slot,
    fill_slots,
    furthest_behind,
    planned_shares,
    slots_by_sport,
)
from app.planner.model import PlannedSession
from app.planner.week import RUN_FILL_ENVIRONMENTS as WEEKS_RUN_ENVIRONMENTS
from app.planner.week import SWIM_FILL_ENVIRONMENTS as WEEKS_SWIM_ENVIRONMENTS
from tests.methodology.documents import write
from tests.planner.week_inputs import polarized
from tests.validation.weeks import (
    BEFORE,
    DAYS,
    FRIDAY,
    MONDAY,
    PACES,
    SATURDAY,
    SUNDAY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
    key_ride,
    ride,
    run,
    swim,
)

MINUTE = 60

RIDE_OUTDOORS = "bike_endurance_outdoor"
RUN_OUTDOORS = "run_endurance_outdoor"
RUN_TREADMILL = "run_endurance_treadmill"
SWIM_POOL = "swim_endurance_pool"

EVERY: tuple[Sport, ...] = ("bike", "run", "swim")

TWO_A_DAY = Limits(max_sessions_per_day=2, weekly_minutes_max=None)
ONE_A_DAY = Limits(max_sessions_per_day=1, weekly_minutes_max=None)

OUTDOORS = Preferences(long_ride_day=None, rest_day=None, easy_rides="outdoor")


def phase() -> Methodology:
    return polarized().phase("build")


def window(start: time, end: time, *sports: str) -> Window:
    return Window(start=start, end=end, sports=sports or None)


def slots_of(
    windows: Mapping[date, Sequence[Window]],
    *,
    sports: Sequence[Sport],
    keys: Sequence[PlannedSession] = (),
    limits: Limits = TWO_A_DAY,
    preferences: Preferences = OUTDOORS,
    before: Sequence[PlannedSession] = (),
    of: Methodology | None = None,
) -> dict[Sport, tuple[Slot, ...]]:
    return slots_by_sport(
        phase=of if of is not None else phase(),
        days=DAYS,
        windows=windows,
        keys=keys,
        limits=limits,
        preferences=preferences,
        snapshot=PACES,
        sports=sports,
        before=before,
    )


def described(found: Sequence[Slot]) -> list[tuple[date, time, str, int, int]]:
    return [
        (one.day, one.window.start, one.template.id, one.least // MINUTE, one.most // MINUTE)
        for one in found
    ]


def key_run(day: date, start: time = time(6, 0)) -> PlannedSession:
    """A key run of one hour (`tests.validation.weeks.run`): only its day, start, sport and
    seconds are read here."""
    return run(day=day, start=start, key=True)


# --- the defaults ------------------------------------------------------------------------


def test_the_shares_and_the_sports_with_a_long_session_are_the_defaults() -> None:
    assert SHARES == {"bike": 0.50, "run": 0.30, "swim": 0.20}
    assert set(LONG_SPORTS) == {"bike", "run"}
    assert RUN_FILL_ENVIRONMENTS == ("outdoor", "treadmill")
    assert SWIM_FILL_ENVIRONMENTS == ("pool",)
    # One source of truth: the week builder reads the same tuples.
    assert WEEKS_RUN_ENVIRONMENTS is RUN_FILL_ENVIRONMENTS
    assert WEEKS_SWIM_ENVIRONMENTS is SWIM_FILL_ENVIRONMENTS


def test_the_furthest_behind_is_the_lowest_seconds_over_share() -> None:
    # 3,600 / 0.5 = 7,200; 1,800 / 0.3 = 6,000; 1,500 / 0.2 = 7,500: the run.
    assert furthest_behind({"bike": 3_600, "run": 1_800, "swim": 1_500}, EVERY) == "run"
    # Only among those named: the bike's 7,200 under the swim's 7,500.
    assert furthest_behind({"bike": 3_600, "run": 1_800, "swim": 1_500}, ("bike", "swim")) == (
        "bike"
    )
    # A sport not in the mapping has no seconds: 0.
    assert furthest_behind({"bike": 60}, EVERY) == "run"


def test_a_tie_goes_to_the_earlier_sport_exactly() -> None:
    # 3,000 / 0.5 = 1,800 / 0.3 = 1,200 / 0.2 = 6,000: a tie, compared as exact
    # fractions.
    seconds: dict[Sport, int] = {"bike": 3_000, "run": 1_800, "swim": 1_200}

    assert furthest_behind(seconds, EVERY) == "bike"
    assert furthest_behind(seconds, ("run", "swim")) == "run"
    assert furthest_behind({}, ("swim", "run")) == "run"


def test_no_sport_to_choose_from_is_a_value_error() -> None:
    with pytest.raises(ValueError, match="empty"):
        furthest_behind({}, ())


def test_the_shares_with_no_brief_are_rescaled_over_the_sports_planned() -> None:
    # 0.5, 0.3 and 0.2; without the bike 0.3 / 0.5 and 0.2 / 0.5; without the run
    # 0.5 / 0.7 and 0.2 / 0.7; alone, the whole.
    assert dict(planned_shares(EVERY)) == {
        "bike": Fraction(1, 2),
        "run": Fraction(3, 10),
        "swim": Fraction(1, 5),
    }
    assert dict(planned_shares(("swim", "run"))) == {"run": Fraction(3, 5), "swim": Fraction(2, 5)}
    assert list(planned_shares(("swim", "bike"))) == ["bike", "swim"]
    assert dict(planned_shares(("swim", "bike"))) == {
        "bike": Fraction(5, 7),
        "swim": Fraction(2, 7),
    }
    assert dict(planned_shares(("run",))) == {"run": Fraction(1)}


def test_the_shares_with_no_brief_need_a_sport_and_are_read_only() -> None:
    with pytest.raises(ValueError, match="one sport or more"):
        planned_shares(())
    shares = planned_shares(EVERY)
    with pytest.raises(TypeError):
        shares["bike"] = Fraction(1)  # type: ignore[index]


# --- the week of three sports ------------------------------------------------------------


def test_a_week_of_three_sports_hands_its_windows_out_by_the_rules() -> None:
    # Monday to rest; Tuesday to Friday 06:00 to 07:30, Saturday 08:00 to 12:00 and
    # Sunday 08:00 to 11:00, each for any sport; the long ride on Saturday, no long
    # run's day, easy rides outdoors. A key ride of one hour in Tuesday's window and
    # a key run of one hour in Thursday's.
    windows = {
        TUESDAY: [window(time(6, 0), time(7, 30))],
        WEDNESDAY: [window(time(6, 0), time(7, 30))],
        THURSDAY: [window(time(6, 0), time(7, 30))],
        FRIDAY: [window(time(6, 0), time(7, 30))],
        SATURDAY: [window(time(8, 0), time(12, 0))],
        SUNDAY: [window(time(8, 0), time(11, 0))],
    }
    wishes = Preferences(long_ride_day="sat", rest_day="mon", easy_rides="outdoor")
    keys = [key_ride(TUESDAY), key_run(THURSDAY)]

    found = slots_of(windows, sports=EVERY, keys=keys, preferences=wishes)

    # Candidates: Tuesday's and Thursday's windows hold key sessions. Wednesday's
    # and Friday's 90 min: a ride outdoors 60 to 90, a run outdoors 30 to 90, a
    # swim 30 to 75. Saturday's 240: a ride 60 to 240, a run 30 to 150, a swim 30
    # to 75. Sunday's 180: a ride 60 to 180, a run 30 to 150, a swim 30 to 75.
    #
    # 1. The long ride: Saturday, its day, 240.
    # 2. The long run: Saturday's window is taken; Sunday is the day after the
    #    long ride and is left out; Wednesday and Friday, both 90 and neither
    #    with a key session: the earlier, Wednesday.
    # 3. Seconds: the bike 3,600 + 14,400 = 18,000, over 0.5 is 36,000; the run
    #    3,600 + 5,400 = 9,000, over 0.3 is 30,000; the swim 0. The swim takes
    #    one of Friday and Sunday, both shared and on days with no session yet,
    #    both 75: the earlier, Friday. Its 4,500 over 0.2 is 22,500, still the
    #    lowest: it takes Sunday. Nothing is left.
    assert described(found["bike"]) == [(SATURDAY, time(8, 0), RIDE_OUTDOORS, 60, 240)]
    assert described(found["run"]) == [(WEDNESDAY, time(6, 0), RUN_OUTDOORS, 30, 90)]
    assert described(found["swim"]) == [
        (FRIDAY, time(6, 0), SWIM_POOL, 30, 75),
        (SUNDAY, time(8, 0), SWIM_POOL, 30, 75),
    ]


def test_the_sport_furthest_behind_takes_the_next_slot() -> None:
    # The bike and the run, no key session, no long ride's day; four windows of 90
    # minutes, Monday to Thursday, and one of four hours on Saturday.
    windows = {day: [window(time(6, 0), time(7, 30))] for day in DAYS[:4]}
    windows[SATURDAY] = [window(time(8, 0), time(12, 0))]

    found = slots_of(windows, sports=("bike", "run"))

    # 1. The long ride: the largest, Saturday, 240.
    # 2. The long run: Sunday is the day after it and holds no window anyway;
    #    the four left are 90 each: Monday.
    # 3. The bike 14,400 / 0.5 = 28,800, the run 5,400 / 0.3 = 18,000: the run
    #    takes Tuesday (the earliest of equals on days with no session). The run
    #    10,800 / 0.3 = 36,000 is now past the bike's 28,800: the bike takes
    #    Wednesday, 19,800 / 0.5 = 39,600. The run, 36,000, takes Thursday.
    assert [one.day for one in found["bike"]] == [SATURDAY, WEDNESDAY]
    assert [one.day for one in found["run"]] == [MONDAY, TUESDAY, THURSDAY]


# --- which window ------------------------------------------------------------------------


def test_a_window_that_allows_only_the_swim_goes_to_the_swim_first() -> None:
    # The bike and the swim. Wednesday 2 h for any sport, Thursday 1 h for the swim
    # alone, Saturday 4 h for any sport; the long ride on Saturday.
    windows = {
        WEDNESDAY: [window(time(6, 0), time(8, 0))],
        THURSDAY: [window(time(6, 0), time(7, 0), "swim")],
        SATURDAY: [window(time(8, 0), time(12, 0))],
    }
    wishes = Preferences(long_ride_day="sat", rest_day=None, easy_rides="outdoor")

    found = slots_of(windows, sports=("bike", "swim"), preferences=wishes)

    # The long ride: Saturday, 240; the bike's 14,400 / 0.5 = 28,800 against the
    # swim's 0. The swim: Thursday's window no other planned sport may take comes
    # before Wednesday's larger one (75 against 60). Then 3,600 / 0.2 = 18,000 is
    # still under 28,800: the swim takes Wednesday too.
    assert described(found["bike"]) == [(SATURDAY, time(8, 0), RIDE_OUTDOORS, 60, 240)]
    assert described(found["swim"]) == [
        (THURSDAY, time(6, 0), SWIM_POOL, 30, 60),
        (WEDNESDAY, time(6, 0), SWIM_POOL, 30, 75),
    ]


def test_a_slot_on_a_day_with_no_session_comes_before_a_larger_one_on_a_day_with_one() -> None:
    # The swim alone. A key swim in Wednesday's morning window; Wednesday's
    # evening window of 75 min, Friday's of 45 min.
    windows = {
        WEDNESDAY: [window(time(6, 0), time(7, 0)), window(time(18, 0), time(19, 15))],
        FRIDAY: [window(time(6, 0), time(6, 45))],
    }
    key_swim = swim(day=WEDNESDAY, start=time(6, 0), key=True)

    found = slots_of(windows, sports=("swim",), keys=[key_swim])

    # Friday holds no session: its 45 before Wednesday's 75.
    assert described(found["swim"]) == [
        (FRIDAY, time(6, 0), SWIM_POOL, 30, 45),
        (WEDNESDAY, time(18, 0), SWIM_POOL, 30, 75),
    ]


def changed_shipped(tmp_path: Path, change: Any) -> Methodology:
    data: dict[str, Any] = yaml.safe_load(
        (INSTALLED_DIR / "polarized_80_20.yaml").read_text(encoding="utf-8")
    )
    change(data)
    return load_file(write(tmp_path, data, "polarized_80_20.yaml")).phase("build")


def test_a_run_goes_to_the_treadmill_only_where_no_outdoor_template_fits(tmp_path: Path) -> None:
    # The run outdoors from 45 min, so that a window of 40 min fits only the
    # treadmill (30 to 60).
    def outdoor_from_45(data: dict[str, Any]) -> None:
        for one in data["fill_sessions"]["templates"]:
            if one["id"] == RUN_OUTDOORS:
                one["duration"] = {"min": "45m", "max": "2h30m"}

    windows = {
        MONDAY: [window(time(6, 0), time(6, 40))],
        WEDNESDAY: [window(time(6, 0), time(8, 0))],
    }

    found = slots_of(windows, sports=("run",), of=changed_shipped(tmp_path, outdoor_from_45))

    # The long run: the largest, Wednesday's 2 h outdoors (45 to 120). Monday's
    # 40 min: outdoors needs 45, the treadmill takes it, 30 to 40.
    assert described(found["run"]) == [
        (WEDNESDAY, time(6, 0), RUN_OUTDOORS, 45, 120),
        (MONDAY, time(6, 0), RUN_TREADMILL, 30, 40),
    ]


def test_a_swim_is_never_in_open_water(tmp_path: Path) -> None:
    # The pool taken out of the file: a swim has no template left.
    def no_pool(data: dict[str, Any]) -> None:
        templates = data["fill_sessions"]["templates"]
        data["fill_sessions"]["templates"] = [one for one in templates if one["id"] != SWIM_POOL]

    found = slots_of(
        {MONDAY: [window(time(6, 0), time(8, 0))]},
        sports=("swim",),
        of=changed_shipped(tmp_path, no_pool),
    )

    assert found == {"swim": ()}


# --- what a day may hold -----------------------------------------------------------------


def test_a_day_at_its_most_sessions_takes_no_more() -> None:
    # The run and the swim, one session a day; Wednesday has two windows.
    windows = {WEDNESDAY: [window(time(6, 0), time(7, 0)), window(time(18, 0), time(19, 0))]}

    found = slots_of(windows, sports=("run", "swim"), limits=ONE_A_DAY)

    # The long run takes the morning (60 each, the earlier start); the day is full.
    assert described(found["run"]) == [(WEDNESDAY, time(6, 0), RUN_OUTDOORS, 30, 60)]
    assert found["swim"] == ()


def test_a_day_with_a_key_session_at_its_most_takes_no_slot() -> None:
    windows = {WEDNESDAY: [window(time(6, 0), time(7, 0)), window(time(18, 0), time(19, 0))]}

    found = slots_of(windows, sports=EVERY, keys=[key_ride(WEDNESDAY)], limits=ONE_A_DAY)

    assert found == {"bike": (), "run": (), "swim": ()}


def test_no_day_holds_a_ride_slot_and_a_run_slot_and_a_swim_shares_either() -> None:
    # Wednesday's two windows, two sessions a day.
    windows = {WEDNESDAY: [window(time(6, 0), time(7, 0)), window(time(18, 0), time(19, 0))]}

    bike_and_run = slots_of(windows, sports=("bike", "run"))
    bike_and_swim = slots_of(windows, sports=("bike", "swim"))

    # The long ride takes the morning; the run may not share its day, so the
    # evening goes to the bike too.
    assert described(bike_and_run["bike"]) == [
        (WEDNESDAY, time(6, 0), RIDE_OUTDOORS, 60, 60),
        (WEDNESDAY, time(18, 0), RIDE_OUTDOORS, 60, 60),
    ]
    assert bike_and_run["run"] == ()
    # The swim may share it: the bike's 3,600 / 0.5 = 7,200 against the swim's 0,
    # and the evening goes to the swim.
    assert described(bike_and_swim["bike"]) == [(WEDNESDAY, time(6, 0), RIDE_OUTDOORS, 60, 60)]
    assert described(bike_and_swim["swim"]) == [(WEDNESDAY, time(18, 0), SWIM_POOL, 30, 60)]


def test_a_key_run_makes_its_day_a_run_day_and_a_key_ride_a_ride_day() -> None:
    windows = {
        WEDNESDAY: [window(time(6, 0), time(7, 0)), window(time(18, 0), time(19, 0))],
        THURSDAY: [window(time(6, 0), time(7, 0)), window(time(18, 0), time(19, 0))],
    }

    found = slots_of(windows, sports=("bike", "run"), keys=[key_run(WEDNESDAY), key_ride(THURSDAY)])

    # Wednesday's evening to the run, Thursday's evening to the bike.
    assert [one.day for one in found["bike"]] == [THURSDAY]
    assert [one.day for one in found["run"]] == [WEDNESDAY]


# --- the long run ------------------------------------------------------------------------


def test_the_long_runs_day_is_honoured() -> None:
    windows = {
        WEDNESDAY: [window(time(6, 0), time(7, 30))],
        SATURDAY: [window(time(8, 0), time(11, 0))],
    }
    wishes = Preferences(
        long_ride_day=None, rest_day=None, easy_rides="outdoor", long_run_day="wed"
    )

    found = slots_of(windows, sports=("run",), preferences=wishes)

    # Wednesday's 90 before Saturday's larger 150.
    assert [one.day for one in found["run"]] == [WEDNESDAY, SATURDAY]


def test_the_monday_after_a_long_ride_on_the_sunday_before_is_not_the_long_runs() -> None:
    windows = {
        MONDAY: [window(time(6, 0), time(8, 0))],
        WEDNESDAY: [window(time(6, 0), time(7, 0))],
    }
    long_ride = ride(day=BEFORE[6], reason="long")

    after_it = slots_of(windows, sports=("run",), before=[long_ride])
    without = slots_of(windows, sports=("run",))

    # Monday's 120 is the largest, but the day after the long ride: Wednesday's 60
    # is the long run, and Monday comes after it.
    assert [one.day for one in after_it["run"]] == [WEDNESDAY, MONDAY]
    assert [one.day for one in without["run"]] == [MONDAY, WEDNESDAY]


def test_the_long_run_falls_back_to_the_day_after_the_long_ride_when_nothing_else_is_left() -> None:
    windows = {
        SATURDAY: [window(time(8, 0), time(12, 0))],
        SUNDAY: [window(time(8, 0), time(10, 0))],
    }
    wishes = Preferences(long_ride_day="sat", rest_day=None, easy_rides="outdoor")

    found = slots_of(windows, sports=("bike", "run"), preferences=wishes)

    # Sunday is all the run has; the validator refuses the week that makes it long.
    assert [one.day for one in found["run"]] == [SUNDAY]


# --- nothing to take ---------------------------------------------------------------------


def test_one_planned_sport_with_no_candidate_is_an_empty_tuple() -> None:
    windows = {day: [window(time(6, 0), time(8, 0), "bike")] for day in DAYS}

    assert slots_of(windows, sports=("swim",)) == {"swim": ()}
    found = slots_of(windows, sports=("bike", "swim"))
    assert found["swim"] == ()
    assert len(found["bike"]) == 7


def test_the_bike_alone_is_fill_slots() -> None:
    windows = {day: [window(time(6, 0), time(7, 30))] for day in DAYS}
    windows[SATURDAY] = [window(time(8, 0), time(12, 0)), window(time(14, 0), time(15, 0))]
    wishes = Preferences(long_ride_day="sun", rest_day="fri", easy_rides="trainer")
    keys = [key_ride(TUESDAY)]

    found = slots_of(windows, sports=("bike",), keys=keys, preferences=wishes)

    assert found["bike"] == fill_slots(
        phase=phase(),
        days=DAYS,
        windows=windows,
        keys=keys,
        limits=TWO_A_DAY,
        preferences=wishes,
        snapshot=PACES,
    )
    # The long ride's day, Sunday, has a slot: it is first. Then the largest of each
    # day with no session: Saturday's 120 (the trainer's most), then Monday,
    # Wednesday and Thursday, 90 each, by day; then what is left: Saturday's 60.
    assert [(one.day, one.most // MINUTE) for one in found["bike"]] == [
        (SUNDAY, 90),
        (SATURDAY, 120),
        (MONDAY, 90),
        (WEDNESDAY, 90),
        (THURSDAY, 90),
        (SATURDAY, 60),
    ]
