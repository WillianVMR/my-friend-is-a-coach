"""The week builder plans double threshold days (double-threshold days, stage 3, piece 4):
`app.planner.doubles` (`asked_days`, R1; `planned_doubles`, R2; `left_out`, R5), the
tries of `weeks_by_count` (R3) and the one key session a day of `place_keys` (R4).

The shipped Norwegian file with a `double_days` block laid on (2 a week, 6 hours
apart, `double_days_laid`), its build phase, and the thresholds of `PACES`, unless a
test says otherwise. Its threshold templates at their first level, read from the
file and worked out by hand:

- `bike_threshold_12min`: 20 min + 3 x (12 + 2) min + 15 min = 77 min, work 12 min;
- `bike_threshold_8min`: 20 min + 4 x (8 + 2) min + 15 min = 75 min, work 8 min;
- `run_threshold_6min`: 15 min + 4 x (6 + 1) min + 10 min = 53 min;
- `run_threshold_3min`: 15 min + 8 x (3 + 1) min + 10 min = 57 min;
- `swim_threshold_100s` and `swim_threshold_200s`: work of 100 m and 200 m.

The cycle of the file's key templates, in its order: bike 8 min, bike 12 min, bike VO2
(high), run VO2 (high), run 6 min, run 3 min, swim 100s, swim VO2 (high), swim 200s.
Every window, preference and threshold is made up.
"""

from collections import Counter
from dataclasses import replace
from datetime import date, time

import pytest

from app.athlete.availability import Limits, Weekday, Window
from app.athlete.preferences import Preferences
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import Methodology, Sport
from app.planner.doubles import (
    LEFT_OUT,
    asked_days,
    double_days,
    first_level,
    left_out,
    planned_doubles,
)
from app.planner.model import EventDay, PlannedSession, PlannedWeek
from app.planner.schedule import JUDGED, place_keys
from app.planner.sessions import key_session
from app.planner.week import (
    BuiltWeek,
    CountWeek,
    Refusal,
    WeekInputs,
    build_week,
    key_cycle,
    level_of,
    weeks_by_count,
)
from app.validation.week import validate_week
from tests.planner.templates import template_of
from tests.planner.week_inputs import built, context_of, inputs, window
from tests.strategies import double_days_laid, shown_norwegian, without_double_days
from tests.validation.weeks import (
    BEFORE,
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
HOUR = 3_600


def laid(per_week_max: int = 2, hours: int = 6) -> LoadedMethodology:
    return double_days_laid(shown_norwegian(), per_week_max, hours)


# The cyclist: Tuesday and Thursday 06:00 to 07:30 and 17:30 to 19:00, any sport;
# Wednesday and Friday 06:00 to 07:30, Saturday 08:00 to 12:00, Sunday 08:00 to 11:00.
CYCLIST: dict[date, list[Window]] = {
    TUESDAY: [window(time(6, 0), time(7, 30)), window(time(17, 30), time(19, 0))],
    WEDNESDAY: [window(time(6, 0), time(7, 30))],
    THURSDAY: [window(time(6, 0), time(7, 30)), window(time(17, 30), time(19, 0))],
    FRIDAY: [window(time(6, 0), time(7, 30))],
    SATURDAY: [window(time(8, 0), time(12, 0))],
    SUNDAY: [window(time(8, 0), time(11, 0))],
}
# The triathlete: the cyclist's week, but Tuesday's and Thursday's evening window is
# 18:30 to 19:30 for the swim alone.
TRIATHLETE: dict[date, list[Window]] = {
    **CYCLIST,
    TUESDAY: [window(time(6, 0), time(7, 30)), window(time(18, 30), time(19, 30), "swim")],
    THURSDAY: [window(time(6, 0), time(7, 30)), window(time(18, 30), time(19, 30), "swim")],
}
WISHES = Preferences(long_ride_day="sat", rest_day="mon", easy_rides="outdoor")
EVERY: tuple[Sport, ...] = ("bike", "run", "swim")
TEN_HOURS = Limits(max_sessions_per_day=2, weekly_minutes_max=600)


def week_of_doubles(
    windows: dict[date, list[Window]] = CYCLIST,
    *,
    methodology: LoadedMethodology | None = None,
    sports: tuple[Sport, ...] = ("bike",),
    doubles: tuple[Weekday, ...] = ("tue", "thu"),
    limits: Limits = TEN_HOURS,
    target: float = 520.0,
    before: tuple[PlannedSession, ...] = (),
) -> WeekInputs:
    made = inputs(
        methodology if methodology is not None else laid(),
        target=target,
        windows=windows,
        limits=limits,
        preferences=WISHES,
        snapshot=PACES,
        levels={},
        before=before,
        sports=sports,
    )
    return replace(made, doubles=doubles)


def phase_of(given: WeekInputs) -> Methodology:
    return given.methodology.phase(given.week.phase)


def counts_of(given: WeekInputs) -> tuple[CountWeek, ...]:
    """What every count of key days came to, with the week's target and W-RAMP judged."""
    answer = weeks_by_count(given, target=given.week.target_load, judge_ramp=True, first=None)
    assert not isinstance(answer, Refusal)
    return answer


# --- the input ----------------------------------------------------------------------------


def test_the_doubles_are_none_by_default() -> None:
    assert inputs().doubles == ()


@pytest.mark.parametrize(
    "doubles",
    [("thu", "tue"), ("tue", "tue"), ("tuesday",), ["tue"], (1,)],
)
def test_doubles_not_weekdays_in_weekday_order_each_once_are_refused(doubles: object) -> None:
    with pytest.raises(ValueError, match="weekdays in weekday order, each once"):
        replace(inputs(), doubles=doubles)  # type: ignore[arg-type]


# --- R1: which days are asked ---------------------------------------------------------------


def asked(**changes: object) -> tuple[date, ...]:
    given: dict[str, object] = {
        "week": WEEK,
        "planned_days": 7,
        "rest_day": "mon",
        "kept_days": (),
        "brick_days": (),
        "phase": laid().phase("build"),
        "keys_named": False,
        "most_a_day": 2,
        "event_days": (),
        "light_days": (),
    }
    given.update(changes)
    wished = given.pop("wished", ("tue", "thu", "sat"))
    return asked_days(wished, **given)  # type: ignore[arg-type]


def test_the_wished_days_are_asked_up_to_the_most_a_week() -> None:
    # Three wished, two a week: the first two in weekday order.
    assert asked() == (TUESDAY, THURSDAY)


def test_the_most_a_week_cuts_after_the_other_reasons() -> None:
    # Thursday is left out by a kept session, so Saturday is the second.
    assert asked(kept_days={THURSDAY}) == (TUESDAY, SATURDAY)
    assert asked(phase=laid(per_week_max=1).phase("build")) == (TUESDAY,)


def test_a_day_not_planned_is_not_asked() -> None:
    # Three planned days: Monday to Wednesday.
    assert asked(planned_days=3) == (TUESDAY,)


def test_the_rest_day_is_not_asked() -> None:
    assert asked(rest_day="tue") == (THURSDAY, SATURDAY)


def test_a_day_of_a_kept_session_is_not_asked() -> None:
    assert asked(kept_days={TUESDAY}) == (THURSDAY, SATURDAY)


def test_a_day_of_a_brick_asked_is_not_asked() -> None:
    assert asked(brick_days={TUESDAY}) == (THURSDAY, SATURDAY)


def test_an_event_day_is_not_asked() -> None:
    # The day of an event, of any priority, is never asked (the checker's ruling of
    # the merge with step 15 of stage 3): Tuesday out, Thursday and Saturday asked.
    assert asked(event_days={TUESDAY}) == (THURSDAY, SATURDAY)


def test_a_lighter_day_before_a_b_event_is_not_asked() -> None:
    # Thursday a lighter day: Tuesday and Saturday, the most a week cutting after.
    assert asked(light_days={THURSDAY}) == (TUESDAY, SATURDAY)


def test_nothing_is_asked_on_a_phase_without_the_block() -> None:
    assert asked(phase=without_double_days(shown_norwegian()).phase("build")) == ()


def test_nothing_is_asked_when_the_brief_names_the_key_sessions() -> None:
    assert asked(keys_named=True) == ()


def test_nothing_is_asked_when_a_day_holds_one_session() -> None:
    assert asked(most_a_day=1) == ()


def test_a_brick_asked_on_a_wished_day_takes_the_day_in_a_built_week() -> None:
    # A swim then run brick on Tuesday (a brick of the triathlete's sports): only
    # Thursday is tried, and Tuesday holds no key session.
    given = week_of_doubles(TRIATHLETE, sports=EVERY)
    given = replace(given, preferences=replace(WISHES, bricks=(("tue", "swim_run"),)))

    week = built(build_week(given), given)

    assert set(double_days(week.week.sessions, phase_of(given))) <= {THURSDAY}
    assert all(one.day != TUESDAY for one in week.week.sessions if one.key)


# --- R2: what a double day holds --------------------------------------------------------------


def doubles_of(
    days: tuple[date, ...] = (TUESDAY, THURSDAY),
    windows: dict[date, list[Window]] = CYCLIST,
    *,
    sports: tuple[Sport, ...] = ("bike",),
    hours: int = 6,
    before: tuple[PlannedSession, ...] = (),
) -> list[tuple[date, list[tuple[time, str, int | None]]]]:
    found = planned_doubles(
        days,
        windows=windows,
        sports=sports,
        phase=laid(hours=hours).phase("build"),
        snapshot=PACES,
        before=before,
    )
    return [
        (one.day, [(each.start, template_of(each), each.level) for each in one.sessions])
        for one in found
    ]


def test_the_cyclists_double_days_hold_the_12_minute_repeats_then_the_8_minute_ones() -> None:
    # One sport twice: the bike's first two threshold templates, the longer work step
    # (12 min against 8 min) first, each at its first level (index 0), from each
    # window's start. 06:00 + 77 min = 07:17, and 17:30 is 10 h 13 min later.
    day = [(time(6, 0), "bike_threshold_12min", 0), (time(17, 30), "bike_threshold_8min", 0)]

    assert doubles_of() == [(TUESDAY, day), (THURSDAY, day)]


def test_the_triathletes_double_days_are_a_ride_then_a_swim_and_a_run_then_a_swim() -> None:
    # Tuesday: the first sport pair, a ride in the morning and a swim in the evening,
    # each its sport's first threshold template. Thursday: the pairs without the
    # bike, Tuesday's land sport, come first, so a run then a swim; the swim takes the
    # one after Tuesday's.
    assert doubles_of(windows=TRIATHLETE, sports=EVERY) == [
        (
            TUESDAY,
            [(time(6, 0), "bike_threshold_8min", 0), (time(18, 30), "swim_threshold_100s", 0)],
        ),
        (
            THURSDAY,
            [(time(6, 0), "run_threshold_6min", 0), (time(18, 30), "swim_threshold_200s", 0)],
        ),
    ]


def test_a_second_session_too_soon_after_the_first_ends_makes_no_pair() -> None:
    # Twelve hours from the end of the morning ride: 07:17 + 12 h = 19:17, after the
    # evening window's 17:30 start, whichever ride comes first (07:15 + 12 h = 19:15).
    assert doubles_of(hours=12) == []
    # Ten hours: 07:17 + 10 h = 17:17, before 17:30.
    assert len(doubles_of(hours=10)) == 2


def test_a_session_longer_than_its_window_makes_no_pair() -> None:
    # A morning window of 06:00 to 07:00, 60 minutes, holds neither ride (77 and 75 min).
    short = {
        **CYCLIST,
        TUESDAY: [window(time(6, 0), time(7, 0)), window(time(17, 30), time(19, 0))],
    }

    assert [day for day, _ in doubles_of(windows=short)] == [THURSDAY]


def test_a_day_of_one_window_has_no_pair() -> None:
    assert doubles_of(days=(WEDNESDAY,)) == []


def test_the_templates_carry_on_from_the_week_before() -> None:
    # The week before's latest threshold ride is the 8-minute repeats and its latest
    # threshold swim the 200s: Tuesday's ride is the 12-minute repeats and its swim the
    # 100s; Thursday's swim the 200s, the one after Tuesday's.
    norwegian = shown_norwegian()
    ride = next(
        one
        for one in norwegian.methodology.key_sessions.templates
        if one.id == "bike_threshold_8min"
    )
    swim = next(
        one
        for one in norwegian.methodology.key_sessions.templates
        if one.id == "swim_threshold_200s"
    )
    before = (
        key_session(ride, 0, day=BEFORE[1], start=time(6, 0), snapshot=PACES),
        key_session(swim, 0, day=BEFORE[3], start=time(18, 30), snapshot=PACES),
    )

    found = doubles_of(windows=TRIATHLETE, sports=EVERY, before=before)

    assert found == [
        (
            TUESDAY,
            [(time(6, 0), "bike_threshold_12min", 0), (time(18, 30), "swim_threshold_100s", 0)],
        ),
        (
            THURSDAY,
            [(time(6, 0), "run_threshold_6min", 0), (time(18, 30), "swim_threshold_200s", 0)],
        ),
    ]


def test_a_sport_not_planned_is_in_no_pair() -> None:
    # The bike and the swim, no run: Tuesday a ride then a swim. Thursday, the pairs
    # without the bike come first, and of them (run, swim) and (swim, run) hold a sport
    # not planned, so a swim then a swim: the swim's first two threshold templates,
    # the 200s (work 200 m) before the 100s (work 100 m).
    found = doubles_of(windows=TRIATHLETE, sports=("bike", "swim"))

    assert found == [
        (
            TUESDAY,
            [(time(6, 0), "bike_threshold_8min", 0), (time(18, 30), "swim_threshold_100s", 0)],
        ),
        (
            THURSDAY,
            [(time(6, 0), "swim_threshold_200s", 0), (time(18, 30), "swim_threshold_100s", 0)],
        ),
    ]


def test_the_first_level_is_the_level_of_no_level_named() -> None:
    for template in shown_norwegian().methodology.key_sessions.templates:
        assert first_level(template) == level_of(template, {})


# --- R3: the week around them --------------------------------------------------------------


def test_a_week_of_two_double_days_and_a_high_session_passes_every_check() -> None:
    given = week_of_doubles()

    three = next(one for one in counts_of(given) if one.count == 3)
    assert three.built is not None
    week = three.built.week
    assert validate_week(week, context_of(given)) == []
    assert set(double_days(week.sessions, phase_of(given))) == {TUESDAY, THURSDAY}
    # Three key days: two double days and one single session, high.
    singles = [one for one in week.sessions if one.key and one.day not in (TUESDAY, THURSDAY)]
    assert [one.category for one in singles] == ["high"]


def test_the_first_single_session_is_high() -> None:
    # Going on from no week before, the cycle starts at the 8-minute repeats; the first
    # single session beside double days is the next high template from there, the
    # bike's VO2 intervals (the run's and the swim's are not planned).
    given = week_of_doubles()
    cycle = key_cycle(phase_of(given), given.sports)
    assert cycle[0].id == "bike_threshold_8min"

    three = next(one for one in counts_of(given) if one.count == 3)
    assert [one.template_id for one in three.keys] == ["bike_vo2_intervals"]


def test_a_count_below_the_double_days_is_not_tried() -> None:
    # Key sessions 1 to 3 a week; with two double days the counts tried are 3 and 2.
    given = week_of_doubles()

    assert [one.count for one in counts_of(given)] == [3, 2]


def test_a_week_with_two_double_days_is_built() -> None:
    given = week_of_doubles()

    week = built(build_week(given), given)

    assert set(double_days(week.week.sessions, phase_of(given))) == {TUESDAY, THURSDAY}
    # A double day holds nothing else.
    for day in (TUESDAY, THURSDAY):
        assert sum(one.day == day for one in week.week.sessions) == 2


def test_a_lighter_day_wished_is_not_asked_and_the_other_double_day_is_held() -> None:
    # A B event on Saturday with 3 lighter days, Wednesday to Friday (the merge with
    # step 15 of stage 3): Thursday, wished, is a lighter day, so it is never asked and
    # is said as left out; Tuesday's double day is held. Saturday, the event's day, is
    # closed (no window) and stands for one of the week's key sessions, so Tuesday's
    # double day, one key day, and the event make the week's two; the lighter days and
    # Sunday hold easy rides alone.
    windows = {day: of_day for day, of_day in CYCLIST.items() if day != SATURDAY}
    given = replace(
        week_of_doubles(windows), events=(EventDay(day=SATURDAY, priority="B", light_days=3),)
    )

    week = built(build_week(given), given)

    assert set(double_days(week.week.sessions, phase_of(given))) == {TUESDAY}
    assert left_out(given.doubles, week.week.sessions, phase_of(given)) == ("thu",)
    assert not any(one.key for one in week.week.sessions if one.day in (WEDNESDAY, THURSDAY))
    assert sum(one.day == TUESDAY for one in week.week.sessions) == 2


def test_an_event_day_wished_is_not_asked_and_the_other_double_day_is_held() -> None:
    # A C event on Thursday, wished: its day is closed and never asked, so it is said as
    # left out, and Tuesday's double day is held beside it.
    windows = {day: of_day for day, of_day in CYCLIST.items() if day != THURSDAY}
    given = replace(week_of_doubles(windows), events=(EventDay(day=THURSDAY, priority="C"),))

    week = built(build_week(given), given)

    assert set(double_days(week.week.sessions, phase_of(given))) == {TUESDAY}
    assert left_out(given.doubles, week.week.sessions, phase_of(given)) == ("thu",)
    assert not any(one.day == THURSDAY for one in week.week.sessions)


def test_a_week_too_small_for_two_holds_one_double_day_and_single_sessions() -> None:
    # Seven hours a week. Two double days hold 2 x (77 + 75) = 304 min of riding, of
    # which 2 x (36 + 32) = 136 min at threshold: with the easy riding around them the
    # week cannot keep its moderate share within the band, so Tuesday's, the
    # earliest, is left out and Thursday's kept, with a single high session.
    given = week_of_doubles(limits=Limits(max_sessions_per_day=2, weekly_minutes_max=420))

    week = built(build_week(given), given)

    assert set(double_days(week.week.sessions, phase_of(given))) == {THURSDAY}
    singles = [one for one in week.week.sessions if one.key and one.day != THURSDAY]
    assert singles
    assert singles[0].category == "high"
    assert left_out(given.doubles, week.week.sessions, phase_of(given)) == ("tue",)


def test_a_week_too_small_for_one_is_exactly_the_week_without_doubles() -> None:
    # Three hours a week: one double day's 152 min leave too little easy riding for the
    # low band, and every try fails but the last, which is the week of today's code.
    given = week_of_doubles(limits=Limits(max_sessions_per_day=2, weekly_minutes_max=180))

    answer = build_week(given)

    assert answer == build_week(replace(given, doubles=()))
    assert isinstance(answer, BuiltWeek)
    assert double_days(answer.week.sessions, phase_of(given)) == {}


def test_a_week_whose_two_double_days_are_only_above_target_holds_one_the_later() -> None:
    # A target of 371 (the made-up cyclist's first week): the lightest week of the two
    # double days the builder finds carries 418.3, above it, so that try gives way (a
    # double day is held only in a week within its target, the checker's ruling of
    # piece 6). The next try leaves out the earliest, Tuesday's, and holds Thursday's,
    # within the target, beside a single high session.
    given = week_of_doubles(target=371.0)

    answer = build_week(given)
    week = built(answer, given)

    assert not week.above_target
    assert week.load <= 371.0
    assert set(double_days(week.week.sessions, phase_of(given))) == {THURSDAY}
    assert left_out(given.doubles, week.week.sessions, phase_of(given)) == ("tue",)
    singles = [one for one in week.week.sessions if one.key and one.day != THURSDAY]
    assert [one.category for one in singles][:1] == ["high"]
    # With the target raised to 520 both are held (as in the tests above).
    roomy = week_of_doubles(target=520.0)
    assert set(double_days(built(build_week(roomy), roomy).week.sessions, phase_of(roomy))) == {
        TUESDAY,
        THURSDAY,
    }


def test_a_week_where_every_try_with_a_double_day_is_above_target_is_the_week_with_none() -> None:
    # A target of 150: one double day of the two threshold rides at their first level
    # carries their two loads, worked out by `key_session` below and more than 150
    # together, before any easy riding, so every try with a double day is above the
    # target and gives way. The last try is the week with no day wished.
    given = week_of_doubles(target=150.0)
    rides = [
        key_session(one, 0, day=TUESDAY, start=time(6, 0), snapshot=PACES)
        for one in laid().methodology.key_sessions.templates
        if one.id in ("bike_threshold_12min", "bike_threshold_8min")
    ]
    assert sum(one.load for one in rides) > 150.0

    answer = build_week(given)

    assert answer == build_week(replace(given, doubles=()))
    assert isinstance(answer, BuiltWeek)
    assert not answer.above_target
    assert double_days(answer.week.sessions, phase_of(given)) == {}


def test_doubles_wished_on_a_file_without_the_block_change_nothing() -> None:
    given = week_of_doubles(methodology=without_double_days(shown_norwegian()))

    assert build_week(given) == build_week(replace(given, doubles=()))


def test_the_triathletes_week_holds_her_two_double_days() -> None:
    given = week_of_doubles(
        TRIATHLETE,
        sports=EVERY,
        limits=Limits(max_sessions_per_day=2, weekly_minutes_max=720),
        target=600.0,
    )

    week = built(build_week(given), given)

    found = double_days(week.week.sessions, phase_of(given))
    assert {day: (one.sport, two.sport) for day, (one, two) in found.items()} == {
        TUESDAY: ("bike", "swim"),
        THURSDAY: ("run", "swim"),
    }
    # The single sessions keep each sport within its most, a double day counted once
    # for each sport it holds: the bike 3, the run 2, the swim 2.
    by_sport = Counter(one.sport for one in week.week.sessions if one.key and one.day not in found)
    assert by_sport["bike"] + 1 <= 3
    assert by_sport["run"] + 1 <= 2
    assert by_sport["swim"] + 1 <= 2


# --- R4: never by itself ------------------------------------------------------------------


def test_on_a_file_with_the_block_the_search_puts_no_two_key_sessions_on_a_day() -> None:
    # The two threshold rides, no day wished. Hardest first, each to the earliest place
    # that stands: the 12-minute repeats (the heavier) on Tuesday at 06:00; the
    # 8-minute repeats would stand on Tuesday at 17:30 by every rule the search judges,
    # the two being a double day W-SPACING makes room for (shown below), but the
    # search keeps a day to one key session, so they go on Thursday at 06:00, 48 hours
    # after Tuesday's start.
    rides = tuple(
        key_session(one, 0, day=MONDAY, start=time(0, 0), snapshot=PACES)
        for one in laid().methodology.key_sessions.templates
        if one.id in ("bike_threshold_12min", "bike_threshold_8min")
    )
    given = week_of_doubles(doubles=())
    context = context_of(given)

    placed = place_keys(rides, week=WEEK, phase="build", context=context, preferences=WISHES)

    assert placed is not None
    assert [(one.day, one.start, one.template_id) for one in placed] == [
        (TUESDAY, time(6, 0), "bike_threshold_12min"),
        (THURSDAY, time(6, 0), "bike_threshold_8min"),
    ]
    by_hand = PlannedWeek(
        WEEK,
        "build",
        (
            replace(rides[1], day=TUESDAY, start=time(6, 0)),
            replace(rides[0], day=TUESDAY, start=time(17, 30)),
        ),
    )
    assert not [one for one in validate_week(by_hand, context) if one.invariant in JUDGED]


def test_a_built_week_with_no_day_wished_holds_one_key_session_a_day() -> None:
    given = week_of_doubles(doubles=())
    week = built(build_week(given), given)

    by_day = Counter(one.day for one in week.week.sessions if one.key)
    assert max(by_day.values()) == 1


# --- R5: left out --------------------------------------------------------------------------


def test_the_wished_days_that_are_not_double_days_are_left_out() -> None:
    given = week_of_doubles()
    week = built(build_week(given), given)
    phase = phase_of(given)

    assert left_out(("tue", "thu"), week.week.sessions, phase) == ()
    assert left_out(("mon", "tue", "sat"), week.week.sessions, phase) == ("mon", "sat")
    # On a phase without the block no day is a double day.
    without = without_double_days(shown_norwegian()).phase("build")
    assert left_out(("tue", "thu"), week.week.sessions, without) == ("tue", "thu")


def test_the_sentence_of_a_double_day_left_out() -> None:
    assert LEFT_OUT == (
        "This double threshold day was left out: the week had no room for two threshold"
        " sessions on that day, so it holds single sessions instead."
    )


def test_every_day_holds_one_key_session_but_a_double_day() -> None:
    given = week_of_doubles()
    week = built(build_week(given), given)

    by_day = Counter(one.day for one in week.week.sessions if one.key)
    assert {day for day, count in by_day.items() if count > 1} == {TUESDAY, THURSDAY}
