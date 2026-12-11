"""The week builder takes a week's brief (the week brief, stage 3): its days, bricks, split,
key sessions and long sessions, each read only when it is set (`WeekInputs.brief`).

The shipped Polarized file's build phase and the thresholds of `PACES` (an FTP of
250 W, an LTHR of 160 bpm, a threshold pace of 270 s/km and a CSS of 100 s/100 m)
unless a test says otherwise. Its easy templates, read from the file: a ride indoors
45 min to 2 h, outdoors 1 h to 5 h (easy rides go outdoors in these tests, so the
outdoor one is tried first); a run outdoors 30 min to 2 h 30; a swim in the pool
30 min to 1 h 15. Its key sessions at their first level: the short ride 20 + 4 x (4 +
3) + 15 = 63 min, the long ride 20 + 3 x (8 + 2) + 15 = 65 min (75 with a fourth
repeat at level 1), the short run 15 + 4 x (4 + 3) + 10 = 53 min, the short swim 26
min. A long ride may be at most 0.4 of the week's riding once the bike has three
sessions, a long run 0.3 of its running once the run has four. Each sport's share of
the week is 0.50, 0.30 and 0.20 without a split (`SHARES`), and how far behind its
share a sport is, is its seconds over its share. Every window, preference and
threshold is made up, and every expected value is worked out by hand beside it, in
minutes unless it says otherwise.
"""

from dataclasses import replace
from datetime import date, time
from fractions import Fraction
from typing import Any

import pytest

from app.athlete.availability import Limits, Window
from app.athlete.preferences import Preferences
from app.methodology.schema import Sport
from app.planner.brief import KeyChoice, WeekBrief, narrowed
from app.planner.model import PlannedSession
from app.planner.week import SENTENCES, BuiltWeek, Refusal, WeekInputs, build_week
from app.validation.week import WeekContext, validate_week
from tests.planner.templates import template_of
from tests.planner.week_inputs import (
    USUAL,
    USUAL_LEVELS,
    USUAL_WISHES,
    inputs,
    window,
)
from tests.validation.weeks import (
    DAYS,
    FRIDAY,
    PACES,
    SATURDAY,
    SUNDAY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
)

MINUTE = 60
EVERY: tuple[Sport, ...] = ("bike", "run", "swim")
BIKE_RUN: tuple[Sport, ...] = ("bike", "run")
FAR_ABOVE = 100_000.0
# A fitness the week's load lowers, so that the most fitness may rise in a week
# never stops these weeks.
FIT = 150.0

# Monday to rest; Tuesday to Friday 06:00 to 07:30, Saturday 08:00 to 12:00 and
# Sunday 08:00 to 11:00, each for any sport; the long ride on Saturday, no long
# run's day, easy rides outdoors (`tests.planner.test_week_easy_sports`).
WINDOWS: dict[date, list[Window]] = {
    TUESDAY: [window(time(6, 0), time(7, 30))],
    WEDNESDAY: [window(time(6, 0), time(7, 30))],
    THURSDAY: [window(time(6, 0), time(7, 30))],
    FRIDAY: [window(time(6, 0), time(7, 30))],
    SATURDAY: [window(time(8, 0), time(12, 0))],
    SUNDAY: [window(time(8, 0), time(11, 0))],
}
WISHES = Preferences(long_ride_day="sat", rest_day="mon", easy_rides="outdoor")
A_BIKE_RUN_ON_SATURDAY = replace(WISHES, bricks=(("sat", "bike_run"),))
NO_LIMIT = Limits(max_sessions_per_day=2, weekly_minutes_max=None)

SHORT_RIDE = KeyChoice("bike_short_intervals")
SHORT_RUN = KeyChoice("run_short_intervals")

Line = tuple[str, time, str, str, int | None, int, str, int | None]


def lines(sessions: tuple[PlannedSession, ...]) -> list[Line]:
    """Each session as (weekday, start, sport, template, level, minutes, reason, brick)."""
    return [
        (
            one.day.strftime("%a"),
            one.start,
            one.sport,
            template_of(one),
            one.level,
            one.seconds // MINUTE,
            one.reason,
            one.brick,
        )
        for one in sessions
    ]


def given(
    brief: WeekBrief | None,
    *,
    sports: tuple[Sport, ...] = EVERY,
    windows: dict[date, list[Window]] = WINDOWS,
    preferences: Preferences = WISHES,
    limits: Limits = NO_LIMIT,
    target: float = FAR_ABOVE,
    planned_days: int = 7,
) -> WeekInputs:
    """The week with the brief: the thresholds of `PACES`, every key template at its first
    level, and `FIT`."""
    return replace(
        inputs(
            windows=windows,
            preferences=preferences,
            snapshot=PACES,
            sports=sports,
            target=target,
            limits=limits,
            levels={},
            fitness=FIT,
            planned_days=planned_days,
        ),
        brief=brief,
    )


def context_of(week: WeekInputs) -> WeekContext:
    """What a week with a brief is judged in: the windows its brief's days leave."""
    days = DAYS[: week.week.planned_days]
    brief = week.brief
    windows = narrowed(week.windows, None if brief is None else brief.days, week.sports)
    return WeekContext(
        methodology=week.methodology,
        windows={day: windows.get(day, ()) for day in days},
        limits=week.limits,
        fitness_before=week.fitness_before,
        before=week.before,
        planned_days=week.week.planned_days,
    )


def built(week: WeekInputs) -> BuiltWeek:
    """The week built, checked to pass every check on the windows its brief leaves."""
    answer = build_week(week)
    assert isinstance(answer, BuiltWeek), answer
    assert validate_week(answer.week, context_of(week)) == []
    return answer


def refusal(case: Any) -> Refusal:
    return Refusal(case, SENTENCES[case], ())


def of_day(answer: BuiltWeek, day: date) -> list[Line]:
    return lines(tuple(one for one in answer.week.sessions if one.day == day))


# --- the week as without a brief ------------------------------------------------------


def test_the_week_without_a_brief_is_the_one_of_the_week_of_three_sports() -> None:
    # As in `test_week_easy_sports`: the short ride Tuesday and the short run
    # Thursday, the slots of the long ride (Saturday, 60 to 240), the long run
    # (Wednesday, 30 to 90) and the swim (Friday, then Sunday, 30 to 75), every one
    # at its most. The fitness changes nothing here.
    answer = built(given(None))

    assert lines(answer.week.sessions) == [
        ("Tue", time(6, 0), "bike", "bike_short_intervals", 0, 63, "key", None),
        ("Wed", time(6, 0), "run", "run_endurance_outdoor", None, 90, "fill", None),
        ("Thu", time(6, 0), "run", "run_short_intervals", 0, 53, "key", None),
        ("Fri", time(6, 0), "swim", "swim_endurance_pool", None, 75, "fill", None),
        ("Sat", time(8, 0), "bike", "bike_endurance_outdoor", None, 240, "fill", None),
        ("Sun", time(8, 0), "swim", "swim_endurance_pool", None, 75, "fill", None),
    ]


# --- the days -------------------------------------------------------------------------


def test_a_day_narrowed_to_the_swim_gets_no_ride_or_run() -> None:
    # Saturday's window allows only the swim. The key sessions as before.
    #
    # The slots. 1. The long ride: no window of Saturday allows the bike, so the
    # largest of all: Sunday's 180 (Wednesday and Friday hold 90). The bike is at
    # 63 + 180 = 243. 2. The long run, leaving out Monday, the day after it:
    # Wednesday and Friday, 90 each, the earlier: Wednesday. The run is at 53 + 90
    # = 143. 3. The bike at 243 / 0.5 = 486, the run at 143 / 0.3 = 476.7, the swim
    # at 0: the swim, whose windows are Friday's, which the others may take, and
    # Saturday's, which they may not: Saturday, 75. Then the swim at 375 again:
    # Friday, 75. The run's windows left are taken; so are the bike's. The end.
    #
    # Nothing holds the easy training back: each slot at its most.
    answer = built(given(WeekBrief(days={"sat": ("swim",)})))

    assert lines(answer.week.sessions) == [
        ("Tue", time(6, 0), "bike", "bike_short_intervals", 0, 63, "key", None),
        ("Wed", time(6, 0), "run", "run_endurance_outdoor", None, 90, "fill", None),
        ("Thu", time(6, 0), "run", "run_short_intervals", 0, 53, "key", None),
        ("Fri", time(6, 0), "swim", "swim_endurance_pool", None, 75, "fill", None),
        ("Sat", time(8, 0), "swim", "swim_endurance_pool", None, 75, "fill", None),
        ("Sun", time(8, 0), "bike", "bike_endurance_outdoor", None, 180, "fill", None),
    ]


def test_a_key_session_whose_day_is_narrowed_away_moves_to_the_next_place() -> None:
    # Tuesday's window allows only the swim. The short ride, the harder, goes to
    # the first place left with Monday (rest) and Saturday (long ride) free:
    # Wednesday 06:00. The short run: Thursday is 24 h after it, under the 48 h
    # between key sessions; Friday 06:00 is 48 h after.
    #
    # The slots. 1. The long ride: Saturday, 240; the bike at 303. 2. The long
    # run: Thursday, 90 (Sunday is the day after the long ride); the run at 143.
    # 3. The swim at 0: Tuesday, whose window the others may not take, 75; then
    # at 375, Sunday, 75. Nothing is left.
    answer = built(given(WeekBrief(days={"tue": ("swim",)})))

    assert lines(answer.week.sessions) == [
        ("Tue", time(6, 0), "swim", "swim_endurance_pool", None, 75, "fill", None),
        ("Wed", time(6, 0), "bike", "bike_short_intervals", 0, 63, "key", None),
        ("Thu", time(6, 0), "run", "run_endurance_outdoor", None, 90, "fill", None),
        ("Fri", time(6, 0), "run", "run_short_intervals", 0, 53, "key", None),
        ("Sat", time(8, 0), "bike", "bike_endurance_outdoor", None, 240, "fill", None),
        ("Sun", time(8, 0), "swim", "swim_endurance_pool", None, 75, "fill", None),
    ]


def test_a_key_sessions_only_window_narrowed_away_refuses_as_without_a_window() -> None:
    # The bike and the swim. Tuesday 06:00 to 09:00 is the only window as long as
    # the short ride, 63; Wednesday, Thursday and Saturday hold 45. Without a brief
    # the short ride goes there. With Tuesday narrowed to the swim, no window that
    # allows the bike holds it, in any count: the least count, one key session,
    # the short ride, is not placed, and no window allowing the bike is as long.
    windows = {
        TUESDAY: [window(time(6, 0), time(9, 0))],
        WEDNESDAY: [window(time(6, 0), time(6, 45))],
        THURSDAY: [window(time(6, 0), time(6, 45))],
        SATURDAY: [window(time(6, 0), time(6, 45))],
    }
    sports: tuple[Sport, ...] = ("bike", "swim")
    without = built(given(None, sports=sports, windows=windows))
    assert of_day(without, TUESDAY)[0][3] == "bike_short_intervals"

    answer = build_week(given(WeekBrief(days={"tue": ("swim",)}), sports=sports, windows=windows))

    assert answer == refusal("no_window_for_a_key_session")


def test_days_that_name_what_their_windows_allow_build_the_week_without_a_brief() -> None:
    every: tuple[Sport, ...] = EVERY
    brief = WeekBrief(days={"tue": every, "sat": every, "sun": every})

    assert build_week(given(brief)) == build_week(given(None))


# --- the bricks -----------------------------------------------------------------------


def test_no_brick_asked_builds_the_week_with_no_leg() -> None:
    # The preferences ask a bike_run on Saturday; the brief asks none: the week is
    # the one of preferences with no brick day.
    answer = built(given(WeekBrief(bricks=()), preferences=A_BIKE_RUN_ON_SATURDAY))

    assert all(one.brick is None for one in answer.week.sessions)
    assert answer == build_week(given(None))


def test_a_kind_other_than_the_preferences_on_their_day_is_the_kind_built() -> None:
    # The brief asks a swim_bike on Saturday, where the preferences have a
    # bike_run. Its swim lasts its template's least, 30, from 08:00; its ride, the
    # long ride's slot, has 240 - 30 = 210 at most and starts at 08:30.
    #
    # The slots. Saturday is closed to all but the brick's ride. 1. The long ride:
    # the brick's ride; the bike at 63 + 210 = 273, the swim at its leg's 30.
    # 2. The long run: Wednesday, 90 (Sunday is the day after the long ride); the
    # run at 143. 3. The bike at 546, the run at 476.7, the swim at 150: the swim,
    # Friday, 75 (the earlier of Friday and Sunday). Then the run, at 476.7 the
    # furthest behind (the swim is at 525): Sunday, 150. The swim's and the bike's
    # windows left: none.
    #
    # Nothing holds the easy training back: each slot at its most; the ride is the
    # bike's only easy session, so not called its long one.
    answer = built(
        given(WeekBrief(bricks=(("sat", "swim_bike"),)), preferences=A_BIKE_RUN_ON_SATURDAY)
    )

    assert of_day(answer, SATURDAY) == [
        ("Sat", time(8, 0), "swim", "swim_endurance_pool", None, 30, "fill", 1),
        ("Sat", time(8, 30), "bike", "bike_endurance_outdoor", None, 210, "fill", 2),
    ]
    assert of_day(answer, FRIDAY) == [
        ("Fri", time(6, 0), "swim", "swim_endurance_pool", None, 75, "fill", None),
    ]
    assert of_day(answer, SUNDAY) == [
        ("Sun", time(8, 0), "run", "run_endurance_outdoor", None, 150, "fill", None),
    ]


def test_a_brick_asked_that_cannot_be_held_is_left_out_as_without_a_brief() -> None:
    # Only Tuesday's window holds a key session of 63 min; the brick the brief asks
    # there gives way, and the week is the one with no brick
    # (`test_week_bricks`).
    windows = {
        TUESDAY: [window(time(6, 0), time(9, 0))],
        WEDNESDAY: [window(time(6, 0), time(6, 45))],
        THURSDAY: [window(time(6, 0), time(6, 45))],
        SATURDAY: [window(time(6, 0), time(6, 45))],
    }
    tuesday = replace(WISHES, bricks=(("tue", "bike_run"),))
    answer = built(
        given(
            WeekBrief(bricks=(("tue", "bike_run"),)),
            sports=BIKE_RUN,
            windows=windows,
            preferences=tuesday,
        )
    )

    assert answer == build_week(given(WeekBrief(bricks=()), sports=BIKE_RUN, windows=windows))
    assert [line[3] for line in of_day(answer, TUESDAY)] == ["bike_short_intervals"]


# --- the split ------------------------------------------------------------------------

# Tuesday to Thursday 06:00 to 07:30 and Saturday 08:00 to 12:00 for any sport, and
# Friday 06:00 to 07:15 for the swim alone; at most 4 h 30 a week.
SPLIT_WINDOWS: dict[date, list[Window]] = {
    TUESDAY: [window(time(6, 0), time(7, 30))],
    WEDNESDAY: [window(time(6, 0), time(7, 30))],
    THURSDAY: [window(time(6, 0), time(7, 30))],
    FRIDAY: [window(time(6, 0), time(7, 15), "swim")],
    SATURDAY: [window(time(8, 0), time(12, 0))],
}
FOUR_HOURS_AND_A_HALF = Limits(max_sessions_per_day=2, weekly_minutes_max=270)


def test_a_split_turned_toward_the_run_gives_more_easy_running_and_less_easy_riding() -> None:
    # Both weeks ask the short ride and the short run, so that both have the same
    # key sessions: the ride Tuesday, the run Thursday (48 h after). The slots are
    # the same with or without the split, each sport having one: the long ride
    # Saturday (60 to 240), the long run Wednesday (30 to 90), the swim Friday (30
    # to 75), the only window the swim may take and the others may not. The top is
    # 270 - 63 - 53 = 154, down to 150.
    #
    # The walk, (ride, run, swim), each sport's seconds over its share, its key
    # session's counted. Without a split, the ride starts at 63 / 0.5 = 126, the
    # run at 53 / 0.3 = 176.7, the swim at 0:
    #   (0, 0, 0) the swim to 30 (150); the ride to 60 (246); the swim to 35 (175),
    #   to 40 (200), the run's 176.7 being lower than 200 only then: the run to 30
    #   (276.7); the swim to 45 (225), to 50 (250); the ride to 65 (256); the swim
    #   to 55 (275): (65, 30, 55), 150 in all, the highest state within the top.
    # With 30 %, 50 % and 20 %, the ride starts at 63 / 0.3 = 210, the run at
    # 53 / 0.5 = 106:
    #   the swim to 30 (150); the run to 30 (166); the swim to 35 (175); the run to
    #   35 (176); the swim to 40 (200); the run to 40 (186), 45 (196), 50 (206);
    #   the swim to 45 (225); the run to 55 (216); then the ride's 210 is the
    #   lowest, and the ride to 60 makes 160, over the top: (0, 55, 45), 100.
    #
    # Each first state passes: 266 and 216 minutes, 32 of them high (12.0 % and
    # 14.8 %, the most being 15 %); the second week is under 4 h, and short.
    keys = (SHORT_RIDE, SHORT_RUN)
    without = built(
        given(WeekBrief(keys=keys), windows=SPLIT_WINDOWS, limits=FOUR_HOURS_AND_A_HALF)
    )
    toward_the_run = built(
        given(
            WeekBrief(keys=keys, split={"bike": 30, "run": 50, "swim": 20}),
            windows=SPLIT_WINDOWS,
            limits=FOUR_HOURS_AND_A_HALF,
        )
    )

    def easy_seconds(answer: BuiltWeek, sport: Sport) -> int:
        return sum(
            one.seconds for one in answer.week.sessions if one.sport == sport and not one.key
        )

    assert [easy_seconds(without, sport) for sport in EVERY] == [3_900, 1_800, 3_300]
    assert [easy_seconds(toward_the_run, sport) for sport in EVERY] == [0, 3_300, 2_700]
    assert lines(toward_the_run.week.sessions) == [
        ("Tue", time(6, 0), "bike", "bike_short_intervals", 0, 63, "key", None),
        ("Wed", time(6, 0), "run", "run_endurance_outdoor", None, 55, "fill", None),
        ("Thu", time(6, 0), "run", "run_short_intervals", 0, 53, "key", None),
        ("Fri", time(6, 0), "swim", "swim_endurance_pool", None, 45, "fill", None),
    ]
    assert without.limited_by == toward_the_run.limited_by == "hours"


# --- the athlete's own split (events, stage 3) ----------------------------------------

TOWARD_THE_RUN: dict[Sport, Fraction] = {
    "bike": Fraction(3, 10),
    "run": Fraction(1, 2),
    "swim": Fraction(1, 5),
}


def test_the_athletes_own_split_builds_the_week_a_briefs_split_of_the_same_shares_builds() -> None:
    # The week above, its brief asking the same key sessions and no split, and the
    # athlete's own split of 30 %, 50 % and 20 % as shares. They must give the week
    # the brief's split of 30 %, 50 % and 20 % gives: 30 / 100 = 3 / 10, 50 / 100 =
    # 1 / 2 and 20 / 100 = 1 / 5 are the same exact shares, and the builder reads
    # one split, the brief's when it sets one, else the athlete's. So the walk is
    # the one worked out above: (0, 55, 45), the run on Wednesday 55 and the swim on
    # Friday 45, and no easy ride.
    keys = (SHORT_RIDE, SHORT_RUN)
    week = given(WeekBrief(keys=keys), windows=SPLIT_WINDOWS, limits=FOUR_HOURS_AND_A_HALF)
    from_the_brief = built(
        replace(week, brief=WeekBrief(keys=keys, split={"bike": 30, "run": 50, "swim": 20}))
    )

    own = built(replace(week, shares=TOWARD_THE_RUN))

    assert own == from_the_brief
    assert lines(own.week.sessions) == [
        ("Tue", time(6, 0), "bike", "bike_short_intervals", 0, 63, "key", None),
        ("Wed", time(6, 0), "run", "run_endurance_outdoor", None, 55, "fill", None),
        ("Thu", time(6, 0), "run", "run_short_intervals", 0, 53, "key", None),
        ("Fri", time(6, 0), "swim", "swim_endurance_pool", None, 45, "fill", None),
    ]


def test_a_briefs_split_comes_before_the_athletes_own() -> None:
    # The athlete's split toward the run, and a brief whose split is the default's,
    # 50 %, 30 % and 20 %: the brief's is read, so the week is the one built with no
    # split at all, (65, 30, 55) as worked out above: the ride 65, the run 30, the
    # swim 55 of easy training.
    keys = (SHORT_RIDE, SHORT_RUN)
    week = given(WeekBrief(keys=keys), windows=SPLIT_WINDOWS, limits=FOUR_HOURS_AND_A_HALF)
    without = built(week)

    answer = built(
        replace(
            week,
            brief=WeekBrief(keys=keys, split={"bike": 50, "run": 30, "swim": 20}),
            shares=TOWARD_THE_RUN,
        )
    )

    assert answer.week == without.week
    easy = [
        sum(one.seconds for one in answer.week.sessions if one.sport == sport and not one.key)
        for sport in EVERY
    ]
    assert easy == [3_900, 1_800, 3_300]


def test_the_default_shares_as_the_athletes_own_build_the_week_none_builds() -> None:
    # 50 %, 30 % and 20 % of the bike, the run and the swim are `SHARES` itself.
    week = given(None)

    assert build_week(
        replace(
            week, shares={"bike": Fraction(1, 2), "run": Fraction(3, 10), "swim": Fraction(1, 5)}
        )
    ) == build_week(week)


@pytest.mark.parametrize(
    ("shares", "match"),
    [
        # A sport of the week left out, or another named.
        ({"bike": Fraction(1, 2), "run": Fraction(1, 2)}, "every sport of the week"),
        (
            {
                "bike": Fraction(1, 2),
                "run": Fraction(1, 5),
                "swim": Fraction(1, 5),
                "rowing": Fraction(1, 10),
            },
            "every sport of the week",
        ),
        # A share of 0, or below.
        ({"bike": Fraction(1, 2), "run": Fraction(1, 2), "swim": Fraction(0)}, "above 0"),
        ({"bike": Fraction(1), "run": Fraction(1, 5), "swim": Fraction(-1, 5)}, "above 0"),
        # A share that is not an exact fraction.
        ({"bike": 0.5, "run": Fraction(3, 10), "swim": Fraction(1, 5)}, "fractions above 0"),
        # Shares that do not add up to 1 exactly.
        ({"bike": Fraction(1, 2), "run": Fraction(3, 10), "swim": Fraction(1, 10)}, "add up to 1"),
        ({"bike": Fraction(1, 2), "run": Fraction(3, 10), "swim": Fraction(3, 10)}, "add up to 1"),
    ],
)
def test_shares_no_week_can_read_are_a_value_error(shares: Any, match: str) -> None:
    with pytest.raises(ValueError, match=match):
        replace(given(None), shares=shares)


def test_shares_that_are_not_a_mapping_are_a_value_error() -> None:
    with pytest.raises(ValueError, match="every sport of the week"):
        replace(given(None), shares=[("bike", Fraction(1))])  # type: ignore[arg-type]


def test_one_sport_takes_the_whole_week() -> None:
    week = given(None, sports=("bike",))

    assert replace(week, shares={"bike": Fraction(1)}).shares == {"bike": Fraction(1)}


# --- the key sessions -----------------------------------------------------------------


def test_the_key_sessions_asked_are_the_ones_built_at_the_levels_asked() -> None:
    # The long ride at level 1, 75 min, and the short swim at its first level, 26
    # min, the level the week gives it with no level asked. The ride, the harder,
    # goes to Tuesday 06:00; the swim to Thursday 06:00, 48 h after.
    #
    # The slots. 1. The long ride: Saturday, 240; the bike at 75 + 240 = 315. 2. The
    # long run: Wednesday, 90 (Thursday holds the swim, Sunday is the day after the
    # long ride); the run at 90. 3. The bike at 630, the run at 300, the swim at
    # 26 / 0.2 = 130: the swim, Friday, 75; then at 505, the run at 300: Sunday,
    # 150. Nothing is left. The run has two easy sessions and no key session, too
    # few for its share to be checked: Wednesday's is its long run.
    answer = built(
        given(
            WeekBrief(keys=(KeyChoice("bike_long_intervals", 1), KeyChoice("swim_short_intervals")))
        )
    )

    assert lines(answer.week.sessions) == [
        ("Tue", time(6, 0), "bike", "bike_long_intervals", 1, 75, "key", None),
        ("Wed", time(6, 0), "run", "run_endurance_outdoor", None, 90, "long", None),
        ("Thu", time(6, 0), "swim", "swim_short_intervals", 0, 26, "key", None),
        ("Fri", time(6, 0), "swim", "swim_endurance_pool", None, 75, "fill", None),
        ("Sat", time(8, 0), "bike", "bike_endurance_outdoor", None, 240, "fill", None),
        ("Sun", time(8, 0), "run", "run_endurance_outdoor", None, 150, "fill", None),
    ]


def test_no_key_session_asked_is_a_week_with_none() -> None:
    # The bike alone, Sunday not planned (the week of an event, which the least of
    # key sessions does not hold), at most 3 h a week. No key session: the easy
    # riding is the top, 180, on the long ride's slot, Saturday, its only easy ride.
    # A week under 4 h is short: its high share, 0, may miss its least by 15 min.
    answer = built(
        given(
            WeekBrief(keys=()),
            sports=("bike",),
            planned_days=6,
            limits=Limits(max_sessions_per_day=2, weekly_minutes_max=180),
        )
    )

    assert lines(answer.week.sessions) == [
        ("Sat", time(8, 0), "bike", "bike_endurance_outdoor", None, 180, "fill", None),
    ]
    assert answer.limited_by == "hours"


def test_key_sessions_asked_that_cannot_be_placed_refuse_as_without_a_brief() -> None:
    # The bike alone, two windows, Tuesday and Wednesday 06:00 to 09:00: two key
    # sessions cannot keep 48 h between them. Without a brief the count of one has
    # a week; the brief asks two, the only count tried, and long enough windows
    # exist.
    windows = {
        TUESDAY: [window(time(6, 0), time(9, 0))],
        WEDNESDAY: [window(time(6, 0), time(9, 0))],
    }
    assert isinstance(build_week(given(None, sports=("bike",), windows=windows)), BuiltWeek)

    answer = build_week(
        given(
            WeekBrief(keys=(SHORT_RIDE, KeyChoice("bike_long_intervals"))),
            sports=("bike",),
            windows=windows,
        )
    )

    assert answer == refusal("key_sessions_cannot_be_placed")


# --- the long sessions ----------------------------------------------------------------


def test_the_long_ride_lasts_what_is_asked_and_the_other_rides_are_laid_out_around_it() -> None:
    # The usual week of the bike alone, target 480 (`test_week`): the short
    # intervals at level 1 Monday, the long ones Wednesday; the slots Saturday
    # (60 to 300), Sunday (60 to 180), Tuesday and Thursday (60 to 120); easy
    # riding 445 without a brief, the target's: 230, 110 and 105.
    #
    # With a long ride of 180, the same 445 (one template, so the same load): two
    # rides cannot hold it (Sunday would take 445 - 180 = 265, over its 180); three:
    # 180, then Sunday and Tuesday from 60 each, the 205 left a step at a time to
    # the shorter, until Tuesday is at its 120, the rest to Sunday: 145 and 120.
    # The bike has five sessions, and 0.4 x (135 + 445) = 232 holds them all.
    # The next amount, 450, is over the target.
    week = replace(
        inputs(windows=USUAL, preferences=USUAL_WISHES, levels=USUAL_LEVELS, target=480.0),
        brief=WeekBrief(long={"bike": 180 * MINUTE}),
    )

    answer = built(week)

    assert lines(answer.week.sessions) == [
        ("Mon", time(18, 0), "bike", "bike_short_intervals", 1, 70, "key", None),
        ("Tue", time(6, 0), "bike", "bike_endurance_outdoor", None, 120, "fill", None),
        ("Wed", time(18, 0), "bike", "bike_long_intervals", 0, 65, "key", None),
        ("Sat", time(8, 0), "bike", "bike_endurance_outdoor", None, 180, "long", None),
        ("Sun", time(8, 0), "bike", "bike_endurance_outdoor", None, 145, "fill", None),
    ]
    assert answer.limited_by == "target"


def test_a_long_session_that_fits_no_window_refuses_with_its_own_sentence() -> None:
    # The bike alone in the week of three sports: the largest window, Saturday's,
    # holds 240, and the long ride asked lasts 270. Every count has its key
    # sessions placed and no amount that lays the long ride out.
    answer = build_week(given(WeekBrief(long={"bike": 270 * MINUTE}), sports=("bike",)))

    assert answer == refusal("long_session_does_not_fit")
    assert answer.sentence == "The long session asked does not fit this week."


def test_a_long_run_longer_than_its_slot_does_not_fit() -> None:
    # The week of three sports: the long run's slot is Wednesday, 30 to 90; a long
    # run of 120 does not fit it, whatever else the run holds.
    answer = build_week(given(WeekBrief(long={"run": 120 * MINUTE})))

    assert answer == refusal("long_session_does_not_fit")


def test_a_long_ride_on_a_brick_day_is_the_bricks_ride() -> None:
    # The bike and the run, a bike_run on Saturday, the long ride's day; the short
    # ride Tuesday, the short run Thursday. The slots: the brick's ride, Saturday
    # (60 to 240 - 30 = 210), the long ride's; the long run Wednesday; then the bike
    # at 273 / 0.5 = 546 against the run at (53 + 30 + 90) / 0.3 = 576.7: Sunday
    # to the bike (180, the larger); the run, Friday. The bike's slots: Saturday,
    # Sunday.
    #
    # The long ride asked lasts 150. With Sunday too the bike would have three
    # sessions, and a ride of s on Sunday would need 0.4 x (63 + 150 + s) at least
    # 150, so s at least 162, and at least s, so s at most 142: no amount holds
    # both. Every amount of the bike is the long ride alone, 150: the bike's only
    # easy session, so not called its long one. The run of the brick starts when
    # the ride ends, 08:00 + 150 = 10:30.
    answer = built(
        given(
            WeekBrief(long={"bike": 150 * MINUTE}),
            sports=BIKE_RUN,
            preferences=A_BIKE_RUN_ON_SATURDAY,
        )
    )

    assert of_day(answer, SATURDAY) == [
        ("Sat", time(8, 0), "bike", "bike_endurance_outdoor", None, 150, "fill", 1),
        ("Sat", time(10, 30), "run", "run_endurance_outdoor", None, 30, "fill", 2),
    ]
    assert [one.day for one in answer.week.sessions if one.sport == "bike" and not one.key] == [
        SATURDAY
    ]


# --- every field at once --------------------------------------------------------------


def test_every_field_of_a_brief_at_once() -> None:
    # The week of three sports with a bike_run on Saturday in the preferences, and
    # a brief: 30 %, 50 % and 20 %; a swim_bike on Saturday; Friday for the swim
    # alone; the long ride at level 1 and the short run; a long run of 90.
    #
    # The key sessions: the long ride, 75, Tuesday 06:00, Monday (rest) and
    # Saturday (long ride, brick) left free; the short run, 53, Thursday 06:00.
    # The brick: the swim 30 from 08:00, the ride 60 to 210 from 08:30.
    #
    # The slots. 1. The long ride: the brick's; the bike at 75 + 210 = 285, the
    # swim at its leg's 30. 2. The long run: Wednesday (Sunday is the day after the
    # long ride), 90; the run at 143. 3. With the split, the bike at 285 / 0.3 =
    # 950, the run at 143 / 0.5 = 286, the swim at 30 / 0.2 = 150: the swim, Friday,
    # its own window, 75; then the run at 286: Sunday, 150. Nothing is left.
    #
    # The run's first slot, Wednesday, lasts the 90 asked; the run's other easy
    # session makes it two, too few with its one key session for its share to be
    # checked. Nothing holds the easy training back: every slot at its most, the
    # long run at the 90 asked.
    answer = built(
        given(
            WeekBrief(
                split={"bike": 30, "run": 50, "swim": 20},
                bricks=(("sat", "swim_bike"),),
                days={"fri": ("swim",)},
                keys=(KeyChoice("bike_long_intervals", 1), SHORT_RUN),
                long={"run": 90 * MINUTE},
            ),
            preferences=A_BIKE_RUN_ON_SATURDAY,
        )
    )

    assert lines(answer.week.sessions) == [
        ("Tue", time(6, 0), "bike", "bike_long_intervals", 1, 75, "key", None),
        ("Wed", time(6, 0), "run", "run_endurance_outdoor", None, 90, "long", None),
        ("Thu", time(6, 0), "run", "run_short_intervals", 0, 53, "key", None),
        ("Fri", time(6, 0), "swim", "swim_endurance_pool", None, 75, "fill", None),
        ("Sat", time(8, 0), "swim", "swim_endurance_pool", None, 30, "fill", 1),
        ("Sat", time(8, 30), "bike", "bike_endurance_outdoor", None, 210, "fill", 2),
        ("Sun", time(8, 0), "run", "run_endurance_outdoor", None, 150, "fill", None),
    ]


# --- what the constructor refuses -----------------------------------------------------


@pytest.mark.parametrize(
    ("brief", "match"),
    [
        # A split that leaves out a sport of the week, or names another.
        (WeekBrief(split={"bike": 60, "run": 40}), "split names every sport"),
        # A share of 0.
        (WeekBrief(split={"bike": 0, "run": 50, "swim": 50}), "share above 0"),
        # A key session the phase does not have, of a sport not planned, or at a
        # level its template does not have.
        (WeekBrief(keys=(KeyChoice("no_such_key"),)), "key template of the week's phase"),
        (WeekBrief(keys=(KeyChoice("bike_long_intervals", 3),)), "one of its template's levels"),
        # A long session of a sport with none, or not on a step.
        (WeekBrief(long={"swim": 30 * MINUTE}), "planned sport that has one"),
        (WeekBrief(long={"bike": 60 * MINUTE + 1}), "multiple of 300 seconds"),
    ],
)
def test_what_no_checked_brief_can_ask_is_a_value_error(brief: WeekBrief, match: str) -> None:
    with pytest.raises(ValueError, match=match):
        given(brief)


def test_shares_that_miss_the_whole_are_the_checks_to_refuse_not_the_builders() -> None:
    brief = WeekBrief(split={"bike": 50, "run": 30, "swim": 10})

    assert given(brief).brief == brief


def test_a_key_session_of_a_sport_not_planned_is_a_value_error() -> None:
    with pytest.raises(ValueError, match="sport the week is planned for"):
        given(WeekBrief(keys=(SHORT_RUN,)), sports=("bike",))


def test_a_long_session_of_a_sport_not_planned_is_a_value_error() -> None:
    with pytest.raises(ValueError, match="planned sport that has one"):
        given(WeekBrief(long={"run": 60 * MINUTE}), sports=("bike",))


def test_a_brief_that_is_not_a_week_brief_is_a_value_error() -> None:
    with pytest.raises(ValueError, match="WeekBrief"):
        replace(inputs(), brief={"keys": ()})  # type: ignore[arg-type]


def test_an_empty_brief_builds_the_week_without_one() -> None:
    assert build_week(given(WeekBrief())) == build_week(given(None))
