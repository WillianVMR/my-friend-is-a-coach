"""The counts of the marked workouts, with no database (spec 4.3). All of it is made up."""

import uuid
from datetime import UTC, date, datetime, time, timedelta

import pytest

from app.athlete.conditions import NO_LINES, Said, Stored, conditions_of
from app.athlete.conditions_log import (
    AFTER_ALTITUDE,
    CONDITIONS_NOTE,
    HEART_RATE_IN_CONDITIONS,
    Marked,
    Workout,
    added_up,
    count_ending,
    marked_by_week,
)
from app.athlete.week import weeks_ending

TODAY = date(2026, 12, 1)

NOTHING_STORED = Stored(
    average_temp=None, average_weather_temp=None, average_altitude=None, indoor=None
)


def workout(day: date, *, hot: bool = False, at_altitude: bool = False) -> Workout:
    return Workout(
        activity_id=uuid.uuid7(),
        day=day,
        start=datetime.combine(day, time(10), tzinfo=UTC),
        sport="bike",
        type="Ride",
        name=None,
        conditions=conditions_of(
            NOTHING_STORED,
            Said(hot=hot or None, at_altitude=at_altitude or None),
            heat_in_check_in=False,
            lines=NO_LINES,
            sport="bike",
        ),
    )


@pytest.mark.parametrize(
    ("back", "in_14", "in_28"),
    [
        (0, 1, 1),
        (13, 1, 1),
        (14, 0, 1),
        (27, 0, 1),
        (28, 0, 0),
        # A day after today is in neither.
        (-1, 0, 0),
    ],
)
def test_the_days_counted_end_with_today(back: int, in_14: int, in_28: int) -> None:
    one = [workout(TODAY - timedelta(days=back), hot=True)]

    assert count_ending(one, TODAY, 14) == Marked(hot=in_14, at_altitude=0)
    assert count_ending(one, TODAY, 28) == Marked(hot=in_28, at_altitude=0)


def test_a_workout_with_both_marks_is_in_both_counts() -> None:
    both = workout(TODAY, hot=True, at_altitude=True)
    neither = workout(TODAY)

    assert count_ending([both, neither], TODAY, 14) == Marked(hot=1, at_altitude=1)
    assert (both.marked, neither.marked) == (True, False)
    assert (workout(TODAY, hot=True).marked, workout(TODAY, at_altitude=True).marked) == (
        True,
        True,
    )


def test_each_week_has_the_marks_of_its_own_days() -> None:
    weeks = weeks_ending(TODAY, 3)
    monday = weeks[1].first_day
    workouts = [
        workout(monday, hot=True),
        workout(weeks[1].last_day, hot=True, at_altitude=True),
        workout(weeks[2].first_day, at_altitude=True),
        workout(weeks[0].first_day - timedelta(days=1), hot=True),
        workout(monday),
    ]

    marked = marked_by_week(weeks, iter(workouts))

    assert marked == [Marked(0, 0), Marked(2, 1), Marked(0, 1)]
    assert added_up(iter(marked)) == Marked(2, 2)
    assert added_up([]) == Marked(0, 0)


def test_the_sentences() -> None:
    assert CONDITIONS_NOTE == (
        "A record of the conditions you trained in."
        " It is not advice on training in heat or at altitude."
    )
    assert HEART_RATE_IN_CONDITIONS == (
        "Heart rate reads higher in heat and at altitude,"
        " so this view counts the work as harder than it was."
    )
    assert AFTER_ALTITUDE == "The day before held a session marked at altitude."
