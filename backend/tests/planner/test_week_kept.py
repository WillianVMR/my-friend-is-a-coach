"""The week builder around kept sessions (step 14 of stage 3): `WeekInputs.kept`.

A kept session is a session already placed that the builder may not move (rulings
approved with the plan, R5 and R6). The Polarized file, the usual week and the
usual preferences of `tests.planner.week_inputs` unless a test says otherwise: its
build phase holds one or two key sessions, at most two rides and one run or swim
among them, 48 h between key sessions and one hard day in a row. The plain week
of those inputs (`test_week.test_a_whole_week_of_the_polarized_build_phase`) is

    Monday     18:00  short intervals, level 1   70 min  key
    Tuesday    06:00  easy ride outdoors         105 min
    Wednesday  18:00  long intervals, level 0    65 min  key
    Saturday   08:00  easy ride outdoors         230 min  long
    Sunday     08:00  easy ride outdoors         110 min

and its load is 477.264 of a target of 480. Every window, preference, threshold
and session kept is made up. Lengths are in minutes, worked out by hand beside
each test.
"""

from dataclasses import replace
from datetime import date, time, timedelta
from typing import Any

import pytest

from app.athlete.availability import Window
from app.athlete.preferences import Preferences
from app.methodology.schema import Sport
from app.planner.brief import KeyChoice, WeekBrief
from app.planner.fill import slots_by_sport
from app.planner.model import PlannedSession, PlannedWeek, Snapshot
from app.planner.schedule import Finding, finding, free_windows, taken_by
from app.planner.sessions import fill_session, key_session
from app.planner.week import BuiltWeek, WeekInputs, build_week
from app.validation.week import validate_week
from tests.planner.templates import template_of
from tests.planner.week_inputs import (
    LONG,
    NO_LIMIT,
    OUTDOORS,
    SHORT,
    USUAL,
    context_of,
    inputs,
    key_at,
    key_load,
    polarized,
    window,
)
from tests.validation.weeks import (
    DAYS,
    FRIDAY,
    MONDAY,
    PACES,
    SATURDAY,
    SUNDAY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
    WEEK,
)

MINUTE = 60
BIKE_RUN: tuple[Sport, ...] = ("bike", "run")
EVERY: tuple[Sport, ...] = ("bike", "run", "swim")
FAR_ABOVE = 100_000.0
RUN_EASY = "run_endurance_outdoor"

Line = tuple[str, time, str, str, int, str, int | None, bool]

# The plain week of the usual inputs, as `lines` writes it.
PLAIN: list[Line] = [
    ("Mon", time(18, 0), "bike", SHORT, 70, "key", None, False),
    ("Tue", time(6, 0), "bike", OUTDOORS, 105, "fill", None, False),
    ("Wed", time(18, 0), "bike", LONG, 65, "key", None, False),
    ("Sat", time(8, 0), "bike", OUTDOORS, 230, "long", None, False),
    ("Sun", time(8, 0), "bike", OUTDOORS, 110, "fill", None, False),
]

# Monday to rest; Tuesday to Friday 06:00 to 07:30, Saturday 08:00 to 12:00 and
# Sunday 08:00 to 11:00, each for any sport; the long ride on Saturday, easy rides
# outdoors (`tests.planner.test_week_easy_sports`). Of the Polarized file's easy
# templates, a ride outdoors lasts 1 h to 5 h and a run outdoors 30 min to 2 h 30.
SPORTS_WINDOWS: dict[date, list[Window]] = {
    TUESDAY: [window(time(6, 0), time(7, 30))],
    WEDNESDAY: [window(time(6, 0), time(7, 30))],
    THURSDAY: [window(time(6, 0), time(7, 30))],
    FRIDAY: [window(time(6, 0), time(7, 30))],
    SATURDAY: [window(time(8, 0), time(12, 0))],
    SUNDAY: [window(time(8, 0), time(11, 0))],
}
SPORTS_WISHES = Preferences(long_ride_day="sat", rest_day="mon", easy_rides="outdoor")


def lines(given: WeekInputs, answer: BuiltWeek) -> list[Line]:
    """Each session as (weekday, start, sport, template, minutes, reason, brick, kept)."""
    return [
        (
            one.day.strftime("%a"),
            one.start,
            one.sport,
            template_of(one),
            one.seconds // MINUTE,
            one.reason,
            one.brick,
            one in given.kept,
        )
        for one in answer.week.sessions
    ]


def week_of(answer: object) -> BuiltWeek:
    assert isinstance(answer, BuiltWeek), answer
    return answer


def easy(
    minutes: int,
    day: date,
    start: time,
    *,
    template_id: str = OUTDOORS,
    long: bool = False,
    brick: int | None = None,
    snapshot: Snapshot = PACES,
) -> PlannedSession:
    """An easy session of the Polarized file's build phase, as a stored week holds it."""
    template = next(
        one for one in polarized().phase("build").fill_sessions.templates if one.id == template_id
    )
    return fill_session(
        template, minutes * MINUTE, day=day, start=start, snapshot=snapshot, long=long, brick=brick
    )


def key(template_id: str, day: date, start: time, level: int | None = 0) -> PlannedSession:
    """A key session of the Polarized file's build phase on the thresholds of `PACES`."""
    template = next(
        one for one in polarized().phase("build").key_sessions.templates if one.id == template_id
    )
    return key_session(template, level, day=day, start=start, snapshot=PACES)


def sports_inputs(**changes: Any) -> WeekInputs:
    """The week of `SPORTS_WINDOWS` for a triathlete, far above any target, every key
    template at its first level."""
    given = inputs(
        windows=SPORTS_WINDOWS,
        preferences=SPORTS_WISHES,
        snapshot=PACES,
        sports=EVERY,
        target=FAR_ABOVE,
        levels={},
    )
    return replace(given, **changes)


def beyond_the_kept(given: WeekInputs, answer: BuiltWeek) -> set[Finding]:
    """What the checks find in the week built that they do not find in the kept sessions
    alone, by invariant, case and where."""
    context = context_of(given)
    alone = PlannedWeek(WEEK, given.week.phase, tuple(given.kept))
    found = {finding(one) for one in validate_week(answer.week, context)}
    return found - {finding(one) for one in validate_week(alone, context)}


# --- the constructor ----------------------------------------------------------------------


def test_kept_sessions_are_none_by_default() -> None:
    assert inputs().kept == ()


def test_kept_sessions_that_are_not_a_tuple_are_refused() -> None:
    with pytest.raises(ValueError, match="a week's kept sessions are a tuple"):
        replace(inputs(), kept=[key_at(SHORT, 1, MONDAY, time(18))])  # type: ignore[arg-type]


def test_a_kept_session_that_is_not_a_planned_session_is_refused() -> None:
    with pytest.raises(ValueError, match="a week's kept session is a PlannedSession"):
        replace(inputs(), kept=("a session",))  # type: ignore[arg-type]


@pytest.mark.parametrize("day", [MONDAY - timedelta(days=1), SUNDAY + timedelta(days=1)])
def test_a_kept_session_on_a_day_outside_the_week_is_refused(day: date) -> None:
    with pytest.raises(ValueError, match="a week's kept session is on a day of the week"):
        replace(inputs(), kept=(key_at(SHORT, 1, day, time(18)),))


def test_a_kept_session_may_lie_on_a_day_after_the_planned_ones() -> None:
    # Five planned days; a session kept on Sunday is still of the week.
    given = replace(inputs(planned_days=5), kept=(easy(60, SUNDAY, time(8)),))

    assert given.kept[0].day == SUNDAY


# --- the windows a kept session takes -------------------------------------------------------


def test_a_window_is_taken_by_a_session_whose_time_overlaps_it() -> None:
    morning = window(time(6, 0), time(8, 0))

    # 07:00 to 08:00, inside without starting at the start; 05:00 to 06:30, across
    # the start; 07:30 to 09:00, across the end.
    assert taken_by(morning, easy(60, TUESDAY, time(7, 0)))
    assert taken_by(morning, easy(90, TUESDAY, time(5, 0)))
    assert taken_by(morning, easy(90, TUESDAY, time(7, 30)))
    # 05:00 to 06:00 ends when the window starts, 08:00 to 09:00 starts when it ends.
    assert not taken_by(morning, easy(60, TUESDAY, time(5, 0)))
    assert not taken_by(morning, easy(60, TUESDAY, time(8, 0)))


def test_free_windows_leave_out_only_the_windows_taken_on_the_kept_sessions_day() -> None:
    windows = {
        TUESDAY: (window(time(6, 0), time(8, 0)), window(time(18, 0), time(20, 0))),
        WEDNESDAY: (window(time(6, 0), time(8, 0)),),
    }

    free = free_windows(windows, (easy(60, TUESDAY, time(7, 0)),))

    assert free == {
        TUESDAY: (window(time(18, 0), time(20, 0)),),
        WEDNESDAY: (window(time(6, 0), time(8, 0)),),
    }
    assert free_windows(windows, ()) is windows


# --- key sessions ---------------------------------------------------------------------------


def test_a_kept_key_session_stays_and_the_count_adds_the_other() -> None:
    # The short intervals kept on Monday 18:00. Count 2 chooses short and long
    # intervals, drops the short ones (kept) and adds the long ones; count 1
    # chooses the short ones and adds none. The long intervals' first place:
    # Monday's window is taken; Tuesday 06:00 is 12 h after the kept session,
    # under the 48 h between key sessions; Wednesday 18:00 is 48 h after it. The
    # easy riding is as in the plain week, whose key sessions stood there: the
    # plain week, the kept session in it.
    kept = key_at(SHORT, 1, MONDAY, time(18))
    given = replace(inputs(), kept=(kept,))

    answer = week_of(build_week(given))

    assert lines(given, answer) == [
        ("Mon", time(18, 0), "bike", SHORT, 70, "key", None, True),
        *PLAIN[1:],
    ]
    assert answer.week.sessions[0] is kept
    assert answer.above_target is False
    assert beyond_the_kept(given, answer) == set()


def test_kept_key_sessions_as_many_as_the_count_add_none() -> None:
    # Both key sessions kept where the plain week has them: counts 2 and 1 both
    # come to no key session to add, one week, and its easy riding is the plain
    # week's.
    given = replace(
        inputs(),
        kept=(key_at(SHORT, 1, MONDAY, time(18)), key_at(LONG, 0, WEDNESDAY, time(18))),
    )

    answer = week_of(build_week(given))

    assert lines(given, answer) == [
        ("Mon", time(18, 0), "bike", SHORT, 70, "key", None, True),
        PLAIN[1],
        ("Wed", time(18, 0), "bike", LONG, 65, "key", None, True),
        *PLAIN[3:],
    ]


def test_a_kept_key_session_of_a_template_not_chosen_leaves_one_fewer_from_the_end() -> None:
    # A triathlete, the cycle short ride, short run, short swim, long ride, long
    # run, long swim. Count 2 chooses the short ride and the short run; the kept
    # short swim is neither, so nothing is dropped for it, and the count less the
    # kept is one: the short run, the last, is dropped. Count 1 adds none. The
    # short ride's first place: Monday rests, Saturday is the long ride's day,
    # Tuesday 06:00, 72 h before the kept swim on Friday 06:00.
    kept = key("swim_short_intervals", FRIDAY, time(6))
    given = sports_inputs(kept=(kept,))

    answer = week_of(build_week(given))

    added_keys = [
        (one.day, one.start, one.template_id)
        for one in answer.week.sessions
        if one.key and one not in given.kept
    ]
    assert added_keys == [(TUESDAY, time(6, 0), "bike_short_intervals")]
    assert kept in answer.week.sessions
    assert beyond_the_kept(given, answer) == set()


def test_kept_key_sessions_count_in_their_sports_most() -> None:
    # The brief asks the short run and the short ride; the long run is kept on
    # Thursday 06:00. Nothing is dropped for its template, but the run holds at
    # most one key session and the kept one is it: the short run is dropped, and
    # the short ride is the one key session added. Its first place is Tuesday
    # 06:00, 48 h before the kept run.
    kept = key("run_long_intervals", THURSDAY, time(6))
    brief = WeekBrief(
        keys=(KeyChoice("run_short_intervals", None), KeyChoice("bike_short_intervals", None))
    )
    given = sports_inputs(brief=brief, kept=(kept,))

    answer = week_of(build_week(given))

    keys = [(one.day, one.template_id) for one in answer.week.sessions if one.key]
    assert keys == [(TUESDAY, "bike_short_intervals"), (THURSDAY, "run_long_intervals")]


def test_a_brief_that_asks_key_sessions_adds_them_less_the_kept() -> None:
    # The brief asks the short and the long intervals; the long ones are kept
    # on Wednesday 18:00. One count, of two: the long intervals are dropped
    # for the kept one, and the short ones are added at their level, 1, at the
    # first place: Monday 18:00, 48 h before the kept session. The plain week.
    brief = WeekBrief(keys=(KeyChoice(SHORT, None), KeyChoice(LONG, None)))
    given = replace(inputs(), brief=brief, kept=(key_at(LONG, 0, WEDNESDAY, time(18)),))

    answer = week_of(build_week(given))

    assert lines(given, answer) == [
        *PLAIN[:2],
        ("Wed", time(18, 0), "bike", LONG, 65, "key", None, True),
        *PLAIN[3:],
    ]


# --- long sessions --------------------------------------------------------------------------

# The week with the long ride kept on Saturday 08:00, 230 min, as the plain week
# has it. The key sessions as in the plain week. Saturday's window is taken, and
# the bike gets no long slot: Sunday (180 min), Tuesday and Thursday (120 min
# each) are its slots, the largest first, the earlier day among equals. The
# target leaves 480 - 82.276 - 76.794 - 230 / 60 x 42.9025 = 156.47 of load, at
# 42.9025 an hour: 218.8 min, a top of 220. With 220 min, Sunday 160 and Tuesday
# 60 (its least): a load of 480.84, over the target. With 215, Sunday 155 and
# Tuesday 60: 477.264, and W-LONG holds the kept 230 min within 40% of the
# bike's 580.
KEPT_LONG_RIDE: list[Line] = [
    PLAIN[0],
    ("Tue", time(6, 0), "bike", OUTDOORS, 60, "fill", None, False),
    PLAIN[2],
    ("Sat", time(8, 0), "bike", OUTDOORS, 230, "long", None, True),
    ("Sun", time(8, 0), "bike", OUTDOORS, 155, "fill", None, False),
]


def test_a_kept_long_ride_leaves_no_second_long_ride() -> None:
    given = replace(inputs(), kept=(easy(230, SATURDAY, time(8), long=True, snapshot=PACES),))

    answer = week_of(build_week(given))

    assert lines(given, answer) == KEPT_LONG_RIDE
    assert [one for one in answer.week.sessions if one.reason == "long"] == list(given.kept)
    assert answer.limited_by == "target"


def test_a_kept_easy_ride_makes_the_one_easy_ride_laid_the_long_ride() -> None:
    # Windows on Monday (18:00 to 20:00) and Saturday (08:00 to 13:00) alone, a
    # target of 200, an easy ride of an hour kept on Sunday 08:00, a day with no
    # window. The count of one key session, the short intervals on Monday, is the
    # week. One easy ride is laid, on Saturday; with the kept ride the week holds two
    # easy rides, so the one laid is the long ride (a ruling of step 14 of stage 3),
    # and W-LONG holds it within 40% of the bike's 70 + 60 + its own minutes: at
    # most 86.7, 85 on the step. Load 82.276 + 145 / 60 x 42.9025 = 185.957.
    # Without the kept ride the one ride laid is the week's only easy ride, fill.
    windows = {day: USUAL[day] for day in (MONDAY, SATURDAY)}
    plain = inputs(target=200.0, windows=windows)
    given = replace(plain, kept=(easy(60, SUNDAY, time(8)),))

    answer = week_of(build_week(given))

    assert lines(given, answer) == [
        ("Mon", time(18, 0), "bike", SHORT, 70, "key", None, False),
        ("Sat", time(8, 0), "bike", OUTDOORS, 85, "long", None, False),
        ("Sun", time(8, 0), "bike", OUTDOORS, 60, "fill", None, True),
    ]
    assert answer.load == pytest.approx(82.276 + 145 / 60 * 42.9025, abs=1e-3)
    assert [one.reason for one in week_of(build_week(plain)).week.sessions] == ["key", "fill"]


def test_a_long_session_the_brief_asks_of_a_sport_whose_long_session_is_kept_is_not_read() -> None:
    # Without the kept ride, the brief's three hours make the long ride; with it,
    # the week is the one with the long ride kept and no brief.
    kept = (easy(230, SATURDAY, time(8), long=True, snapshot=PACES),)
    brief = WeekBrief(long={"bike": 180 * MINUTE})
    given = replace(inputs(), brief=brief, kept=kept)

    answer = week_of(build_week(given))

    assert lines(given, answer) == KEPT_LONG_RIDE


def test_a_kept_long_ride_is_a_long_rides_day_for_the_long_runs_rule() -> None:
    # A rider and runner, the long run on Thursday, a long ride kept on Wednesday
    # 06:00 (90 min, which takes Wednesday's window). The bike gets no long slot.
    # The long run's slot leaves out Thursday, the day after the long ride, so
    # the largest of the rest: Saturday and Sunday (150 min each), the earlier.
    # Then a slot at a time to the sport furthest behind its share (bike 0.625,
    # run 0.375 of the two): the bike at 90 min against the run's 150, Sunday
    # (180 min, largest among days with nothing); the run at 150 + 0 against
    # the bike's 270, Tuesday (90 min, earliest), Sunday holding a ride; the
    # bike, Thursday then Friday.
    #
    # Kept as an easy ride that is not long, the bike's long slot is Saturday
    # (240 min) and the long run's is Thursday, its own day.
    wishes = replace(SPORTS_WISHES, long_run_day="thu")

    def slot_days(long: bool) -> dict[Sport, list[str]]:
        found = slots_by_sport(
            phase=polarized().phase("build"),
            days=DAYS,
            windows=SPORTS_WINDOWS,
            keys=(),
            limits=NO_LIMIT,
            preferences=wishes,
            snapshot=PACES,
            sports=BIKE_RUN,
            kept=(easy(90, WEDNESDAY, time(6), long=long),),
        )
        return {sport: [one.day.strftime("%a") for one in slots] for sport, slots in found.items()}

    assert slot_days(long=True) == {"bike": ["Sun", "Thu", "Fri"], "run": ["Sat", "Tue"]}
    assert slot_days(long=False)["bike"][0] == "Sat"
    assert slot_days(long=False)["run"][0] == "Thu"


# --- windows, days and sports ---------------------------------------------------------------


def test_a_window_a_kept_session_overlaps_without_starting_at_its_start_is_not_used() -> None:
    # An easy ride kept on Tuesday 07:00 to 08:00, inside Tuesday's 06:00 to
    # 08:00 without starting at 06:00: the window is taken, and nothing is added
    # on Tuesday. The key sessions as in the plain week; the long ride on
    # Saturday 230 min; the target leaves 155 min for Sunday, as with the long
    # ride kept, a 60 min ride standing in the week.
    given = replace(inputs(), kept=(easy(60, TUESDAY, time(7, 0), snapshot=PACES),))

    answer = week_of(build_week(given))

    assert lines(given, answer) == [
        PLAIN[0],
        ("Tue", time(7, 0), "bike", OUTDOORS, 60, "fill", None, True),
        PLAIN[2],
        PLAIN[3],
        ("Sun", time(8, 0), "bike", OUTDOORS, 155, "fill", None, False),
    ]


def test_kept_sessions_that_break_rules_are_planned_around_and_keep_their_violations() -> None:
    # The short intervals kept on Monday 10:00, outside Monday's 18:00 to 20:00
    # window, and the long ones on Tuesday 06:00, 20 h later: too close, and a
    # second hard day in a row. No key session is added (both counts are kept);
    # the easy riding fills Wednesday's free window, Saturday and Sunday as the
    # plain week did Tuesday's. What the checks find is exactly what the kept
    # sessions break alone.
    given = replace(
        inputs(),
        kept=(key_at(SHORT, 1, MONDAY, time(10)), key_at(LONG, 0, TUESDAY, time(6))),
    )

    answer = week_of(build_week(given))

    assert lines(given, answer) == [
        ("Mon", time(10, 0), "bike", SHORT, 70, "key", None, True),
        ("Tue", time(6, 0), "bike", LONG, 65, "key", None, True),
        ("Wed", time(18, 0), "bike", OUTDOORS, 105, "fill", None, False),
        *PLAIN[3:],
    ]
    found = sorted(
        (one.invariant, one.case, one.where.day, one.where.start)
        for one in validate_week(answer.week, context_of(given))
    )
    assert found == [
        ("S-WINDOW", "outside_window", MONDAY, time(10, 0)),
        ("W-HARDROW", "too_many_in_row", TUESDAY, None),
        ("W-SPACING", "too_close", TUESDAY, time(6, 0)),
    ]
    assert beyond_the_kept(given, answer) == set()


def test_a_day_the_kept_sessions_already_hold_too_many_on_takes_no_key_session() -> None:
    # One session a day at most; Monday's windows 06:00 to 08:00 and 18:00 to
    # 20:00. Easy rides kept on Monday 06:00 and 12:00: two sessions, over the
    # most, which the kept sessions break alone. The validator would hide a third
    # (S-DAYMAX is already at Monday), but the kept sessions count for the day's
    # most: the short intervals do not go to Monday 18:00. They go to Tuesday
    # 06:00, the first window left with Friday (rest) and Saturday (long ride)
    # free; the long intervals to Thursday 06:00, Wednesday 18:00 being 36 h after
    # them. Easy riding: Saturday's 300 min and Sunday's 180 hold it, Wednesday's
    # 120 not needed. The target leaves 480 - 82.276 - 76.794 - 120 / 60 x
    # 42.9025 = 235.125 of load, 328.8 min, a top of 330: Saturday as long as
    # W-LONG allows, 40% of 135 + 120 + 330 = 234, 230, and Sunday 100, a load of
    # 480.84, over. With 325, Saturday 230 and Sunday 95: 477.264.
    windows = {**USUAL, MONDAY: [window(time(6, 0), time(8, 0)), window(time(18, 0), time(20, 0))]}
    kept = (easy(60, MONDAY, time(6, 0)), easy(60, MONDAY, time(12, 0)))
    given = replace(
        inputs(windows=windows, limits=replace(NO_LIMIT, max_sessions_per_day=1)), kept=kept
    )

    answer = week_of(build_week(given))

    assert lines(given, answer) == [
        ("Mon", time(6, 0), "bike", OUTDOORS, 60, "fill", None, True),
        ("Mon", time(12, 0), "bike", OUTDOORS, 60, "fill", None, True),
        ("Tue", time(6, 0), "bike", SHORT, 70, "key", None, False),
        ("Thu", time(6, 0), "bike", LONG, 65, "key", None, False),
        PLAIN[3],
        ("Sun", time(8, 0), "bike", OUTDOORS, 95, "fill", None, False),
    ]


def test_kept_sessions_alone_over_the_target_make_a_week_above_it() -> None:
    # Both key sessions kept, 82.276 + 76.794 = 159.07 against a target of 100:
    # the week of the kept sessions alone is tried even above the target, and it
    # passes, since what it breaks (its shares of time in each zone) is all its
    # own.
    given = replace(
        inputs(target=100.0),
        kept=(key_at(SHORT, 1, MONDAY, time(18)), key_at(LONG, 0, WEDNESDAY, time(18))),
    )

    answer = week_of(build_week(given))

    assert lines(given, answer) == [
        ("Mon", time(18, 0), "bike", SHORT, 70, "key", None, True),
        ("Wed", time(18, 0), "bike", LONG, 65, "key", None, True),
    ]
    assert answer.above_target is True
    assert answer.limited_by == "target"
    assert answer.load == pytest.approx(key_load(SHORT, 1) + key_load(LONG, 0), abs=1e-9)


def test_kept_sessions_on_days_with_no_window_take_nothing_from_the_days_that_have_some() -> None:
    # Thursday's window taken away; easy rides kept on Thursday and on Friday
    # (the rest day), 06:00, an hour each, on days with no window. Every session
    # added is on a day with windows: the key sessions as in the plain week, the
    # long ride on Saturday 230 min, and Sunday 95 min, what the target leaves
    # with the two kept hours.
    windows = {day: of_day for day, of_day in USUAL.items() if day != THURSDAY}
    kept = (
        easy(60, THURSDAY, time(6), snapshot=PACES),
        easy(60, FRIDAY, time(6), snapshot=PACES),
    )
    given = replace(inputs(windows=windows), kept=kept)

    answer = week_of(build_week(given))

    assert lines(given, answer) == [
        PLAIN[0],
        PLAIN[2],
        ("Thu", time(6, 0), "bike", OUTDOORS, 60, "fill", None, True),
        ("Fri", time(6, 0), "bike", OUTDOORS, 60, "fill", None, True),
        PLAIN[3],
        ("Sun", time(8, 0), "bike", OUTDOORS, 95, "fill", None, False),
    ]
    added = [one for one in answer.week.sessions if one not in kept]
    assert all(windows.get(one.day) for one in added)


def test_a_kept_run_leaves_its_day_to_no_ride() -> None:
    # A rider and runner; Saturday's windows 08:00 to 09:00 and 10:00 to 14:00.
    # Without a kept session, Saturday holds two rides, the long one at 10:00.
    # An easy run kept on Saturday 08:00 takes its first window, and its sport is
    # on the day: no ride is added on Saturday.
    windows = {
        **SPORTS_WINDOWS,
        SATURDAY: [window(time(8, 0), time(9, 0)), window(time(10, 0), time(14, 0))],
    }
    plain = sports_inputs(windows=windows, sports=BIKE_RUN)
    given = replace(plain, kept=(easy(60, SATURDAY, time(8), template_id=RUN_EASY),))

    on_saturday_plain = [
        one.sport for one in week_of(build_week(plain)).week.sessions if one.day == SATURDAY
    ]
    on_saturday = [
        one.sport for one in week_of(build_week(given)).week.sessions if one.day == SATURDAY
    ]

    assert on_saturday_plain == ["bike", "bike"]
    assert on_saturday == ["run", "run"]


# --- bricks ---------------------------------------------------------------------------------


def test_a_kept_brick_closes_its_day() -> None:
    # A ride then run brick kept on Saturday: the ride 08:00 to 09:30, the run
    # 09:30 to 10:00. Saturday has a second window, 15:00 to 18:00, which no
    # session added takes: the day is the brick's.
    windows = {
        **SPORTS_WINDOWS,
        SATURDAY: [window(time(8, 0), time(12, 0)), window(time(15, 0), time(18, 0))],
    }
    legs = (
        easy(90, SATURDAY, time(8, 0), brick=1),
        easy(30, SATURDAY, time(9, 30), template_id=RUN_EASY, brick=2),
    )
    given = sports_inputs(windows=windows, sports=BIKE_RUN, kept=legs)

    answer = week_of(build_week(given))

    assert [one for one in answer.week.sessions if one.day == SATURDAY] == list(legs)
    assert beyond_the_kept(given, answer) == set()


def test_a_brick_asked_on_a_day_with_a_kept_session_is_left_out() -> None:
    # A ride then run brick asked on Sunday, whose windows are 08:00 to 11:00 and
    # 17:00 to 18:00. Without a kept session the brick is held in the morning.
    # An easy run kept on Sunday 17:00: the brick is left out, and no session of
    # the week is a leg.
    windows = {
        **SPORTS_WINDOWS,
        SUNDAY: [window(time(8, 0), time(11, 0)), window(time(17, 0), time(18, 0))],
    }
    wishes = replace(SPORTS_WISHES, bricks=(("sun", "bike_run"),))
    plain = sports_inputs(windows=windows, sports=BIKE_RUN, preferences=wishes)
    given = replace(plain, kept=(easy(30, SUNDAY, time(17), template_id=RUN_EASY),))

    legs_plain = [
        (one.day, one.brick)
        for one in week_of(build_week(plain)).week.sessions
        if one.brick is not None
    ]
    legs = [one for one in week_of(build_week(given)).week.sessions if one.brick is not None]

    assert legs_plain == [(SUNDAY, 1), (SUNDAY, 2)]
    assert legs == []
