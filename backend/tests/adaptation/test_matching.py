"""Planned sessions paired with activities (spec 13.1), the rules of `app.adaptation.matching`.

Every session and ride here is made up, and every expected value is worked out
by hand from the rules. Monday 4 January 2027 is the first day of the made-up
week; a session's id is `UUID(int=n)` and an activity's `UUID(int=1000 + n)`.
"""

import uuid
from collections.abc import Sequence
from datetime import date, time, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.adaptation.matching import (
    HIGH,
    LOW,
    REACH_DAYS,
    Done,
    Matching,
    Planned,
    match,
)

MON = date(2027, 1, 4)
TUE = MON + timedelta(days=1)
WED = MON + timedelta(days=2)
THU = MON + timedelta(days=3)
SAT = MON + timedelta(days=5)
SUN = MON + timedelta(days=6)
WEEK = [MON + timedelta(days=offset) for offset in range(7)]
# After every day of the made-up week and the next Monday: every session's day is over.
LATER = MON + timedelta(days=14)


def planned(
    n: int,
    day: date = MON,
    at: str = "07:00",
    *,
    seconds: int = 1000,
    load: float = 100.0,
    sport: str = "bike",
    key: bool = False,
) -> Planned:
    return Planned(
        id=uuid.UUID(int=n),
        sport=sport,
        day=day,
        start=time.fromisoformat(at),
        seconds=seconds,
        load=load,
        key=key,
    )


def done(
    n: int,
    day: date = MON,
    at: str = "07:00",
    *,
    seconds: int | None = 1000,
    load: float | None = 100.0,
    sport: str = "bike",
) -> Done:
    return Done(
        id=uuid.UUID(int=1000 + n),
        sport=sport,
        day=day,
        start=time.fromisoformat(at),
        seconds=seconds,
        load=load,
    )


def run(
    sessions: Sequence[Planned],
    activities: Sequence[Done],
    *,
    today: date = MON,
    generated: Sequence[date] = WEEK,
) -> Matching:
    return match(sessions, activities, today=today, generated_days=generated)


def paired(matching: Matching) -> dict[int, int | None]:
    """Each session's number and its activity's, or None."""
    return {
        one.planned.id.int: None if one.pair is None else one.pair.done_id.int - 1000
        for one in matching.sessions
    }


def unplanned(matching: Matching) -> set[int]:
    return {one.done.id.int - 1000 for one in matching.activities if one.unplanned}


def kind_of(seconds: int | None, load: float | None, *, planned_load: float = 100.0) -> object:
    (one,) = run([planned(1, load=planned_load)], [done(1, seconds=seconds, load=load)]).sessions
    return one.kind


# --- the class of a pair ------------------------------------------------------------------


def test_the_tolerances_are_80_and_120_percent() -> None:
    assert (LOW, HIGH) == (0.80, 1.20)


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (799, "partial"),
        (800, "done_as_planned"),
        (1000, "done_as_planned"),
        (1200, "done_as_planned"),
        (1201, "exceeded"),
    ],
)
def test_the_time_is_judged_with_both_ends_within(seconds: int, expected: str) -> None:
    assert kind_of(seconds, 100.0) == expected


@pytest.mark.parametrize(
    ("load", "expected"),
    [
        (79.9, "partial"),
        (80.0, "done_as_planned"),
        (120.0, "done_as_planned"),
        (120.1, "exceeded"),
    ],
)
def test_the_load_is_judged_with_both_ends_within(load: float, expected: str) -> None:
    assert kind_of(1000, load) == expected


def test_a_pair_carries_both_ratios_and_that_it_is_of_one_day() -> None:
    (one,) = run([planned(1)], [done(1, seconds=900, load=110.0)]).sessions
    assert one.pair is not None
    assert one.pair.time_ratio == 0.9
    assert one.pair.load_ratio == pytest.approx(1.1)
    assert one.pair.adjacent is False


@pytest.mark.parametrize(("seconds", "load"), [(700, 130.0), (1300, 70.0)])
def test_partial_beats_exceeded(seconds: int, load: float) -> None:
    assert kind_of(seconds, load) == "partial"


def test_an_activity_that_brings_no_load_is_judged_by_time_alone() -> None:
    (one,) = run([planned(1)], [done(1, seconds=1300, load=None)]).sessions
    assert one.kind == "exceeded"
    assert one.pair is not None
    assert one.pair.load_ratio is None
    assert kind_of(1000, None) == "done_as_planned"


def test_a_planned_load_of_0_is_judged_by_time_alone() -> None:
    (one,) = run([planned(1, load=0.0)], [done(1, seconds=1000, load=500.0)]).sessions
    assert one.kind == "done_as_planned"
    assert one.pair is not None
    assert one.pair.load_ratio is None


def test_an_activity_with_no_time_is_judged_by_load_alone_and_with_neither_by_nothing() -> None:
    (one,) = run([planned(1)], [done(1, seconds=None, load=130.0)]).sessions
    assert one.kind == "exceeded"
    assert one.pair is not None
    assert one.pair.time_ratio is None
    assert kind_of(None, None) is None


def test_a_session_of_no_planned_time_is_refused() -> None:
    with pytest.raises(ValueError, match="no planned time"):
        run([planned(1, seconds=0)], [done(1)])


# --- one day ------------------------------------------------------------------------------


def test_two_rides_and_two_sessions_pair_by_the_closest_starts() -> None:
    # 07:00 and 08:00 planned, 07:50 and 09:00 ridden: 08:00 and 07:50 are 10 minutes
    # apart and pair first, so 07:00 takes 09:00 though 07:50 was nearer to it.
    sessions = [planned(1, at="07:00"), planned(2, at="08:00")]
    activities = [done(1, at="07:50"), done(2, at="09:00")]
    assert paired(run(sessions, activities)) == {1: 2, 2: 1}


def test_starts_that_cross_pair_each_with_the_nearer() -> None:
    sessions = [planned(1, at="07:00"), planned(2, at="18:00")]
    activities = [done(1, at="17:30"), done(2, at="07:30")]
    assert paired(run(sessions, activities)) == {1: 2, 2: 1}


def test_a_tie_goes_to_the_earlier_session() -> None:
    # 12:00 is two hours from both.
    sessions = [planned(2, at="14:00"), planned(1, at="10:00")]
    assert paired(run(sessions, [done(1, at="12:00")])) == {1: 1, 2: None}


def test_one_ride_and_two_sessions_leave_the_farther_session_unpaired() -> None:
    sessions = [planned(1, at="07:00"), planned(2, at="17:00")]
    matching = run(sessions, [done(1, at="16:00")])
    assert paired(matching) == {1: None, 2: 1}
    assert [one.kind for one in matching.sessions] == [None, "done_as_planned"]


def test_two_rides_and_one_session_leave_the_other_unplanned_in_a_generated_week() -> None:
    activities = [done(1, at="07:10"), done(2, at="12:00")]
    assert paired(run([planned(1)], activities)) == {1: 1}
    assert unplanned(run([planned(1)], activities)) == {2}
    assert unplanned(run([planned(1)], activities, generated=[])) == set()


def test_another_sport_on_the_same_day_never_pairs() -> None:
    matching = run([planned(1, sport="bike")], [done(1, sport="run"), done(2, TUE, sport="run")])
    assert paired(matching) == {1: None}
    assert unplanned(matching) == {1, 2}


def test_a_bricks_two_legs_pair_each_with_its_own_recording() -> None:
    sessions = [
        planned(1, SAT, "08:00", seconds=3600, sport="bike"),
        planned(2, SAT, "09:05", seconds=1800, sport="run"),
    ]
    activities = [
        done(1, SAT, "08:02", seconds=3500, sport="bike"),
        done(2, SAT, "09:06", seconds=1750, sport="run"),
    ]
    matching = run(sessions, activities)
    assert paired(matching) == {1: 1, 2: 2}
    assert [one.kind for one in matching.sessions] == ["done_as_planned", "done_as_planned"]


def test_a_double_day_pairs_morning_with_morning_and_evening_with_evening() -> None:
    sessions = [planned(1, TUE, "06:30", sport="run"), planned(2, TUE, "18:00", sport="run")]
    activities = [done(2, TUE, "18:20", sport="run"), done(1, TUE, "06:40", sport="run")]
    assert paired(run(sessions, activities)) == {1: 1, 2: 2}


# --- an adjacent day ----------------------------------------------------------------------


def test_a_session_whose_day_holds_nothing_of_its_sport_takes_the_next_days_ride() -> None:
    (one,) = run([planned(1, TUE)], [done(1, WED, "08:00")], today=LATER).sessions
    assert one.pair is not None
    assert one.pair.done_id.int == 1001
    assert one.pair.adjacent is True
    assert one.kind == "done_as_planned"


def test_no_adjacent_day_when_the_sessions_own_day_holds_a_ride_paired_with_another() -> None:
    sessions = [planned(1, TUE, "07:00"), planned(2, TUE, "18:00")]
    activities = [done(1, TUE, "18:00"), done(2, WED, "07:00")]
    matching = run(sessions, activities, today=LATER)
    assert paired(matching) == {1: None, 2: 1}
    assert unplanned(matching) == {2}


def test_of_the_day_before_and_the_day_after_the_nearer_wins() -> None:
    # Tuesday 12:00: Monday 10:00 is 26 hours before, Wednesday 06:00 18 hours after.
    activities = [done(1, MON, "10:00"), done(2, WED, "06:00")]
    assert paired(run([planned(1, TUE, "12:00")], activities, today=LATER)) == {1: 2}


def test_of_the_day_before_and_the_day_after_a_tie_goes_to_the_earlier() -> None:
    # Tuesday 12:00: Monday 18:00 and Wednesday 06:00 are both 18 hours away.
    activities = [done(2, WED, "06:00"), done(1, MON, "18:00")]
    assert paired(run([planned(1, TUE, "12:00")], activities, today=LATER)) == {1: 1}


def test_of_two_sessions_naming_one_ride_the_nearer_wins_and_the_other_takes_nothing() -> None:
    # Monday 07:00 names Tuesday 10:00 (27 hours) over Sunday 01:00 (30 hours);
    # Wednesday 07:00 names it too, from 21 hours, and wins. Monday has no second
    # choice, and Sunday's ride stays unplanned.
    sessions = [planned(1, MON, "07:00"), planned(2, WED, "07:00")]
    activities = [done(1, TUE, "10:00"), done(0, MON - timedelta(days=1), "01:00")]
    generated = [MON - timedelta(days=1), *WEEK]
    matching = run(sessions, activities, today=LATER, generated=generated)
    assert paired(matching) == {1: None, 2: 1}
    assert unplanned(matching) == {0}


def test_of_two_sessions_as_near_to_one_ride_the_earlier_wins() -> None:
    sessions = [planned(2, WED, "10:00"), planned(1, MON, "10:00")]
    assert paired(run(sessions, [done(1, TUE, "10:00")], today=LATER)) == {1: 1, 2: None}


def test_sundays_session_done_on_monday_of_the_next_week_pairs() -> None:
    monday = SUN + timedelta(days=1)
    (one,) = run([planned(1, SUN, "18:00")], [done(1, monday, "07:00")], today=LATER).sessions
    assert one.pair is not None
    assert one.pair.adjacent is True


def test_a_day_three_away_can_change_what_a_session_is_answered() -> None:
    # Monday 12:00 names Tuesday 12:00, 24 hours away. Wednesday 10:00 names Thursday
    # 06:00, 20 hours away, over Tuesday's, 22 hours away; so Monday gets Tuesday's
    # ride. Without Thursday, Wednesday names Tuesday's ride from 22 hours and wins it.
    sessions = [planned(1, MON, "12:00"), planned(2, WED, "10:00")]
    tuesday, thursday = done(1, TUE, "12:00"), done(2, THU, "06:00")
    assert paired(run(sessions, [tuesday, thursday], today=LATER)) == {1: 1, 2: 2}
    assert paired(run(sessions, [tuesday], today=LATER)) == {1: None, 2: 1}
    assert REACH_DAYS == 3


# --- an adjacent day only once the session's day is over ----------------------------------


def test_a_session_of_tomorrow_does_not_take_todays_free_ride() -> None:
    matching = run([planned(1, WED, "07:00")], [done(1, TUE, "18:00")], today=TUE)
    (one,) = matching.sessions
    assert (one.pair, one.kind) == (None, None)
    assert unplanned(matching) == {1}


def test_a_session_of_today_does_not_take_yesterdays_free_ride_until_its_day_is_over() -> None:
    sessions, activities = [planned(1, WED, "07:00")], [done(1, TUE, "18:00")]
    (today,) = run(sessions, activities, today=WED).sessions
    assert (today.pair, today.kind) == (None, None)
    (after,) = run(sessions, activities, today=THU).sessions
    assert after.pair is not None
    assert after.pair.adjacent is True
    assert after.kind == "done_as_planned"


def test_a_session_still_to_come_does_not_contest_a_ride_it_cannot_name() -> None:
    # On Wednesday, Tuesday's 10:00 ride is 21 hours from Wednesday 07:00 and 27 hours
    # from Monday 07:00. Wednesday's session may not look yet, so Monday's gets it;
    # with both days over, Wednesday's would win it (above).
    sessions = [planned(1, MON, "07:00"), planned(2, WED, "07:00")]
    activities = [done(1, TUE, "10:00")]
    assert paired(run(sessions, activities, today=WED)) == {1: 1, 2: None}
    assert paired(run(sessions, activities, today=THU)) == {1: None, 2: 1}


# --- missed -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("today", "expected"), [(MON, None), (TUE, None), (WED, "missed"), (SUN, "missed")]
)
def test_a_session_with_no_pair_is_missed_once_the_day_after_it_has_passed(
    today: date, expected: str | None
) -> None:
    (one,) = run([planned(1, MON)], [], today=today).sessions
    assert one.kind == expected


# --- properties ---------------------------------------------------------------------------

FIRST = MON
DAYS = 12


@st.composite
def inputs(draw: st.DrawFn) -> tuple[list[Planned], list[Done]]:
    """Sessions and activities over twelve days, two sports, starts on the hour so that
    ties are common."""

    def day() -> date:
        return FIRST + timedelta(days=draw(st.integers(0, DAYS - 1)))

    def at() -> str:
        return f"{draw(st.integers(5, 20)):02d}:00"

    sports = st.sampled_from(["bike", "run"])
    sessions = [
        planned(
            n,
            day(),
            at(),
            seconds=draw(st.sampled_from([600, 1000, 3600])),
            load=draw(st.sampled_from([0.0, 50.0, 100.0])),
            sport=draw(sports),
        )
        for n in range(draw(st.integers(0, 12)))
    ]
    activities = [
        done(
            n,
            day(),
            at(),
            seconds=draw(st.sampled_from([None, 500, 1000, 4000])),
            load=draw(st.sampled_from([None, 40.0, 100.0, 130.0])),
            sport=draw(sports),
        )
        for n in range(draw(st.integers(0, 12)))
    ]
    return sessions, activities


# Today, drawn from before the first day to after the last, so that some days are
# over and some still to come.
todays = st.integers(-1, DAYS + 1).map(lambda offset: FIRST + timedelta(days=offset))
ALL_DAYS = [FIRST + timedelta(days=offset) for offset in range(-4, DAYS + 4)]


@given(inputs(), todays)
def test_no_session_and_no_activity_is_in_two_pairs(
    drawn: tuple[list[Planned], list[Done]], today: date
) -> None:
    sessions, activities = drawn
    matching = run(sessions, activities, today=today, generated=ALL_DAYS)
    pairs = [one.pair for one in matching.sessions if one.pair is not None]
    assert len({pair.done_id for pair in pairs}) == len(pairs)
    assert {pair.done_id for pair in pairs} == {
        one.done.id for one in matching.activities if one.pair is not None
    }
    for each in matching.activities:
        assert not (each.unplanned and each.pair is not None)
    # Only one sport and one day or the next day apart.
    by_id = {one.id: one for one in activities}
    for one in matching.sessions:
        if one.pair is not None:
            activity = by_id[one.pair.done_id]
            assert activity.sport == one.planned.sport
            assert abs((activity.day - one.planned.day).days) == (1 if one.pair.adjacent else 0)
            # A session looks at an adjacent day only once its own day is over.
            assert not one.pair.adjacent or one.planned.day < today


@given(inputs(), todays, st.data())
def test_the_answer_does_not_depend_on_the_order_of_the_input(
    drawn: tuple[list[Planned], list[Done]], today: date, data: st.DataObject
) -> None:
    sessions, activities = drawn
    shuffled_sessions = data.draw(st.permutations(sessions))
    shuffled_activities = data.draw(st.permutations(activities))
    assert run(sessions, activities, today=today, generated=ALL_DAYS) == run(
        shuffled_sessions, shuffled_activities, today=today, generated=ALL_DAYS
    )


@given(inputs(), st.integers(0, DAYS - 1), todays)
def test_the_answer_for_a_day_does_not_depend_on_days_farther_than_the_reach(
    drawn: tuple[list[Planned], list[Done]], offset: int, today: date
) -> None:
    sessions, activities = drawn
    day = FIRST + timedelta(days=offset)

    def near(one: Planned | Done) -> bool:
        return abs((one.day - day).days) <= REACH_DAYS

    whole = run(sessions, activities, today=today, generated=ALL_DAYS).within(day, day)
    cut = run(
        [one for one in sessions if near(one)],
        [one for one in activities if near(one)],
        today=today,
        generated=ALL_DAYS,
    ).within(day, day)
    assert whole == cut


@given(inputs(), st.integers(0, DAYS - 1), todays)
def test_the_answer_for_an_activity_does_not_depend_on_days_farther_than_two(
    drawn: tuple[list[Planned], list[Done]], offset: int, today: date
) -> None:
    sessions, activities = drawn
    day = FIRST + timedelta(days=offset)

    def near(one: Planned | Done) -> bool:
        return abs((one.day - day).days) <= 2

    whole = run(sessions, activities, today=today, generated=ALL_DAYS).within(day, day)
    cut = run(
        [one for one in sessions if near(one)],
        [one for one in activities if near(one)],
        today=today,
        generated=ALL_DAYS,
    ).within(day, day)
    assert whole.activities == cut.activities
