"""The week builder's easy sessions across sports (step 9 of stage 3): the walk of the
states of the easy training, whole weeks of several sports, and the sentences by sport.

The shipped Polarized file's build phase and the thresholds of `PACES` (an FTP of
250 W, an LTHR of 160 bpm, a threshold pace of 270 s/km and a CSS of 100 s/100 m)
unless a test says otherwise; its fill templates and their bounds are listed in
`test_fill_sports.py`. Each sport's share of the week is 0.50, 0.30 and 0.20
(`SHARES`). Every expected value is worked out by hand beside it, in minutes
unless it says otherwise.
"""

from datetime import date, time

import pytest

from app.athlete.availability import Limits, Window
from app.athlete.preferences import Preferences
from app.methodology.schema import FillTemplate, Sport
from app.planner.fill import Slot, fill_sessions
from app.planner.model import REASONS, REASONS_BY_SPORT, PlannedSession, Reason, reason_sentence
from app.planner.week import (
    LIMITED_BY,
    BuiltWeek,
    LimitedBy,
    _Easy,
    build_week,
    limited_by_sentence,
)
from tests.planner.templates import template_of
from tests.planner.week_inputs import built, context_of, inputs, polarized, window
from tests.validation.weeks import (
    FRIDAY,
    PACES,
    SATURDAY,
    SUNDAY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
    key_ride,
)

MINUTE = 60
EVERY: tuple[Sport, ...] = ("bike", "run", "swim")
FAR_ABOVE = 100_000.0

# Monday to rest; Tuesday to Friday 06:00 to 07:30, Saturday 08:00 to 12:00 and
# Sunday 08:00 to 11:00, each for any sport; the long ride on Saturday, no long
# run's day, easy rides outdoors.
THREE_SPORT_WINDOWS: dict[date, list[Window]] = {
    TUESDAY: [window(time(6, 0), time(7, 30))],
    WEDNESDAY: [window(time(6, 0), time(7, 30))],
    THURSDAY: [window(time(6, 0), time(7, 30))],
    FRIDAY: [window(time(6, 0), time(7, 30))],
    SATURDAY: [window(time(8, 0), time(12, 0))],
    SUNDAY: [window(time(8, 0), time(11, 0))],
}
THREE_SPORT_WISHES = Preferences(long_ride_day="sat", rest_day="mon", easy_rides="outdoor")


def fill_template(template_id: str) -> FillTemplate:
    (found,) = [
        one for one in polarized().phase("build").fill_sessions.templates if one.id == template_id
    ]
    return found


def minutes(*amounts: int) -> tuple[int, ...]:
    return tuple(one * MINUTE for one in amounts)


Line = tuple[str, time, str, str, int | None, int, str]


def lines(answer: BuiltWeek) -> list[Line]:
    """Each session as (weekday, start, sport, template, level, minutes, reason)."""
    return [
        (
            one.day.strftime("%a"),
            one.start,
            one.sport,
            template_of(one),
            one.level,
            one.seconds // MINUTE,
            one.reason,
        )
        for one in answer.week.sessions
    ]


# --- the walk ----------------------------------------------------------------------------


def walk_of(keys: tuple[PlannedSession, ...]) -> _Easy:
    """The easy training of the bike and the swim over two slots made by hand: a ride
    outdoors on Wednesday from 60 to 70 min, a swim on Thursday from 30 to 40."""
    given = inputs(snapshot=PACES, sports=("bike", "swim"))
    ride = Slot(
        day=WEDNESDAY,
        window=window(time(6, 0), time(7, 10)),
        template=fill_template("bike_endurance_outdoor"),
        least=60 * MINUTE,
        most=70 * MINUTE,
    )
    swim = Slot(
        day=THURSDAY,
        window=window(time(18, 0), time(18, 40)),
        template=fill_template("swim_endurance_pool"),
        least=30 * MINUTE,
        most=40 * MINUTE,
    )
    return _Easy(
        inputs=given,
        phase_name="build",
        context=context_of(given),
        keys=keys,
        slots={"bike": (ride,), "swim": (swim,)},
        target=None,
        judge_ramp=True,
        long_shares={"bike": 0.40, "swim": None},
    )


def walked(easy: _Easy) -> list[tuple[int, ...]]:
    states: list[tuple[int, ...]] = [(0, 0)]
    while (following := easy.after(states[-1])) is not None:
        states.append(following)
    return [tuple(one // MINUTE for one in state) for state in states]


def test_the_walk_moves_the_sport_furthest_behind_its_share() -> None:
    # The ride's amounts: 60, 65, 70 (one slot of 60 to 70; one ride is too few
    # for W-LONG). The swim's: 30, 35, 40.
    #
    # (0, 0): both 0, a tie: the bike, to 60. (60, 0): the bike 3,600 / 0.5 =
    # 7,200, the swim 0: the swim, to 30. (60, 30): 7,200 against 1,800 / 0.2 =
    # 9,000: the bike, to 65; 3,900 / 0.5 = 7,800, still under: to 70. (70, 30):
    # the bike has no next amount: the swim, to 35, to 40. The end.
    assert walked(walk_of(())) == [
        (0, 0),
        (60, 0),
        (60, 30),
        (65, 30),
        (70, 30),
        (70, 35),
        (70, 40),
    ]


def test_the_walk_counts_the_key_sessions_in_their_sport() -> None:
    # A key ride of one hour: the bike starts at 3,600 / 0.5 = 7,200, the swim at
    # 0: the swim, to 30 (9,000). The bike, to 60: 7,200 / 0.5 = 14,400. The swim,
    # to 35 (10,500) and 40 (12,000), then has no next: the bike, to 65, to 70.
    assert walked(walk_of((key_ride(TUESDAY),))) == [
        (0, 0),
        (0, 30),
        (60, 30),
        (60, 35),
        (60, 40),
        (65, 40),
        (70, 40),
    ]


def test_the_search_goes_down_and_up_the_walk_by_its_totals() -> None:
    easy = walk_of(())
    # The totals of the walk: 0, 60, 90, 95, 100, 105, 110.

    assert list(easy.down(95 * MINUTE)) == [
        minutes(65, 30),
        minutes(60, 30),
        minutes(60, 0),
        minutes(0, 0),
    ]
    assert list(easy.up(100 * MINUTE)) == [minutes(70, 30), minutes(70, 35), minutes(70, 40)]
    # 80 min is no state's total.
    assert easy.at(95 * MINUTE) == minutes(65, 30)
    assert easy.at(80 * MINUTE) is None
    assert easy.after(minutes(70, 40)) is None


def test_a_state_makes_each_sports_easy_sessions_and_never_a_long_swim() -> None:
    easy = walk_of(())

    sessions = easy.sessions(minutes(65, 30))

    assert [(one.sport, one.seconds // MINUTE, one.reason) for one in sessions] == [
        ("bike", 65, "fill"),
        ("swim", 30, "fill"),
    ]


# --- whole weeks -------------------------------------------------------------------------


def test_a_week_of_three_sports_fills_every_slot_when_nothing_holds_it_back() -> None:
    given = inputs(
        windows=THREE_SPORT_WINDOWS,
        preferences=THREE_SPORT_WISHES,
        snapshot=PACES,
        sports=EVERY,
        target=FAR_ABOVE,
        levels={},
    )

    answer = built(build_week(given), given)

    # The key sessions: two at most, the cycle of every sport from its start (no
    # week before), at their first levels: the short ride, 20 + 4 x (4 + 3) + 15 =
    # 63 min, and the short run, 15 + 4 x (4 + 3) + 10 = 53 min. Hardest first by
    # load, the ride, to the first place that stands with Monday (rest) and
    # Saturday (long ride) left free: Tuesday 06:00. The run: Wednesday is 24 h
    # after the ride, under the 48 h between key sessions, and a second hard day
    # in a row; Thursday 06:00 is 48 h after.
    #
    # The slots, as in `test_fill_sports`: the long ride Saturday (60 to 240), the
    # long run Wednesday (30 to 90, Sunday being the day after the long ride), the
    # swim Friday then Sunday (30 to 75 each).
    #
    # The target is far above and there is no most of weekly hours: the top is
    # what the slots hold, 240 + 90 + 75 + 75 = 480. The walk ends with every
    # slot at its most (a ride and a run each with one key session: too few
    # sessions for W-LONG to check), whose total is 480: the first state tried,
    # and it passes. Each sport has one easy session, or the swim, which is never
    # long: all fill.
    #
    # The week of one key session is nearer no target: with 16 high minutes of
    # the short ride alone its high share stays near the least of 3 %, against
    # 32 / 596 = 5.4 % here, the target being 7 %.
    assert lines(answer) == [
        ("Tue", time(6, 0), "bike", "bike_short_intervals", 0, 63, "key"),
        ("Wed", time(6, 0), "run", "run_endurance_outdoor", None, 90, "fill"),
        ("Thu", time(6, 0), "run", "run_short_intervals", 0, 53, "key"),
        ("Fri", time(6, 0), "swim", "swim_endurance_pool", None, 75, "fill"),
        ("Sat", time(8, 0), "bike", "bike_endurance_outdoor", None, 240, "fill"),
        ("Sun", time(8, 0), "swim", "swim_endurance_pool", None, 75, "fill"),
    ]
    # No state follows the last.
    assert answer.limited_by == "windows"
    assert not answer.above_target


def test_a_week_of_several_sports_stopped_by_the_weekly_hours_says_so() -> None:
    # The same week with at most 7 h. The key sessions take 63 + 53 = 116 min,
    # so the top is 420 - 116 = 304; the state after the one planned has a total
    # above 304, so the week with it is over the 420 minutes.
    given = inputs(
        windows=THREE_SPORT_WINDOWS,
        preferences=THREE_SPORT_WISHES,
        snapshot=PACES,
        sports=EVERY,
        target=FAR_ABOVE,
        levels={},
        limits=Limits(max_sessions_per_day=2, weekly_minutes_max=420),
    )

    answer = built(build_week(given), given)

    assert answer.limited_by == "hours"
    assert sum(one.seconds for one in answer.week.sessions) <= 420 * MINUTE
    assert {one.sport for one in answer.week.sessions} == set(EVERY)
    assert limited_by_sentence(answer.limited_by, EVERY) == (
        "More easy training would take the week over your weekly hours."
    )


def test_a_week_of_the_run_alone_has_runs_only_and_its_long_run_in_the_largest_window() -> None:
    # The usual week: Friday to rest; no long run's day.
    given = inputs(snapshot=PACES, sports=("run",), target=FAR_ABOVE, levels={})

    answer = built(build_week(given), given)

    sessions = answer.week.sessions
    assert {one.sport for one in sessions} == {"run"}
    assert [one.template_id for one in sessions if one.key] == ["run_short_intervals"]
    # The largest window is Saturday's 5 h: a run outdoors there lasts up to 150.
    longs = [one for one in sessions if one.reason == "long"]
    assert [(one.day, one.template_id) for one in longs] == [(SATURDAY, "run_endurance_outdoor")]
    assert all(one.reason == "fill" for one in sessions if not one.key and one not in longs)


def test_a_week_of_the_swim_alone_has_swims_only_and_none_long() -> None:
    given = inputs(snapshot=PACES, sports=("swim",), target=FAR_ABOVE, levels={})

    answer = built(build_week(given), given)

    sessions = answer.week.sessions
    assert {one.sport for one in sessions} == {"swim"}
    assert [one.template_id for one in sessions if one.key] == ["swim_short_intervals"]
    easy = [one for one in sessions if not one.key]
    assert easy
    assert {(one.template_id, one.reason) for one in easy} == {("swim_endurance_pool", "fill")}


def test_when_one_sport_has_no_window_the_others_still_fill() -> None:
    # No window allows the run.
    no_run = {
        day: [window(one.start, one.end, "bike", "swim") for one in of_day]
        for day, of_day in THREE_SPORT_WINDOWS.items()
    }
    given = inputs(
        windows=no_run,
        preferences=THREE_SPORT_WISHES,
        snapshot=PACES,
        sports=EVERY,
        target=FAR_ABOVE,
        levels={},
    )

    answer = built(build_week(given), given)

    easy = {one.sport for one in answer.week.sessions if not one.key}
    assert "run" not in {one.sport for one in answer.week.sessions}
    assert easy == {"bike", "swim"}


def test_the_bike_alone_still_plans_the_usual_week() -> None:
    # The same week as with no sports named: the default.
    assert build_week(inputs(sports=("bike",))) == build_week(inputs())


def test_fill_sessions_makes_no_long_session_when_told_it_cannot() -> None:
    template = fill_template("swim_endurance_pool")
    slots = [
        Slot(WEDNESDAY, window(time(6, 0), time(7, 0)), template, 30 * MINUTE, 60 * MINUTE),
        Slot(FRIDAY, window(time(6, 0), time(7, 0)), template, 30 * MINUTE, 60 * MINUTE),
    ]

    swims = fill_sessions(slots, minutes(60, 30), PACES, can_be_long=False)
    rides_by_default = fill_sessions(slots, minutes(60, 30), PACES)

    assert [one.reason for one in swims] == ["fill", "fill"]
    assert [one.reason for one in rides_by_default] == ["long", "fill"]


# --- sentences ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("reason", "sport", "sentence"),
    [
        ("key", "bike", "One of the week's key sessions."),
        ("key", "run", "One of the week's key sessions."),
        ("key", "swim", "One of the week's key sessions."),
        ("long", "bike", "The week's long ride."),
        ("long", "run", "The week's long run."),
        ("long", "swim", "The week's long swim."),
        ("fill", "bike", "Easy riding that brings the week to its load."),
        ("fill", "run", "Easy running that brings the week to its load."),
        ("fill", "swim", "Easy swimming that brings the week to its load."),
    ],
)
def test_every_reason_has_its_sentence_by_sport(
    reason: Reason, sport: Sport, sentence: str
) -> None:
    assert reason_sentence(reason, sport) == sentence


def test_the_bikes_reasons_are_reasons_itself() -> None:
    assert REASONS_BY_SPORT["bike"] is REASONS
    assert REASONS == {
        "key": "One of the week's key sessions.",
        "long": "The week's long ride.",
        "fill": "Easy riding that brings the week to its load.",
    }


@pytest.mark.parametrize(
    ("case", "sports", "sentence"),
    [
        ("target", ("bike",), "More easy riding would take the week over its target load."),
        ("hours", ("bike",), "More easy riding would take the week over your weekly hours."),
        ("windows", ("bike",), "No more easy riding fits in your availability windows."),
        (
            "distribution",
            ("bike",),
            "More easy riding would break the methodology's shares of time in each zone.",
        ),
        (
            "ramp",
            ("bike",),
            "More easy riding would raise fitness faster than the methodology allows.",
        ),
        ("target", ("run",), "More easy running would take the week over its target load."),
        ("hours", ("run",), "More easy running would take the week over your weekly hours."),
        ("windows", ("run",), "No more easy running fits in your availability windows."),
        (
            "distribution",
            ("run",),
            "More easy running would break the methodology's shares of time in each zone.",
        ),
        (
            "ramp",
            ("run",),
            "More easy running would raise fitness faster than the methodology allows.",
        ),
        ("target", ("swim",), "More easy swimming would take the week over its target load."),
        ("hours", ("swim",), "More easy swimming would take the week over your weekly hours."),
        ("windows", ("swim",), "No more easy swimming fits in your availability windows."),
        (
            "distribution",
            ("swim",),
            "More easy swimming would break the methodology's shares of time in each zone.",
        ),
        (
            "ramp",
            ("swim",),
            "More easy swimming would raise fitness faster than the methodology allows.",
        ),
        ("target", EVERY, "More easy training would take the week over its target load."),
        (
            "hours",
            ("bike", "run"),
            "More easy training would take the week over your weekly hours.",
        ),
        ("windows", ("run", "swim"), "No more easy training fits in your availability windows."),
        (
            "distribution",
            ("bike", "swim"),
            "More easy training would break the methodology's shares of time in each zone.",
        ),
        (
            "ramp",
            EVERY,
            "More easy training would raise fitness faster than the methodology allows.",
        ),
    ],
)
def test_every_limit_has_its_sentence_by_sports(
    case: LimitedBy, sports: tuple[Sport, ...], sentence: str
) -> None:
    assert limited_by_sentence(case, sports) == sentence


def test_the_bike_alones_limits_are_limited_by_itself() -> None:
    for case, sentence in LIMITED_BY.items():
        assert limited_by_sentence(case, ("bike",)) == sentence


def test_a_limit_of_no_sport_is_refused() -> None:
    with pytest.raises(ValueError, match="one sport or more"):
        limited_by_sentence("target", ())
