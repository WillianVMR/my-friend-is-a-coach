"""The weeks of the Calendar and what a week adds up to (spec 4.1). Every number is made up."""

from datetime import date

import pytest

from app.athlete.load import Brought
from app.athlete.week import (
    Done,
    Standing,
    Summary,
    Week,
    duration,
    summarize,
    week_of,
    weeks_ending,
    weeks_touching,
)

# A week in the middle of November 2026.
MONDAY = date(2026, 11, 23)
SUNDAY = date(2026, 11, 29)
WEEK = Week(first_day=MONDAY, last_day=SUNDAY)


def ours(load: float) -> Brought:
    return Brought(load=load, source="ours")


def theirs(load: float) -> Brought:
    return Brought(load=load, source="intervals")


# --- which days are a week --------------------------------------------------------------------


def test_a_week_runs_from_monday_to_sunday() -> None:
    wednesday = date(2026, 11, 25)

    assert week_of(wednesday) == WEEK


def test_monday_and_sunday_belong_to_the_week_they_bound() -> None:
    assert week_of(MONDAY) == WEEK
    assert week_of(SUNDAY) == WEEK


def test_a_week_can_lie_across_two_years() -> None:
    new_years_day = date(2027, 1, 1)

    assert week_of(new_years_day) == Week(first_day=date(2026, 12, 28), last_day=date(2027, 1, 3))


def test_a_week_names_its_seven_days_in_order() -> None:
    assert WEEK.days == [date(2026, 11, day) for day in range(23, 30)]


def test_a_month_is_answered_with_every_week_that_shares_a_day_with_it() -> None:
    # 1 November 2026 is a Sunday and the 30th a Monday.
    weeks = weeks_touching(date(2026, 11, 1), date(2026, 11, 30))

    assert [week.first_day for week in weeks] == [
        date(2026, 10, 26),
        date(2026, 11, 2),
        date(2026, 11, 9),
        date(2026, 11, 16),
        date(2026, 11, 23),
        date(2026, 11, 30),
    ]
    assert weeks[-1].last_day == date(2026, 12, 6)


def test_a_single_day_is_answered_with_its_week() -> None:
    assert weeks_touching(date(2026, 11, 25), date(2026, 11, 25)) == [WEEK]


def test_a_period_that_is_exactly_a_week_is_that_week_alone() -> None:
    assert weeks_touching(MONDAY, SUNDAY) == [WEEK]


def test_one_week_ending_with_a_day_is_the_days_own() -> None:
    assert weeks_ending(date(2026, 11, 25), 1) == [WEEK]


def test_the_weeks_ending_with_a_day_come_in_a_row_oldest_first() -> None:
    assert weeks_ending(date(2026, 11, 25), 3) == [
        Week(first_day=date(2026, 11, 9), last_day=date(2026, 11, 15)),
        Week(first_day=date(2026, 11, 16), last_day=date(2026, 11, 22)),
        WEEK,
    ]


def test_no_week_at_all_cannot_be_asked_for() -> None:
    with pytest.raises(ValueError, match="at least one week"):
        weeks_ending(MONDAY, 0)


# --- how long an activity took ----------------------------------------------------------------


def test_an_activity_took_its_moving_time() -> None:
    assert duration(moving_seconds=3600, elapsed_seconds=3725) == 3600


def test_without_a_moving_time_it_took_the_time_from_start_to_finish() -> None:
    assert duration(moving_seconds=None, elapsed_seconds=3725) == 3725


def test_with_neither_time_nothing_is_known() -> None:
    assert duration(moving_seconds=None, elapsed_seconds=None) is None


# --- what a week adds up to -------------------------------------------------------------------


def test_a_week_adds_up_the_time_and_the_load_of_its_activities() -> None:
    summary = summarize(
        WEEK,
        [
            Done(seconds=3600, brought=ours(61.5)),
            Done(seconds=1800, brought=theirs(20.0)),
            Done(seconds=2700, brought=theirs(12.0)),
        ],
        series={},
    )

    assert summary.activities == 3
    assert summary.seconds == 8100
    assert summary.load == 93.5


def test_a_week_says_how_many_of_its_loads_are_ours() -> None:
    summary = summarize(
        WEEK,
        [
            Done(seconds=3600, brought=ours(61.5)),
            Done(seconds=1800, brought=theirs(20.0)),
            Done(seconds=900, brought=None),
        ],
        series={},
    )

    assert summary.with_load == 2
    assert summary.with_our_load == 1


def test_an_activity_with_no_time_or_no_load_is_still_counted() -> None:
    summary = summarize(
        WEEK,
        [Done(seconds=None, brought=ours(30.0)), Done(seconds=1200, brought=None)],
        series={},
    )

    assert summary.activities == 2
    assert summary.seconds == 1200
    assert summary.load == 30.0


def test_a_week_with_nothing_in_it_adds_up_to_nothing() -> None:
    assert summarize(WEEK, [], series={}) == Summary(
        activities=0,
        seconds=0,
        load=0.0,
        with_load=0,
        with_our_load=0,
        standing=None,
        as_of=None,
    )


# --- fitness, fatigue and form at the end of the week -----------------------------------------


def test_a_finished_week_stands_where_its_sunday_stood() -> None:
    saturday = Standing(fitness=40.0, fatigue=55.0, form=-15.0)
    sunday = Standing(fitness=41.0, fatigue=50.0, form=-9.0)

    summary = summarize(WEEK, [], series={date(2026, 11, 28): saturday, SUNDAY: sunday})

    assert summary.standing == sunday
    assert summary.as_of == SUNDAY


def test_a_week_the_series_ends_in_stands_where_the_series_ends() -> None:
    # The series stops on the day of the last sync and is not carried forward.
    tuesday = Standing(fitness=40.0, fatigue=55.0, form=-15.0)

    summary = summarize(
        WEEK,
        [],
        series={
            MONDAY: Standing(fitness=39.5, fatigue=52.0, form=-12.5),
            date(2026, 11, 24): tuesday,
        },
    )

    assert summary.standing == tuesday
    assert summary.as_of == date(2026, 11, 24)


def test_days_outside_the_week_say_nothing_about_it() -> None:
    before = Standing(fitness=39.0, fatigue=45.0, form=-6.0)
    after = Standing(fitness=42.0, fatigue=48.0, form=-6.0)

    summary = summarize(WEEK, [], series={date(2026, 11, 22): before, date(2026, 11, 30): after})

    assert summary.standing is None
    assert summary.as_of is None
