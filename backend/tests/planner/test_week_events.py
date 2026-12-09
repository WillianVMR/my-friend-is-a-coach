"""The week builder and the events near a week (`app.planner.week`, step 15 of stage 3,
part 2).

The Polarized file, the usual week and the usual preferences of
`tests.planner.week_inputs` unless a test says otherwise: the week of Monday 23
November 2026, the long ride on Saturday, Friday to rest, easy rides outdoors (1 h
to 5 h), short intervals at level 1 (70 min, 20 high) and long intervals at level 0
(65 min, 24 high), one or two key sessions, one hard day in a row. Every event is
made up; every day and count expected is worked out by hand beside it.
"""

from dataclasses import replace
from datetime import date, timedelta
from typing import Any

import pytest

from app.athlete.availability import Weekday
from app.athlete.bricks import BrickKind
from app.athlete.preferences import Preferences
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import Sport
from app.planner.bricks import LEFT_OUT, asked, left_out, left_out_sentence
from app.planner.brief import WeekBrief
from app.planner.model import EventDay, Snapshot
from app.planner.week import BuiltWeek, Refusal, build_week, weeks_by_count
from app.planner.zones import time_in_zones
from tests.planner.week_inputs import USUAL, built, inputs
from tests.validation.weeks import (
    FRIDAY,
    MONDAY,
    SATURDAY,
    SUNDAY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
    WEEK,
    methodology,
    set_rule,
    three_sport_methodology,
)


def closed(day: date) -> dict[date, Any]:
    """The usual windows, with none on `day`, as the store closes a B or a C event's day."""
    return {one: windows for one, windows in USUAL.items() if one != day}


# --- the inputs ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "events", [[EventDay(day=WEDNESDAY, priority="C")], (WEDNESDAY,), ("C",), None]
)
def test_events_that_are_not_a_tuple_of_event_days_are_refused(events: Any) -> None:
    with pytest.raises(ValueError, match="tuple of EventDay"):
        inputs(events=events)


@pytest.mark.parametrize(
    "event",
    [EventDay(day=WEDNESDAY, priority="C"), EventDay(day=WEDNESDAY, priority="B", light_days=3)],
)
def test_windows_on_a_b_or_c_events_day_are_refused(event: EventDay) -> None:
    # The usual week has a window on Wednesday.
    with pytest.raises(ValueError, match="no window"):
        inputs(events=(event,))


def test_a_b_or_c_events_day_with_no_window_or_an_empty_one_is_taken() -> None:
    event = EventDay(day=WEDNESDAY, priority="C")

    inputs(windows=closed(WEDNESDAY), events=(event,))
    inputs(windows={**closed(WEDNESDAY), WEDNESDAY: []}, events=(event,))


def test_windows_on_an_a_events_day_are_the_callers_and_taken() -> None:
    # An A event's day is not closed: the week of the A event plans none of its days
    # from that day on, which the outline's planned days say.
    inputs(events=(EventDay(day=WEDNESDAY, priority="A"),))


def test_the_events_reach_the_checks_of_the_week() -> None:
    # A C event on Wednesday: built and checked with it, the week passes every check
    # with the event among them (`built` checks it against the same context).
    given = inputs(windows=closed(WEDNESDAY), events=(EventDay(day=WEDNESDAY, priority="C"),))

    built(build_week(given), given)


@pytest.mark.parametrize(
    "far",
    [
        (EventDay(day=MONDAY - timedelta(days=9), priority="C"),),
        (EventDay(day=SUNDAY + timedelta(days=9), priority="B", light_days=5),),
        (
            EventDay(day=MONDAY - timedelta(days=20), priority="A"),
            EventDay(day=SUNDAY + timedelta(days=15), priority="B", light_days=3),
        ),
    ],
)
def test_events_far_from_the_week_change_nothing(far: tuple[EventDay, ...]) -> None:
    # A B event 9 days after Sunday has its fifth lighter day 4 days after it.
    assert build_week(inputs(events=far)) == build_week(inputs())


# --- the count of key sessions -------------------------------------------------------------


def keys_of(answer: object) -> list[date]:
    assert isinstance(answer, BuiltWeek), answer
    return [one.day for one in answer.week.sessions if one.key]


def hard_days(answer: object) -> set[date]:
    assert isinstance(answer, BuiltWeek), answer
    return {
        one.day
        for one in answer.week.sessions
        if time_in_zones(one.steps).moderate + time_in_zones(one.steps).high > 0
    }


def test_a_c_event_on_wednesday_gives_up_one_key_session() -> None:
    # The phase takes one to two key sessions; the C event stands for one, so one to
    # none are tried. Without it the week holds two, Monday and Wednesday.
    event = EventDay(day=WEDNESDAY, priority="C")
    given = inputs(windows=closed(WEDNESDAY), events=(event,))

    counts = weeks_by_count(given, target=480.0, judge_ramp=True, first=None)
    plain = weeks_by_count(inputs(), target=480.0, judge_ramp=True, first=None)

    assert not isinstance(counts, Refusal)
    assert not isinstance(plain, Refusal)
    assert [one.count for one in counts] == [1, 0]
    assert [one.count for one in plain] == [2, 1]
    assert keys_of(build_week(inputs())) == [MONDAY, WEDNESDAY]
    week = built(build_week(given), given)
    assert len(keys_of(week)) == 1
    # One hard day in a row and the event's day a hard day: neither Tuesday nor
    # Thursday holds a hard session, nor Wednesday any session.
    assert not hard_days(week) & {TUESDAY, THURSDAY}
    assert all(one.day != WEDNESDAY for one in week.week.sessions)


def test_events_never_lower_the_count_below_none() -> None:
    # Three C events stand for three key sessions, more than the most of two: only
    # none is tried, and the week is built with no key session.
    events = tuple(EventDay(day=one, priority="C") for one in (MONDAY, WEDNESDAY, THURSDAY))
    windows = {
        one: of_day for one, of_day in USUAL.items() if one not in (MONDAY, WEDNESDAY, THURSDAY)
    }
    given = inputs(windows=windows, events=events)

    counts = weeks_by_count(given, target=480.0, judge_ramp=True, first=None)

    assert not isinstance(counts, Refusal)
    assert [one.count for one in counts] == [0]
    assert keys_of(built(build_week(given), given)) == []


# --- on a made-up file ---------------------------------------------------------------------
#
# The made-up file of `tests.methodology.documents`, its build phase: one to two key
# sessions, on the trainer, the intervals at level 0 (10 + 3 x (3 + 2) + 5 = 30 min,
# 9 min high) and the tempo (10 + 20 + 5 = 35 min, 20 min moderate); easy rides
# indoors 45 min to 1 h 30, outdoors 1 h to 3 h; 36 h between key sessions. Here
# with one hard day in a row, and shares of time loose enough for an easy week
# (low 60% to 97%, moderate and high from 0%), so the weeks below hold easy rides
# on most days. The usual week of `tests.planner.week_inputs`: windows of 2 h
# Monday to Thursday, 5 h on Saturday and 3 h on Sunday, Friday to rest, the long
# ride on Saturday, easy rides outdoors (least 1 h).


def _made_up_change(data: dict[str, Any]) -> None:
    set_rule(data, "max_hard_days_in_row", 1)
    data["phases"]["base"].pop("intensity_distribution", None)
    data["intensity_distribution"]["zones"] = {
        "low": {"target": 0.85, "min": 0.6, "max": 0.97},
        "moderate": {"target": 0.1, "min": 0.0, "max": 0.3},
        "high": {"target": 0.05, "min": 0.0, "max": 0.2},
    }


@pytest.fixture(scope="module")
def made_up(tmp_path_factory: pytest.TempPathFactory) -> LoadedMethodology:
    return methodology(tmp_path_factory.mktemp("made_up"), _made_up_change)


@pytest.fixture(scope="module")
def made_up_sports(tmp_path_factory: pytest.TempPathFactory) -> LoadedMethodology:
    """The made-up file of three sports, changed the same way: a run of its own key
    template (45 min), easy runs of 30 min to 1 h."""
    return three_sport_methodology(tmp_path_factory.mktemp("made_up_sports"), _made_up_change)


ON_SATURDAY_B = EventDay(day=SATURDAY, priority="B", light_days=3)
OUTDOOR_LEAST = 3_600


def test_a_c_event_on_wednesday_on_the_made_up_file(made_up: LoadedMethodology) -> None:
    # Without the event: the tempo on Monday and the intervals on Wednesday, two key
    # sessions. With it: one fewer, on Monday, and no hard session on Tuesday or
    # Thursday, beside the event's day, which holds nothing.
    plain = build_week(inputs(made_up))
    given = inputs(made_up, windows=closed(WEDNESDAY), events=(EventDay(WEDNESDAY, "C"),))

    week = built(build_week(given), given)

    assert keys_of(plain) == [MONDAY, WEDNESDAY]
    assert keys_of(week) == [MONDAY]
    assert not hard_days(week) & {TUESDAY, THURSDAY}
    assert all(one.day != WEDNESDAY for one in week.week.sessions)


def test_a_saturday_b_event_with_three_lighter_days(made_up: LoadedMethodology) -> None:
    # The lighter days are Wednesday, Thursday and Friday. No key session from
    # Wednesday to Sunday (the event's day and the lighter days, and Sunday beside
    # the event, a hard day); every session on Wednesday to Friday lasts its least,
    # 1 h outdoors; the long ride is not on a lighter day and Saturday, the long
    # ride's day, is closed: it goes to the largest slot left, Sunday's 3 h.
    given = inputs(made_up, windows=closed(SATURDAY), events=(ON_SATURDAY_B,))

    week = built(build_week(given), given)

    lighter = {WEDNESDAY, THURSDAY, FRIDAY}
    assert all(one.day < WEDNESDAY for one in week.week.sessions if one.key)
    on_lighter = [one for one in week.week.sessions if one.day in lighter]
    assert on_lighter
    assert all(one.seconds == OUTDOOR_LEAST for one in on_lighter)
    long_rides = [one.day for one in week.week.sessions if one.reason == "long"]
    assert long_rides == [SUNDAY]


def test_a_lighter_slot_is_held_to_its_least_where_it_would_be_longer(
    made_up: LoadedMethodology,
) -> None:
    # The same B event with no lighter day: Wednesday's ride is longer than 1 h, so
    # the hold to the least above is the lighter day's, not the week's.
    no_lighter = EventDay(day=SATURDAY, priority="B", light_days=0)
    given = inputs(made_up, windows=closed(SATURDAY), events=(no_lighter,))

    week = built(build_week(given), given)

    assert [one.seconds > OUTDOOR_LEAST for one in week.week.sessions if one.day == WEDNESDAY] == [
        True
    ]


def test_a_long_rides_day_that_is_a_lighter_day_counts_as_one_with_no_slot(
    made_up: LoadedMethodology,
) -> None:
    # A Sunday B event with three lighter days: Thursday, Friday and Saturday, the
    # long ride's day. As when that day has no slot, the long ride takes the largest
    # slot of all but the lighter days': the 2 h windows of Monday to Wednesday tie,
    # Monday holds the key session, and Tuesday comes first of the other two.
    given = inputs(
        made_up, windows=closed(SUNDAY), events=(EventDay(day=SUNDAY, priority="B", light_days=3),)
    )

    week = built(build_week(given), given)

    assert [one.day for one in week.week.sessions if one.reason == "long"] == [TUESDAY]
    assert all(
        one.seconds == OUTDOOR_LEAST
        for one in week.week.sessions
        if one.day in (THURSDAY, FRIDAY, SATURDAY)
    )


def test_when_a_sports_only_slots_are_on_lighter_days_its_first_is_one_at_its_least(
    made_up: LoadedMethodology,
) -> None:
    # Windows on Wednesday and Thursday alone, both lighter days before the Saturday
    # B event: no key session can go there, and the event gives up one, so none is
    # the least. The rides are on the lighter days, each 1 h.
    windows = {WEDNESDAY: USUAL[WEDNESDAY], THURSDAY: USUAL[THURSDAY]}
    given = inputs(made_up, windows=windows, events=(ON_SATURDAY_B,))

    week = built(build_week(given), given)

    assert keys_of(week) == []
    assert week.week.sessions
    assert all(
        one.day in (WEDNESDAY, THURSDAY) and one.seconds == OUTDOOR_LEAST
        for one in week.week.sessions
    )
    # Two rides or more, so the first would be called the long ride on any other day;
    # on a lighter day none is (ruling 18): every one is `fill`.
    rides = [one for one in week.week.sessions if one.sport == "bike"]
    assert len(rides) >= 2
    assert all(one.reason == "fill" for one in rides)
    # A long ride a brief asks never lands there: the count has no week.
    asked = replace(given, brief=WeekBrief(long={"bike": OUTDOOR_LEAST}))
    assert build_week(asked) == Refusal(
        case="long_session_does_not_fit",
        sentence="The long session asked does not fit this week.",
        broken=(),
    )


def test_an_a_event_on_sunday_takes_the_hard_session_off_saturday(
    made_up: LoadedMethodology,
) -> None:
    # Windows on Thursday and Saturday, Sunday the A event's day and so not planned.
    # Without the event, two key sessions stand on Thursday and Saturday, 48 h apart
    # with a day between. With it, Sunday is a hard day: Saturday's key session would
    # make two in a row, so two key sessions cannot be placed, and the week built
    # holds no hard session on Saturday.
    windows = {THURSDAY: USUAL[TUESDAY], SATURDAY: USUAL[SATURDAY]}
    wishes = Preferences(long_ride_day=None, rest_day=None, easy_rides="outdoor")
    plain = inputs(made_up, windows=windows, preferences=wishes, planned_days=6)
    given = replace(plain, events=(EventDay(day=SUNDAY, priority="A"),))

    before = weeks_by_count(plain, target=480.0, judge_ramp=True, first=None)
    after = weeks_by_count(given, target=480.0, judge_ramp=True, first=None)

    assert not isinstance(before, Refusal)
    assert not isinstance(after, Refusal)
    two_before = next(one for one in before if one.count == 2)
    two_after = next(one for one in after if one.count == 2)
    assert two_before.placed is not None
    assert [one.day for one in two_before.placed] == [THURSDAY, SATURDAY]
    assert two_after.placed is None
    assert SATURDAY not in hard_days(built(build_week(given), given))


# --- bricks --------------------------------------------------------------------------------

BRICK_WISHES = Preferences(
    long_ride_day="sat",
    rest_day="fri",
    easy_rides="outdoor",
    long_run_day="sun",
    bricks=(("tue", "bike_run"), ("thu", "bike_run")),
)
WITH_PACE = Snapshot(ftp=250.0, lthr=160.0, threshold_pace=240.0)


def test_a_brick_on_a_lighter_day_is_left_out_with_its_own_sentence(
    made_up_sports: LoadedMethodology,
) -> None:
    # Bricks asked on Tuesday and Thursday; Thursday is a lighter day before the
    # Saturday B event. Tuesday's is held; Thursday's is not planned, and is said
    # left out with the sentence of an event.
    given = inputs(
        made_up_sports,
        windows=closed(SATURDAY),
        preferences=BRICK_WISHES,
        snapshot=WITH_PACE,
        sports=("bike", "run"),
        events=(ON_SATURDAY_B,),
    )

    week = built(build_week(given), given)

    legs = {one.day for one in week.week.sessions if one.brick is not None}
    assert legs == {TUESDAY}
    out = left_out(
        BRICK_WISHES.bricks, given.week.week, 7, "fri", ("bike", "run"), week.week.sessions
    )
    assert out == ((THURSDAY, "bike_run"),)
    assert left_out_sentence(THURSDAY, given.events) == (
        "This brick was left out: its day is an event's day or one of the lighter days before"
        " a B event."
    )
    assert left_out_sentence(TUESDAY, given.events) == LEFT_OUT
    assert left_out_sentence(THURSDAY) == LEFT_OUT


def test_no_brick_is_asked_on_an_events_day_or_a_lighter_day() -> None:
    bricks: tuple[tuple[Weekday, BrickKind], ...] = (
        ("mon", "bike_run"),
        ("wed", "bike_run"),
        ("thu", "bike_run"),
        ("sun", "bike_run"),
    )
    events = (
        EventDay(day=MONDAY, priority="A"),
        EventDay(day=SUNDAY, priority="C"),
        # Its lighter day is Wednesday; Thursday is its own day.
        EventDay(day=THURSDAY, priority="B", light_days=1),
    )
    sports: tuple[Sport, ...] = ("bike", "run")

    assert asked(bricks, WEEK, 7, None, sports) == (
        (MONDAY, "bike_run"),
        (WEDNESDAY, "bike_run"),
        (THURSDAY, "bike_run"),
        (SUNDAY, "bike_run"),
    )
    assert asked(bricks, WEEK, 7, None, sports, events) == ()
    # Every day of an event or a lighter day says the sentence of an event.
    for day in (MONDAY, WEDNESDAY, THURSDAY, SUNDAY):
        assert left_out_sentence(day, events) != LEFT_OUT
    assert left_out_sentence(TUESDAY, events) == LEFT_OUT
