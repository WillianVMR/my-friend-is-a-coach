"""The long key session in the week builder (long distance, stage 3, piece 3: L1 to L5).

A key template marked `long` is, in a week that takes it, its sport's long session of
that week. The shipped Polarized file with a key template of the bike and of the run
marked long (`long_laid`), the usual week, preferences and levels of
`tests.planner.week_inputs` unless a test says otherwise. The file's build phase
holds, in this order, bike_short_intervals (70 min at level 1), bike_long_intervals
(65 min at level 0), run_short_intervals, run_long_intervals, and the swim's; one or
two key sessions a week, at most two rides and one run. Every window, preference,
threshold and session is made up; the weeks below were worked out by hand from the
rules each test names, and checked against what the builder answers.

The same week on the file with nothing marked
(`test_week.test_a_whole_week_of_the_polarized_build_phase`) is

    Monday     18:00  short intervals    70 min  key
    Tuesday    06:00  easy ride         105 min
    Wednesday  18:00  long intervals     65 min  key
    Saturday   08:00  easy ride         230 min  long
    Sunday     08:00  easy ride         110 min
"""

from dataclasses import replace
from datetime import date, time

import pytest

from app.athlete.preferences import Preferences
from app.methodology.loader import LoadedMethodology
from app.planner.brief import KeyChoice, WeekBrief
from app.planner.fill import slots_by_sport
from app.planner.model import PlannedWeek
from app.planner.sessions import fill_session
from app.planner.week import (
    CountWeek,
    Refusal,
    WeekInputs,
    _instead_of_long,
    build_week,
    weeks_by_count,
)
from tests.planner.templates import template_of
from tests.planner.week_inputs import (
    LONG,
    NO_LIMIT,
    OUTDOORS,
    SHORT,
    USUAL,
    built,
    inputs,
    key_at,
    polarized,
    window,
)
from tests.strategies import long_laid
from tests.validation.weeks import (
    BEFORE,
    DAYS,
    MONDAY,
    PACES,
    SATURDAY,
    SUNDAY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
)

RUN_SHORT = "run_short_intervals"
RUN_LONG = "run_long_intervals"
RUN_OUTDOORS = "run_endurance_outdoor"

Line = tuple[str, time, str, int, str]


def marked(at: int = 1) -> LoadedMethodology:
    """The Polarized file with the bike's and the run's key template number `at` marked
    long: 1 marks bike_long_intervals and run_long_intervals, 0 the short ones."""
    return long_laid(polarized(), at=at)


def lines(week: PlannedWeek) -> list[Line]:
    """Each session as (weekday, start, template, minutes, reason)."""
    return [
        (one.day.strftime("%a"), one.start, template_of(one), one.seconds // 60, one.reason)
        for one in week.sessions
    ]


def by_count(given: WeekInputs, *, first: int | None = None) -> dict[int, CountWeek]:
    answer = weeks_by_count(given, target=None, judge_ramp=False, first=first)
    assert not isinstance(answer, Refusal), answer
    return {one.count: one for one in answer}


def made(one: CountWeek) -> list[str]:
    return [template_of(session) for session in one.keys]


# --- L1: its day ----------------------------------------------------------------------------


def test_a_long_key_ride_goes_to_the_long_rides_day() -> None:
    # Long intervals are the bike's long session: before the passes that keep
    # Saturday free of key sessions, they are tried on Saturday, and stand there; the
    # short intervals go to the first day the first pass allows, Monday. The easy rides
    # take Tuesday, Wednesday, Thursday and Sunday.
    given = inputs(marked())

    week = built(build_week(given), given).week

    assert lines(week) == [
        ("Mon", time(18, 0), SHORT, 70, "key"),
        ("Tue", time(6, 0), OUTDOORS, 90, "fill"),
        ("Wed", time(18, 0), OUTDOORS, 90, "fill"),
        ("Thu", time(6, 0), OUTDOORS, 85, "fill"),
        ("Sat", time(8, 0), LONG, 65, "key"),
        ("Sun", time(8, 0), OUTDOORS, 180, "fill"),
    ]


def test_with_the_short_intervals_marked_they_go_to_saturday() -> None:
    given = inputs(marked(at=0))

    week = built(build_week(given), given).week

    assert [line for line in lines(week) if line[4] == "key"] == [
        ("Mon", time(18, 0), LONG, 65, "key"),
        ("Sat", time(8, 0), SHORT, 70, "key"),
    ]


def test_a_long_key_ride_saturday_cannot_hold_is_placed_as_any_key_session() -> None:
    # Saturday's one window lasts thirty minutes: no key session fits it, so the
    # long intervals are placed by the passes, where the file with nothing marked
    # places them, on Wednesday.
    windows = {**USUAL, SATURDAY: [window(time(8, 0), time(8, 30))]}
    given = inputs(marked(), windows=windows)

    week = built(build_week(given), given).week
    alone = build_week(inputs(windows=windows))

    assert not isinstance(alone, Refusal)
    keys = [line for line in lines(week) if line[4] == "key"]
    assert keys == [line for line in lines(alone.week) if line[4] == "key"]
    assert keys == [("Mon", time(18, 0), SHORT, 70, "key"), ("Wed", time(18, 0), LONG, 65, "key")]


def test_with_no_long_rides_day_a_long_key_ride_is_placed_as_any_key_session() -> None:
    wishes = Preferences(long_ride_day=None, rest_day="fri", easy_rides="outdoor")
    on_the_file = by_count(inputs(marked(), preferences=wishes))
    alone = by_count(inputs(preferences=wishes))

    for count, one in on_the_file.items():
        assert one.placed == alone[count].placed


def test_the_long_days_wish_is_only_for_a_sport_planned() -> None:
    # A week of the run alone: the long ride's day is no wish, and the long run's day,
    # none here, neither. The long run intervals go where any key run would.
    on_the_file = by_count(inputs(marked(), sports=("run",), snapshot=PACES))
    alone = by_count(inputs(sports=("run",), snapshot=PACES))

    for count, one in on_the_file.items():
        assert one.placed == alone[count].placed


# --- L2: no second long session -------------------------------------------------------------


def test_a_week_with_a_long_key_ride_has_no_easy_ride_called_long() -> None:
    given = inputs(marked())

    week = built(build_week(given), given).week

    assert [one.reason for one in week.sessions if not one.key] == ["fill"] * 4


def test_with_no_long_rides_day_the_easy_rides_are_as_long_and_none_is_called_long() -> None:
    # Placed where the file with nothing marked places them, the key sessions leave
    # the easy rides the same slots and lengths; only the long one's name goes.
    wishes = Preferences(long_ride_day=None, rest_day="fri", easy_rides="outdoor")
    given = inputs(marked(), preferences=wishes)

    week = built(build_week(given), given).week

    assert lines(week) == [
        ("Mon", time(18, 0), SHORT, 70, "key"),
        ("Tue", time(6, 0), OUTDOORS, 105, "fill"),
        ("Wed", time(18, 0), LONG, 65, "key"),
        ("Sat", time(8, 0), OUTDOORS, 230, "fill"),
        ("Sun", time(8, 0), OUTDOORS, 110, "fill"),
    ]


# --- L3: the athlete's own wish wins --------------------------------------------------------


def test_kept_sessions_that_hold_the_long_ride_take_no_long_key_template() -> None:
    # A long ride of three hours kept on Sunday. The cycle of the bike is short then
    # long intervals; two key sessions take both, and the long one gives way to the
    # bike's next template not marked long, the short intervals again.
    template = next(
        one for one in polarized().phase("build").fill_sessions.templates if one.id == OUTDOORS
    )
    kept = fill_session(
        template, 10_800, day=SUNDAY, start=time(8, 0), snapshot=inputs().snapshot, long=True
    )

    counts = by_count(replace(inputs(marked()), kept=(kept,)))

    assert made(counts[2]) == [SHORT, SHORT]
    assert made(counts[1]) == [SHORT]


def test_a_brief_that_sets_the_long_rides_length_takes_no_long_key_template() -> None:
    counts = by_count(replace(inputs(marked()), brief=WeekBrief(long={"bike": 10_800})))

    assert made(counts[2]) == [SHORT, SHORT]
    built_week = counts[2].built
    assert built_week is not None
    # The brief's long ride is the week's long session, on Saturday.
    assert ("Sat", time(8, 0), OUTDOORS, 180, "long") in lines(built_week.week)


def test_a_brick_on_the_long_rides_day_takes_no_long_key_ride() -> None:
    # A ride then run brick on Saturday, the long ride's day, and the week of the bike
    # and the run starting at the cycle's third place: long intervals of the bike, then
    # of the run. The brick holds a ride, so the long ride gives way to the short
    # intervals; the long run day is none, so the run's long intervals stay.
    wishes = Preferences(
        long_ride_day="sat", rest_day="fri", easy_rides="outdoor", bricks=(("sat", "bike_run"),)
    )
    with_brick = by_count(
        inputs(marked(), sports=("bike", "run"), snapshot=PACES, preferences=wishes), first=2
    )
    without = by_count(inputs(marked(), sports=("bike", "run"), snapshot=PACES), first=2)

    assert made(with_brick[2]) == [SHORT, RUN_LONG]
    assert made(without[2]) == [LONG, RUN_LONG]
    week = with_brick[2].built
    assert week is not None
    assert [line[:3] for line in lines(week.week) if line[0] == "Sat"] == [
        ("Sat", time(8, 0), OUTDOORS),
        ("Sat", time(12, 30), RUN_OUTDOORS),
    ]
    # The run's long intervals are the run's long session: no easy run is called long.
    assert all(one.reason != "long" for one in week.week.sessions if one.sport == "run")


def test_a_sport_takes_one_long_key_template_a_week_at_most() -> None:
    # From the cycle's second place, two key sessions of the bike alone: long
    # intervals, then, wrapping round, short intervals; the long one stays.
    assert made(by_count(inputs(marked()), first=1)[2]) == [LONG, SHORT]
    # Asked twice (as a brief may ask a template twice), the second gives way to the
    # bike's next template not marked long, at its level; a run asked beside them
    # stays. With the bike's long session said already, the first gives way too.
    templates = marked().phase("build").key_sessions.templates
    of = {one.id: one for one in templates}
    levels = {SHORT: 1, LONG: 0}
    twice = [(of[LONG], 0), (of[LONG], 0), (of[RUN_SHORT], 0)]

    assert _instead_of_long(twice, templates, (), levels) == [
        (of[LONG], 0),
        (of[SHORT], 1),
        (of[RUN_SHORT], 0),
    ]
    assert _instead_of_long(twice, templates, ("bike",), levels) == [
        (of[SHORT], 1),
        (of[SHORT], 1),
        (of[RUN_SHORT], 0),
    ]
    # A sport whose only template is marked long takes no key session by that turn.
    bike_alone = tuple(one for one in templates if one.id != SHORT)
    assert _instead_of_long(twice, bike_alone, (), levels) == [
        (of[LONG], 0),
        (of[RUN_SHORT], 0),
    ]


def test_a_brief_asks_no_long_key_session_beside_its_sports_long_length() -> None:
    brief = WeekBrief(keys=(KeyChoice(LONG),), long={"bike": 10_800})

    with pytest.raises(ValueError, match="no long key session beside"):
        replace(inputs(marked()), brief=brief)
    # Nothing marked, or the run's length: accepted.
    replace(inputs(), brief=brief)
    replace(
        inputs(marked(), sports=("bike", "run"), snapshot=PACES),
        brief=WeekBrief(keys=(KeyChoice(LONG),), long={"run": 3_600}),
    )


def test_a_brief_that_asks_the_long_key_template_keeps_it() -> None:
    counts = by_count(replace(inputs(marked()), brief=WeekBrief(keys=(KeyChoice(LONG),))))

    assert made(counts[1]) == [LONG]
    week = counts[1].built
    assert week is not None
    assert ("Sat", time(8, 0), LONG, 65, "key") in lines(week.week)


# --- L4: when it fits nowhere ---------------------------------------------------------------


def test_a_long_key_session_that_fits_no_window_gives_way_to_the_next_template() -> None:
    # Every window lasts 65 minutes: the long intervals (65 min) fit, the short ones
    # (70 min) fit none. On the file with nothing marked, every count asks the short
    # intervals and the week is refused. With the short intervals marked long, each
    # count is tried again with them replaced by the bike's next template not marked
    # long, the long intervals, and the week is built.
    windows = {
        day: [window(time(hour, 0), time(hour + 1, 5))]
        for day, hour in [
            (MONDAY, 18),
            (TUESDAY, 6),
            (WEDNESDAY, 18),
            (THURSDAY, 6),
            (SATURDAY, 8),
            (SUNDAY, 8),
        ]
    }
    alone = build_week(inputs(windows=windows))
    given = inputs(marked(at=0), windows=windows)

    assert isinstance(alone, Refusal)
    assert alone.case == "no_window_for_a_key_session"
    week = built(build_week(given), given).week
    counts = by_count(given)
    assert made(counts[2]) == [LONG, LONG]
    assert made(counts[1]) == [LONG]
    assert all(one.built is not None for one in counts.values())
    # Of the two counts' weeks, the builder chooses the one key session's.
    assert [line for line in lines(week) if line[4] == "key"] == [
        ("Mon", time(18, 0), LONG, 65, "key")
    ]


# --- L5: the rules that read "the long session" ---------------------------------------------


def test_a_long_key_ride_the_sunday_before_keeps_the_long_run_off_monday() -> None:
    # A week of the run alone whose largest window is Monday's, three hours: the long
    # run's slot. With the week before's long intervals on Sunday marked long, Monday
    # is the day after a long ride, and the long run goes to Tuesday's first window.
    wishes = Preferences(long_ride_day=None, rest_day="fri", easy_rides="outdoor")
    windows = {
        MONDAY: [window(time(18, 0), time(21, 0))],
        TUESDAY: [window(time(6, 0), time(7, 0))],
        WEDNESDAY: [window(time(18, 0), time(19, 0))],
    }
    before = [key_at(LONG, 0, BEFORE[6], time(8, 0), marked())]

    def first_run_slot(long_ids: frozenset[str]) -> date:
        slots = slots_by_sport(
            phase=marked().phase("build"),
            days=DAYS,
            windows=windows,
            keys=(),
            limits=NO_LIMIT,
            preferences=wishes,
            snapshot=PACES,
            sports=("run",),
            before=before,
            long_ids=long_ids,
        )
        return slots["run"][0].day

    assert first_run_slot(frozenset({LONG})) == TUESDAY
    assert first_run_slot(frozenset()) == MONDAY


def test_a_key_session_marked_long_as_placed_holds_its_sports_long_slot() -> None:
    # The long intervals placed on Saturday, and Monday named the long ride's day.
    # With nothing marked, the long ride's slot comes first, on Monday. Marked, the bike
    # holds its long session already, so the long ride's step is not run and the slots
    # are handed out one at a time from the largest, Sunday's three hours.
    key = key_at(LONG, 0, SATURDAY, time(8, 0), marked())

    def bike_slots(long_ids: frozenset[str]) -> list[tuple[str, int]]:
        slots = slots_by_sport(
            phase=marked().phase("build"),
            days=DAYS,
            windows=USUAL,
            keys=(key,),
            limits=NO_LIMIT,
            preferences=Preferences(long_ride_day="mon", rest_day="fri", easy_rides="outdoor"),
            snapshot=PACES,
            sports=("bike",),
            long_ids=long_ids,
        )
        return [(one.day.strftime("%a"), one.most // 60) for one in slots["bike"]]

    assert bike_slots(frozenset())[0] == ("Mon", 120)
    assert bike_slots(frozenset({LONG}))[0] == ("Sun", 180)
