"""The benchmark ride in a recovery week (spec 10.8; step B4, part 1): the rules of
`app.planner.benchmarks` and what the week builder makes of `WeekInputs.benchmark`,
worked out by hand.

The athlete approved on 2026-12-30: while a benchmark series runs, every recovery week
holds the benchmark ride by itself, in place of that much easy riding (pick 1); on the
latest day that fits, with no key session the day before (pick 2); a week with no day
for it is built without it, and one fixed sentence says so (pick 3); the easy rides'
least is not applied to it (pick 4). The checker ruled: the ride never costs a key
session (A), it is its day's only session (B), no key session stands the day before,
the week before's last day included (C), and it is never called long (D).

The ride is the shipped one (`app/methodology/benchmarks/benchmark_ride.yaml`), read
through the loader: 75 minutes on the trainer, 10 at 50% to 60% of the series' FTP, 60
at 70% and 5 at 45% to 55%.

The weeks are the usual week of `tests.planner.week_inputs` (Monday 23 to Sunday 29
November 2026, an FTP of 250 W, the shipped Polarized file's build phase, the bike
alone, Friday to rest, the long ride on Saturday), as a recovery week. Every number is
made up. What a week holds beside the ride, the easy rides' lengths above all, is the
builder's own (`allocate`, which has tests of its own); a test here pins a whole week
only to show the ride in its place.
"""

from dataclasses import replace
from datetime import date, time, timedelta
from typing import Any

import pytest

from app.athlete.availability import Window
from app.athlete.preferences import Preferences
from app.athlete.week import week_of
from app.methodology.benchmark_rides import shipped
from app.methodology.threshold_tests import load_threshold_tests
from app.planner import benchmarks
from app.planner.model import EventDay, MarkerGoalRead, PlannedSession, PlannedStep
from app.planner.week import BuiltWeek, Refusal, WeekInputs, build_week
from tests.planner.week_inputs import (
    LONG,
    OUTDOORS,
    SHORT,
    USUAL,
    USUAL_WISHES,
    built,
    described,
    inputs,
    key_at,
    key_load,
    window,
)
from tests.validation.weeks import (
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

RIDE = shipped().ride
RIDE_ID = "benchmark_ride"
# The ride lasts 75 minutes: 10 + 60 + 5.
RIDE_SECONDS = 75 * 60
# The series runs on the athlete's own FTP unless a test says otherwise.
ASKED: benchmarks.Asked = (RIDE, 250)


def asked(benchmark: benchmarks.Asked | None = ASKED, **given: Any) -> WeekInputs:
    """The usual week as a recovery week, asked for the benchmark ride."""
    base = inputs(**given)
    return replace(base, week=replace(base.week, kind="recovery"), benchmark=benchmark)


def without(given: WeekInputs) -> WeekInputs:
    return replace(given, benchmark=None)


def week_of_answer(given: WeekInputs) -> BuiltWeek:
    """The week built, which the validator finds nothing in: nothing is excused for the
    ride."""
    return built(build_week(given), given)


def the_ride(answer: BuiltWeek) -> PlannedSession:
    [ride] = benchmarks.rides(answer.week.sessions)
    return ride


def keys_of(answer: BuiltWeek) -> list[tuple[date, str | None]]:
    return [(one.day, one.template_id) for one in answer.week.sessions if one.key]


# --- in which weeks the ride is wished -----------------------------------------------------


def wished(**given: Any) -> benchmarks.Asked | None:
    """`wished` for a recovery week of the build phase of a plan for the bike, the run and
    the swim, with no event and no goal, unless told otherwise."""
    usual: dict[str, Any] = {
        "kind": "recovery",
        "phase": "build",
        "week": WEEK,
        "sports": ("bike", "run", "swim"),
        "events": (),
        "goal": None,
    }
    benchmark = given.pop("benchmark", ASKED)
    return benchmarks.wished(benchmark, **{**usual, **given})


def test_a_recovery_week_wishes_the_ride_while_a_series_runs() -> None:
    assert wished() == ASKED
    assert wished(phase="base") == ASKED
    assert wished(phase="peak") == ASKED


def test_no_week_wishes_it_with_no_series_running() -> None:
    assert wished(benchmark=None) is None


@pytest.mark.parametrize("kind", ["build", "taper"])
def test_a_week_that_is_no_recovery_week_wishes_none(kind: str) -> None:
    assert wished(kind=kind) is None


def test_a_week_of_the_taper_phase_wishes_none_whatever_its_kind() -> None:
    # On a file whose taper keeps the step cycle the outline calls a week of the taper
    # phase `recovery` or `build` by the cycle, never `taper`: the phase is asked too.
    assert wished(kind="recovery", phase="taper") is None


def test_a_plan_without_the_bike_wishes_none() -> None:
    assert wished(sports=("run", "swim")) is None
    assert wished(sports=("bike",)) == ASKED


@pytest.mark.parametrize("priority", ["A", "B", "C"])
def test_a_week_that_holds_an_events_day_wishes_none(priority: str) -> None:
    on_sunday = (EventDay(day=SUNDAY, priority=priority),)  # type: ignore[arg-type]
    on_monday = (EventDay(day=MONDAY, priority=priority),)  # type: ignore[arg-type]

    assert wished(events=on_sunday) is None
    assert wished(events=on_monday) is None


def test_an_event_of_another_week_takes_no_wish_away() -> None:
    # The Monday after the week, a C event and a B event with its lighter days in the
    # week: the week wishes the ride, and which days may hold it is the builder's.
    after = SUNDAY + timedelta(days=1)

    assert wished(events=(EventDay(day=after, priority="C"),)) == ASKED
    assert wished(events=(EventDay(day=after, priority="B", light_days=3),)) == ASKED
    # Two weeks before, an A event: the week does not come after it.
    earlier = (EventDay(day=MONDAY - timedelta(days=8), priority="A"),)
    assert wished(events=earlier) == ASKED


def test_the_week_after_an_a_event_wishes_none() -> None:
    # An A event on the Sunday before the week, and on the Monday before it.
    for days in (1, 7):
        before = (EventDay(day=MONDAY - timedelta(days=days), priority="A"),)
        assert wished(events=before) is None
    # A B event there is no A event.
    assert wished(events=(EventDay(day=MONDAY - timedelta(days=1), priority="B"),)) == ASKED


def test_a_marker_goals_test_week_wishes_none() -> None:
    in_the_week = MarkerGoalRead("ftp", "bike", SATURDAY, 8)
    a_week_later = MarkerGoalRead("ftp", "bike", SATURDAY + timedelta(days=7), 8)
    of_the_run = MarkerGoalRead("threshold_pace", "run", MONDAY, 6)

    assert wished(goal=in_the_week) is None
    # Whatever its marker: the week is the test's.
    assert wished(goal=of_the_run) is None
    # A week of the block that is not the test week wishes the ride.
    assert wished(goal=a_week_later) == ASKED


# --- which days are tried ------------------------------------------------------------------


def tried(**given: Any) -> list[tuple[date, time]]:
    """`days_tried` for the ride in the usual week, Friday to rest, unless told otherwise."""
    usual: dict[str, Any] = {
        "week": WEEK,
        "planned_days": 7,
        "rest_day": "fri",
        "windows": USUAL,
        "kept_days": (),
        "brick_days": (),
        "event_days": (),
        "light_days": (),
    }
    return list(benchmarks.days_tried(RIDE_SECONDS, **{**usual, **given}))


def test_the_days_are_tried_from_the_latest_each_from_its_windows_start() -> None:
    # Every window of the usual week holds the ride's 75 minutes; Friday has none.
    assert tried() == [
        (SUNDAY, time(8, 0)),
        (SATURDAY, time(8, 0)),
        (THURSDAY, time(6, 0)),
        (WEDNESDAY, time(18, 0)),
        (TUESDAY, time(6, 0)),
        (MONDAY, time(18, 0)),
    ]


def test_the_rest_day_is_not_tried_though_it_has_a_window() -> None:
    windows = {**USUAL, FRIDAY: [window(time(6, 0), time(8, 0))]}

    assert FRIDAY not in [day for day, _ in tried(windows=windows)]
    assert (FRIDAY, time(6, 0)) in tried(windows=windows, rest_day=None)


def test_a_day_not_planned_is_not_tried() -> None:
    # An event's week of six days: Sunday is not among them.
    assert [day for day, _ in tried(planned_days=6)] == [
        SATURDAY,
        THURSDAY,
        WEDNESDAY,
        TUESDAY,
        MONDAY,
    ]
    assert tried(planned_days=0) == []


def test_a_window_holds_the_ride_from_its_own_length_on() -> None:
    exactly = {SUNDAY: [window(time(8, 0), time(9, 15))]}
    a_minute_short = {SUNDAY: [window(time(8, 0), time(9, 14))]}

    assert tried(windows=exactly) == [(SUNDAY, time(8, 0))]
    assert tried(windows=a_minute_short) == []


def test_a_window_that_does_not_take_the_bike_does_not_hold_it() -> None:
    not_the_bike = {SUNDAY: [window(time(8, 0), time(11, 0), "run", "swim")]}
    the_bike_too = {SUNDAY: [window(time(8, 0), time(11, 0), "swim", "bike")]}

    assert tried(windows=not_the_bike) == []
    assert tried(windows=the_bike_too) == [(SUNDAY, time(8, 0))]


def test_of_two_windows_that_hold_it_the_earlier_gives_the_start() -> None:
    # 07:00 to 08:00 is too short; 16:00 and 09:00 both hold the ride.
    windows = {
        SUNDAY: [
            window(time(7, 0), time(8, 0)),
            window(time(16, 0), time(18, 0)),
            window(time(9, 0), time(11, 0)),
        ]
    }

    assert tried(windows=windows) == [(SUNDAY, time(9, 0))]


@pytest.mark.parametrize("taken", ["kept_days", "brick_days", "event_days", "light_days"])
def test_a_day_that_holds_something_else_is_not_tried(taken: str) -> None:
    # A kept session's day, the day of a brick asked, an event's day and a lighter day
    # before a B event.
    days = [day for day, _ in tried(**{taken: {SUNDAY, THURSDAY}})]

    assert days == [SATURDAY, WEDNESDAY, TUESDAY, MONDAY]


def test_a_day_whose_eve_already_holds_a_key_session_is_not_tried() -> None:
    # A key session known before anything is placed, kept on Saturday or the week
    # before's on its Sunday: the day after it cannot hold the ride.
    before_the_week = MONDAY - timedelta(days=1)
    days = [day for day, _ in tried(key_days={SATURDAY, before_the_week})]

    assert days == [SATURDAY, THURSDAY, WEDNESDAY, TUESDAY]
    assert benchmarks.eve_of(MONDAY) == before_the_week


# --- whether a week holds it ---------------------------------------------------------------


def ride_on(day: date, start: time = time(8, 0)) -> PlannedSession:
    return benchmarks.ride_of(ASKED, PACES, day=day, start=start)


def test_a_week_holds_the_ride_with_no_key_session_on_its_day_or_the_day_before() -> None:
    ride = ride_on(SATURDAY)
    two_days_before = key_at(SHORT, 1, THURSDAY, time(6, 0))
    the_day_after = key_at(LONG, 0, SUNDAY, time(8, 0))

    assert benchmarks.held([ride])
    assert benchmarks.held([two_days_before, ride, the_day_after])


def test_a_week_without_the_ride_or_with_two_does_not_hold_it() -> None:
    key = key_at(SHORT, 1, TUESDAY, time(6, 0))

    assert not benchmarks.held([])
    assert not benchmarks.held([key])
    assert not benchmarks.held([ride_on(THURSDAY, time(6, 0)), ride_on(SUNDAY)])


def test_a_key_session_the_day_before_or_on_its_day_is_not_holding_it() -> None:
    ride = ride_on(SATURDAY)

    assert not benchmarks.held([key_at(SHORT, 1, FRIDAY, time(18, 0)), ride])
    assert not benchmarks.held([ride, key_at(SHORT, 1, SATURDAY, time(16, 0))])


def test_the_week_befores_last_day_is_the_day_before_a_ride_on_monday() -> None:
    ride = ride_on(MONDAY, time(18, 0))
    on_its_sunday = key_at(SHORT, 1, MONDAY - timedelta(days=1), time(8, 0))
    on_its_saturday = key_at(SHORT, 1, MONDAY - timedelta(days=2), time(8, 0))

    assert not benchmarks.held([ride], [on_its_sunday])
    assert benchmarks.held([ride], [on_its_saturday])
    # A ride later in the week reads nothing of the week before.
    assert benchmarks.held([ride_on(TUESDAY, time(6, 0))], [on_its_sunday])


def test_a_week_that_wished_the_ride_and_has_none_left_it_out() -> None:
    key = key_at(SHORT, 1, TUESDAY, time(6, 0))

    assert benchmarks.left_out(ASKED, [key])
    assert benchmarks.left_out(ASKED, [])
    assert not benchmarks.left_out(ASKED, [key, ride_on(SUNDAY)])
    # A week that wished none left nothing out.
    assert not benchmarks.left_out(None, [key])


def test_the_sentence_of_a_ride_left_out_is_fixed_and_holds_no_number() -> None:
    assert benchmarks.LEFT_OUT == (
        "This recovery week has no room for the benchmark ride, so it is planned without it."
    )
    assert not any(character.isdigit() for character in benchmarks.LEFT_OUT)


# --- the ride ------------------------------------------------------------------------------


def test_the_ride_is_made_on_the_series_ftp_and_the_weeks_other_thresholds() -> None:
    ride = benchmarks.ride_of((RIDE, 200), PACES, day=SUNDAY, start=time(8, 0))

    assert PACES.ftp == 250.0
    # 50% to 60%, 70% and 45% to 55% of 200 W.
    assert ride.steps == (
        PlannedStep("warmup", 600, "ftp", (0.50, 0.60), None, (100, 120)),
        PlannedStep("work", 3_600, "ftp", (0.70, 0.70), None, (140, 140)),
        PlannedStep("cooldown", 300, "ftp", (0.45, 0.55), None, (90, 110)),
    )
    assert ride.snapshot == replace(PACES, ftp=200.0)
    assert (ride.template_id, ride.seconds) == (RIDE_ID, RIDE_SECONDS)
    assert (ride.key, ride.reason, ride.environment, ride.sport) == (
        False,
        "fill",
        "trainer",
        "bike",
    )


# --- what a week and a plan cannot be asked for --------------------------------------------


def test_a_week_is_asked_for_no_benchmark_by_default() -> None:
    assert inputs().benchmark is None
    assert WeekInputs.__dataclass_fields__["benchmark"].default is None


@pytest.mark.parametrize(
    "benchmark",
    [RIDE, (RIDE,), (RIDE, 250, 250), [RIDE, 250], "benchmark_ride"],
    ids=["the ride alone", "one", "three", "a list", "text"],
)
def test_a_benchmark_that_is_no_ride_and_ftp_is_refused(benchmark: Any) -> None:
    with pytest.raises(ValueError, match="a ride and the FTP of its series"):
        asked(benchmark)


def test_a_benchmark_no_session_could_be_known_by_is_refused() -> None:
    another = RIDE.model_copy(update={"id": "made_up_benchmark"})

    with pytest.raises(ValueError, match="a shipped one"):
        asked((another, 250))
    with pytest.raises(ValueError, match="a shipped one"):
        asked(("benchmark_ride", 250))  # type: ignore[arg-type]


@pytest.mark.parametrize("ftp", [0, -1, 250.0, True, None, "250"])
def test_an_ftp_that_is_no_whole_number_of_watts_is_refused(ftp: Any) -> None:
    with pytest.raises(ValueError, match="whole number of watts above zero"):
        asked((RIDE, ftp))


def test_a_benchmark_is_refused_without_the_bike() -> None:
    with pytest.raises(ValueError, match="only with the bike among the sports planned"):
        asked(sports=("run", "swim"), snapshot=PACES)

    assert asked(sports=("bike", "run"), snapshot=PACES).benchmark == ASKED


def test_a_week_is_asked_for_the_ride_or_for_a_test_never_both() -> None:
    test = load_threshold_tests().by_marker["ftp"]
    given = asked()

    with pytest.raises(ValueError, match="the benchmark ride or for a test, never both"):
        replace(given, test=test)
    assert replace(without(given), test=test).test == test


# --- the week built around the ride --------------------------------------------------------


def test_the_usual_week_holds_the_ride_alone_on_its_latest_day() -> None:
    given = asked(target=480.0)
    plain = week_of_answer(without(given))
    answer = week_of_answer(given)

    # Without the ride: two key sessions, the long ride on Saturday and an easy ride on
    # Sunday.
    assert described(plain.week) == [
        (MONDAY, time(18, 0), SHORT, 1, 70, "key"),
        (TUESDAY, time(6, 0), OUTDOORS, None, 105, "fill"),
        (WEDNESDAY, time(18, 0), LONG, 0, 65, "key"),
        (SATURDAY, time(8, 0), OUTDOORS, None, 230, "long"),
        (SUNDAY, time(8, 0), OUTDOORS, None, 110, "fill"),
    ]
    # With it: the ride on Sunday, the week's last day, from its window's start, in
    # place of Sunday's easy ride; the same two key sessions on their days; the long
    # ride on Saturday as it was.
    assert described(answer.week) == [
        (MONDAY, time(18, 0), SHORT, 1, 70, "key"),
        (TUESDAY, time(6, 0), OUTDOORS, None, 70, "fill"),
        (WEDNESDAY, time(18, 0), LONG, 0, 65, "key"),
        (THURSDAY, time(6, 0), OUTDOORS, None, 65, "fill"),
        (SATURDAY, time(8, 0), OUTDOORS, None, 230, "long"),
        (SUNDAY, time(8, 0), RIDE_ID, None, 75, "fill"),
    ]
    ride = the_ride(answer)
    assert ride == benchmarks.ride_of(ASKED, given.snapshot, day=SUNDAY, start=time(8, 0))
    assert (ride.key, ride.environment) == (False, "trainer")
    assert [one for one in answer.week.sessions if one.day == SUNDAY] == [ride]
    assert benchmarks.held(answer.week.sessions)
    assert not benchmarks.left_out(ASKED, answer.week.sessions)
    assert not answer.above_target
    assert answer.load <= 480.0
    assert keys_of(answer) == keys_of(plain)


def test_the_rides_load_is_the_weeks_in_place_of_easy_riding() -> None:
    # A target of 140: the key session's 82.3 and 57.2 more. Without the ride that is
    # 80 minutes of easy riding on Saturday; with it, the ride on Sunday and no easy
    # ride at all.
    given = asked(target=140.0)
    plain = week_of_answer(without(given))
    answer = week_of_answer(given)
    ride = the_ride(answer)

    assert described(plain.week) == [
        (MONDAY, time(18, 0), SHORT, 1, 70, "key"),
        (SATURDAY, time(8, 0), OUTDOORS, None, 80, "fill"),
    ]
    assert described(answer.week) == [
        (MONDAY, time(18, 0), SHORT, 1, 70, "key"),
        (SUNDAY, time(8, 0), RIDE_ID, None, 75, "fill"),
    ]
    assert answer.load == pytest.approx(key_load(SHORT, 1) + ride.load)
    assert answer.load <= 140.0


def test_the_ride_is_made_on_the_series_ftp_whatever_the_weeks_own() -> None:
    given = asked((RIDE, 200), target=480.0)
    answer = week_of_answer(given)
    ride = the_ride(answer)

    assert ride == benchmarks.ride_of((RIDE, 200), given.snapshot, day=SUNDAY, start=time(8, 0))
    assert [step.resolved for step in ride.steps] == [(100, 120), (140, 140), (90, 110)]  # type: ignore[union-attr]
    # Every other session stays on the week's thresholds, and the week is the one built
    # with the series on the athlete's own FTP but for the ride: a ride's load reads no
    # threshold.
    own = week_of_answer(asked(target=480.0))
    assert [one for one in answer.week.sessions if one is not ride] == [
        one for one in own.week.sessions if one.template_id != RIDE_ID
    ]
    assert answer.load == own.load


def test_the_ride_starts_with_the_first_window_of_its_day_that_holds_it() -> None:
    windows = {
        **USUAL,
        SUNDAY: [
            window(time(7, 0), time(8, 0)),
            window(time(9, 0), time(11, 0)),
            window(time(16, 0), time(18, 0)),
        ],
    }
    answer = week_of_answer(asked(target=300.0, windows=windows))
    ride = the_ride(answer)

    assert (ride.day, ride.start) == (SUNDAY, time(9, 0))
    # Its day holds nothing else, though two windows of it are free.
    assert [one for one in answer.week.sessions if one.day == SUNDAY] == [ride]


def test_the_rides_day_holds_nothing_else_though_the_week_has_no_other_window() -> None:
    # Monday's window and three on Sunday, nothing else. Without the ride the week lays
    # two easy rides on Sunday. With it Sunday is the ride's alone (ruling B), so the
    # week is the key session and the ride, 139.4 where the week without the ride comes
    # to 253.9: the ride takes its day whole, whatever the day could have held.
    windows = {
        MONDAY: [window(time(18, 0), time(20, 0))],
        SUNDAY: [
            window(time(7, 0), time(8, 0)),
            window(time(9, 0), time(11, 0)),
            window(time(16, 0), time(18, 0)),
        ],
    }
    given = asked(target=300.0, windows=windows)
    plain = week_of_answer(without(given))
    answer = week_of_answer(given)

    assert described(plain.week) == [
        (MONDAY, time(18, 0), SHORT, 1, 70, "key"),
        (SUNDAY, time(9, 0), OUTDOORS, None, 120, "long"),
        (SUNDAY, time(16, 0), OUTDOORS, None, 120, "fill"),
    ]
    assert described(answer.week) == [
        (MONDAY, time(18, 0), SHORT, 1, 70, "key"),
        (SUNDAY, time(9, 0), RIDE_ID, None, 75, "fill"),
    ]
    assert answer.limited_by == "windows"
    assert answer.load == pytest.approx(key_load(SHORT, 1) + the_ride(answer).load)
    assert answer.load < plain.load <= 300.0


@pytest.mark.parametrize(
    "given",
    [
        asked(target=300.0, windows={**USUAL, SUNDAY: [window(time(8, 0), time(9, 0))]}),
        asked(target=300.0, windows={**USUAL, SUNDAY: [window(time(8, 0), time(11, 0), "run")]}),
        asked(target=300.0, planned_days=6),
        asked(target=300.0, preferences=replace(USUAL_WISHES, rest_day="sun")),
    ],
    ids=["too short", "not for the bike", "not planned", "the rest day"],
)
def test_a_sunday_that_cannot_hold_the_ride_gives_way_to_saturday(given: WeekInputs) -> None:
    answer = week_of_answer(given)
    ride = the_ride(answer)

    # Saturday is the long ride's day: the ride takes it, alone, and is not called long;
    # the long ride is laid out around it as the builder lays any, on another day.
    assert (ride.day, ride.start, ride.reason) == (SATURDAY, time(8, 0), "fill")
    assert [one for one in answer.week.sessions if one.day == SATURDAY] == [ride]
    assert described(answer.week) == [
        (MONDAY, time(18, 0), SHORT, 1, 70, "key"),
        (TUESDAY, time(6, 0), OUTDOORS, None, 120, "long"),
        (WEDNESDAY, time(18, 0), OUTDOORS, None, 100, "fill"),
        (SATURDAY, time(8, 0), RIDE_ID, None, 75, "fill"),
    ]


def test_the_ride_counts_as_an_easy_ride_the_week_holds_already() -> None:
    # A target of 200. Without the ride the week's one easy ride is not called long: a
    # sport's long session is named from two easy sessions on. With the ride the bike
    # has two, so the ride laid out on the long ride's day is the long one, as beside a
    # kept easy ride; the benchmark ride itself never is (ruling D).
    given = asked(target=200.0)
    plain = week_of_answer(without(given))
    answer = week_of_answer(given)

    assert described(plain.week) == [
        (MONDAY, time(18, 0), SHORT, 1, 70, "key"),
        (SATURDAY, time(8, 0), OUTDOORS, None, 160, "fill"),
    ]
    assert described(answer.week) == [
        (MONDAY, time(18, 0), SHORT, 1, 70, "key"),
        (SATURDAY, time(8, 0), OUTDOORS, None, 80, "long"),
        (SUNDAY, time(8, 0), RIDE_ID, None, 75, "fill"),
    ]


def test_the_day_before_the_ride_holds_no_key_session() -> None:
    # Only the weekend holds a key session or the ride: Thursday's window is an hour.
    # Without the ride the key session is on Sunday. The ride is tried on Sunday first:
    # then neither Sunday nor Saturday may hold the key session, and the week has no
    # place for it. On Saturday the ride leaves Sunday to the key session, the day
    # after it, which is allowed.
    windows = {
        THURSDAY: [window(time(6, 0), time(7, 0))],
        SATURDAY: [window(time(8, 0), time(10, 0))],
        SUNDAY: [window(time(8, 0), time(11, 0))],
    }
    given = asked(target=250.0, windows=windows)
    plain = week_of_answer(without(given))
    answer = week_of_answer(given)
    ride = the_ride(answer)

    assert keys_of(plain) == [(SUNDAY, SHORT)]
    assert (ride.day, ride.start) == (SATURDAY, time(8, 0))
    assert keys_of(answer) == [(SUNDAY, SHORT)]
    assert benchmarks.held(answer.week.sessions)


def test_a_ride_on_monday_reads_the_week_befores_last_day() -> None:
    # Only Monday's window holds the ride.
    windows = {
        MONDAY: [window(time(18, 0), time(20, 0))],
        TUESDAY: [window(time(6, 0), time(7, 0))],
        THURSDAY: [window(time(6, 0), time(7, 10))],
        SATURDAY: [window(time(8, 0), time(9, 10))],
    }
    on_its_sunday = [key_at(SHORT, 1, MONDAY - timedelta(days=1), time(8, 0))]
    on_its_saturday = [key_at(SHORT, 1, MONDAY - timedelta(days=2), time(8, 0))]

    # A key session on the Sunday before: Monday is the day after it, so the ride has
    # no day and the week is the week built without it.
    after_a_key = asked(target=250.0, windows=windows, before=on_its_sunday)
    assert week_of_answer(after_a_key) == week_of_answer(without(after_a_key))
    assert benchmarks.left_out(ASKED, week_of_answer(after_a_key).week.sessions)

    # On the Saturday before: Monday holds the ride, and the key session the week
    # without it holds on Monday stands on Thursday.
    given = asked(target=250.0, windows=windows, before=on_its_saturday)
    plain = week_of_answer(without(given))
    answer = week_of_answer(given)
    ride = the_ride(answer)
    assert keys_of(plain) == [(MONDAY, LONG)]
    assert (ride.day, ride.start) == (MONDAY, time(18, 0))
    assert keys_of(answer) == [(THURSDAY, LONG)]
    assert benchmarks.held(answer.week.sessions, given.before)


# Tuesday's and Thursday's windows alone hold a key session or the ride; every other
# window is an hour, an easy ride's least outdoors.
_AN_HOUR_TWICE = [window(time(7, 0), time(8, 0)), window(time(18, 0), time(19, 0))]
NARROW: dict[date, list[Window]] = {
    MONDAY: _AN_HOUR_TWICE,
    TUESDAY: [window(time(6, 0), time(8, 0))],
    WEDNESDAY: _AN_HOUR_TWICE,
    THURSDAY: [window(time(6, 0), time(8, 0))],
    SATURDAY: _AN_HOUR_TWICE,
    SUNDAY: _AN_HOUR_TWICE,
}


def test_a_ride_that_would_cost_a_key_session_is_left_out() -> None:
    # A target of 480: the week holds two key sessions, on Tuesday and on Thursday, the
    # only days that hold the ride. On either day the ride closes its day and the day
    # before to the key sessions, so one of the two has no place: the week with the
    # ride would hold one key session where the week without it holds two (ruling A).
    given = asked(target=480.0, windows=NARROW)
    plain = week_of_answer(without(given))
    answer = week_of_answer(given)

    assert keys_of(plain) == [(TUESDAY, SHORT), (THURSDAY, LONG)]
    assert answer == plain
    assert benchmarks.left_out(ASKED, answer.week.sessions)


def test_the_same_week_of_one_key_session_holds_the_ride() -> None:
    # A target of 400: the week without the ride holds one key session, on Tuesday, so
    # the ride on Thursday costs none.
    given = asked(target=400.0, windows=NARROW)
    plain = week_of_answer(without(given))
    answer = week_of_answer(given)
    ride = the_ride(answer)

    assert keys_of(plain) == [(TUESDAY, SHORT)]
    assert (ride.day, ride.start) == (THURSDAY, time(6, 0))
    assert keys_of(answer) == [(TUESDAY, SHORT)]


def test_a_small_week_is_built_without_the_ride() -> None:
    # A target of 120: the key session's 82.3 and the ride's 57.2 are above it, on any
    # day, so the week is the week built without the ride (ruling E).
    given = asked(target=120.0)
    answer = week_of_answer(given)

    assert (
        key_load(SHORT, 1)
        + benchmarks.ride_of(ASKED, given.snapshot, day=SUNDAY, start=time(8, 0)).load
        > 120.0
    )
    assert answer == week_of_answer(without(given))
    assert described(answer.week) == [(MONDAY, time(18, 0), SHORT, 1, 70, "key")]
    assert benchmarks.left_out(ASKED, answer.week.sessions)


def test_a_week_above_its_target_without_the_ride_is_built_without_it() -> None:
    # A target of 50, under the key session's own load: the week is above its target
    # with or without the ride, and a week with the ride is answered only within it.
    given = asked(target=50.0)
    answer = build_week(given)

    assert isinstance(answer, BuiltWeek)
    assert answer.above_target
    assert answer == build_week(without(given))
    assert benchmarks.rides(answer.week.sessions) == ()


def test_a_week_with_no_window_for_the_ride_is_the_week_without_it() -> None:
    # An hour and ten minutes a day: a key session fits, the ride's 75 minutes do not.
    windows = {
        day: [window(one.start, time(one.start.hour + 1, 10)) for one in of_day]
        for day, of_day in USUAL.items()
    }
    given = asked(target=300.0, windows=windows)
    answer = week_of_answer(given)

    assert answer == week_of_answer(without(given))
    assert benchmarks.left_out(ASKED, answer.week.sessions)


def test_a_week_refused_without_the_ride_is_refused_the_same_with_it() -> None:
    given = asked(target=300.0, snapshot=replace(PACES, ftp=None))
    answer = build_week(given)

    assert isinstance(answer, Refusal)
    assert answer.case == "no_ftp"
    assert answer == build_week(without(given))


def test_a_week_that_keeps_a_benchmark_ride_is_given_no_second() -> None:
    # "Make again" around a locked benchmark ride on Thursday: the week holds that one.
    kept = benchmarks.ride_of(ASKED, PACES, day=THURSDAY, start=time(6, 0))
    given = replace(asked(target=300.0, snapshot=PACES), kept=(kept,))
    answer = build_week(given)

    assert isinstance(answer, BuiltWeek)
    assert benchmarks.rides(answer.week.sessions) == (kept,)
    assert answer == build_week(without(given))


def test_an_events_day_and_the_lighter_days_before_it_never_hold_the_ride() -> None:
    # A B event on Sunday with three lighter days, Thursday to Saturday; its day is
    # closed, as the store closes it. The latest day left is Wednesday.
    events = (EventDay(day=SUNDAY, priority="B", light_days=3),)
    given = asked(target=300.0, windows={**USUAL, SUNDAY: []}, events=events)
    answer = week_of_answer(given)
    ride = the_ride(answer)

    assert (ride.day, ride.start) == (WEDNESDAY, time(18, 0))
    assert [one for one in answer.week.sessions if one.day == WEDNESDAY] == [ride]


def test_a_bricks_day_never_holds_the_ride() -> None:
    # A brick of bike then run asked on Sunday: the ride goes to Saturday, and the
    # brick stands whole on its day.
    wishes = Preferences(
        long_ride_day="sat", rest_day="fri", easy_rides="outdoor", bricks=(("sun", "bike_run"),)
    )
    given = asked(target=300.0, preferences=wishes, sports=("bike", "run"), snapshot=PACES)
    answer = week_of_answer(given)
    ride = the_ride(answer)

    assert (ride.day, ride.start) == (SATURDAY, time(8, 0))
    assert [(one.sport, one.brick) for one in answer.week.sessions if one.day == SUNDAY] == [
        ("bike", 1),
        ("run", 2),
    ]
    assert ride.brick is None


def test_the_rides_time_is_the_bikes_in_a_week_of_several_sports() -> None:
    # The bike, the run and the swim at a target of 300. The key ride and the benchmark
    # ride are the bike's time, so what is left goes to the run and the swim, and the
    # bike is given no easy ride beside them.
    given = asked(target=300.0, sports=("bike", "run", "swim"), snapshot=PACES)
    answer = week_of_answer(given)
    ride = the_ride(answer)

    assert (ride.day, ride.start) == (SUNDAY, time(8, 0))
    assert [
        (one.sport, one.template_id) for one in answer.week.sessions if one.sport == "bike"
    ] == [
        ("bike", SHORT),
        ("bike", RIDE_ID),
    ]
    assert {one.sport for one in answer.week.sessions} == {"bike", "run", "swim"}
    assert not answer.above_target


def test_the_week_reads_the_same_week_of_the_benchmark() -> None:
    # The week of the usual inputs, said once so that the days above are its days.
    assert week_of(MONDAY) == WEEK
    assert inputs().week.week == WEEK
