"""What each week adds up to by sport, and its four weeks (spec 4.3). Every number is made up."""

import math
from collections.abc import Sequence
from dataclasses import replace
from datetime import date, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.athlete import week as calendar_week
from app.athlete.load import Brought
from app.athlete.volume import (
    FOUR,
    IN_ORDER,
    Amount,
    Averaged,
    Done,
    by_week,
    four_weeks,
    sports_present,
)
from app.athlete.week import Week, summarize, weeks_ending

# A week in the middle of November 2026, and the four that end with it.
MONDAY = date(2026, 11, 23)
SUNDAY = date(2026, 11, 29)
WEEK = Week(first_day=MONDAY, last_day=SUNDAY)
FOUR_WEEKS = weeks_ending(MONDAY, 4)

NOTHING = Amount(activities=0, seconds=0, load=0.0)


def done(
    day: date,
    sport: str = "bike",
    *,
    seconds: int | None = 3600,
    load: float | None = None,
    strength: bool = False,
) -> Done:
    brought = None if load is None else Brought(load=load, source="ours")
    return Done(day=day, sport=sport, strength=strength, seconds=seconds, brought=brought)


# --- a week -----------------------------------------------------------------------------------


def test_a_week_adds_up_its_activities_by_sport() -> None:
    (volume,) = by_week(
        [WEEK],
        [
            done(MONDAY, "bike", seconds=3600, load=50.0),
            done(SUNDAY, "run", seconds=1800, load=30.5),
        ],
    )

    assert volume.week == WEEK
    assert volume.total == Amount(activities=2, seconds=5400, load=80.5)
    assert volume.by_sport == {
        "bike": Amount(activities=1, seconds=3600, load=50.0),
        "run": Amount(activities=1, seconds=1800, load=30.5),
        "swim": NOTHING,
        "strength": NOTHING,
        "other": NOTHING,
    }
    assert tuple(volume.by_sport) == IN_ORDER


def test_each_activity_is_in_its_own_week() -> None:
    before, week = by_week(
        weeks_ending(MONDAY, 2),
        [
            done(MONDAY - timedelta(days=1), load=10.0),
            done(MONDAY, load=20.0),
            done(SUNDAY, load=40.0),
        ],
    )

    assert before.total == Amount(activities=1, seconds=3600, load=10.0)
    assert week.total == Amount(activities=2, seconds=7200, load=60.0)


def test_an_activity_with_no_time_counts_and_adds_no_seconds() -> None:
    (volume,) = by_week([WEEK], [done(MONDAY, "swim", seconds=None, load=12.0)])

    assert volume.total == Amount(activities=1, seconds=0, load=12.0)
    assert volume.by_sport["swim"] == Amount(activities=1, seconds=0, load=12.0)


def test_an_activity_with_no_load_adds_none() -> None:
    (volume,) = by_week([WEEK], [done(MONDAY, load=None), done(SUNDAY, load=20.0)])

    assert volume.total == Amount(activities=2, seconds=7200, load=20.0)


def test_a_week_with_nothing_is_zeros_and_is_still_listed() -> None:
    volumes = by_week(FOUR_WEEKS, [done(MONDAY, load=20.0)])

    assert [volume.week for volume in volumes] == FOUR_WEEKS
    assert [volume.total for volume in volumes[:3]] == [NOTHING] * 3
    assert volumes[0].by_sport == dict.fromkeys(IN_ORDER, NOTHING)


def test_a_day_outside_the_weeks_is_left_out() -> None:
    (volume,) = by_week(
        [WEEK], [done(MONDAY - timedelta(days=1)), done(SUNDAY + timedelta(days=1))]
    )

    assert volume.total == NOTHING


def test_a_sport_that_is_none_of_the_three_counts_as_other() -> None:
    (volume,) = by_week([WEEK], [done(MONDAY, "rowing", load=15.0), done(MONDAY, "other")])

    assert volume.by_sport["other"] == Amount(activities=2, seconds=7200, load=15.0)


def test_strength_is_taken_out_of_the_other_sports() -> None:
    (volume,) = by_week(
        [WEEK],
        [
            done(MONDAY, "other", seconds=2700, load=14.5, strength=True),
            done(MONDAY, "other", seconds=1800, load=11.0),
        ],
    )

    assert volume.by_sport["strength"] == Amount(activities=1, seconds=2700, load=14.5)
    assert volume.by_sport["other"] == Amount(activities=1, seconds=1800, load=11.0)
    assert volume.total == Amount(activities=2, seconds=4500, load=25.5)
    assert sports_present([volume]) == ["strength", "other"]


def test_the_total_is_summarize_s() -> None:
    # Added one after the other, these loads do not give what `math.fsum` gives.
    loads = [0.1, 0.2, 0.3] * 4
    assert _one_by_one(loads) != math.fsum(loads)
    activities = [done(MONDAY, load=load) for load in loads]

    (volume,) = by_week([WEEK], activities)

    summary = summarize(
        WEEK,
        [calendar_week.Done(seconds=one.seconds, brought=one.brought) for one in activities],
        {},
    )
    assert volume.total == Amount(
        activities=summary.activities, seconds=summary.seconds, load=summary.load
    )


def _one_by_one(loads: Sequence[float]) -> float:
    total = 0.0
    for load in loads:
        total += load
    return total


# --- four weeks -------------------------------------------------------------------------------


def test_four_weeks_average_per_week() -> None:
    first, _, third, fourth = (week.first_day for week in FOUR_WEEKS)
    volumes = by_week(
        FOUR_WEEKS,
        [
            done(first, "bike", seconds=3600, load=10.0),
            done(third, "run", seconds=1801, load=20.0),
            done(fourth, "bike", seconds=1, load=5.0),
        ],
    )

    average = four_weeks(volumes, 3)

    # (3600 + 0 + 1801 + 1 + 2) // 4 = 5404 // 4; (10 + 0 + 20 + 5) / 4.
    assert average.total == Averaged(seconds=1351, load=8.75)
    # Bike (3601 + 2) // 4 = 900 and 15 / 4; run (1801 + 2) // 4 = 450 and 20 / 4.
    assert average.by_sport == {
        "bike": Averaged(seconds=900, load=3.75),
        "run": Averaged(seconds=450, load=5.0),
        "swim": Averaged(seconds=0, load=0.0),
        "strength": Averaged(seconds=0, load=0.0),
        "other": Averaged(seconds=0, load=0.0),
    }


def test_half_a_second_goes_up() -> None:
    volumes = by_week(FOUR_WEEKS, [done(MONDAY, seconds=2)])

    # 2 / 4 is half a second.
    assert four_weeks(volumes, 3).total.seconds == 1


def test_the_load_of_four_weeks_is_the_sum_of_every_load_and_not_of_the_weeks_sums() -> None:
    # The weeks' sums, each rounded, do not add up to what the eight loads add up to.
    loads = [[0.1, 0.1], [0.1, 0.3], [0.1, 0.1], [0.1, 0.3]]
    every = [load for week in loads for load in week]
    assert math.fsum(math.fsum(week) for week in loads) != math.fsum(every)
    volumes = by_week(
        FOUR_WEEKS,
        [
            done(week.first_day, load=load)
            for week, its in zip(FOUR_WEEKS, loads, strict=True)
            for load in its
        ],
    )

    average = four_weeks(volumes, 3)

    assert average.total.load == math.fsum(every) / FOUR
    assert average.by_sport["bike"].load == math.fsum(every) / FOUR


def test_four_weeks_are_the_week_and_the_three_before_it() -> None:
    weeks = weeks_ending(MONDAY, 6)
    volumes = by_week(weeks, [done(week.first_day, load=2.0**n) for n, week in enumerate(weeks)])

    # Weeks 1 to 4 of 0 to 5: (2 + 4 + 8 + 16) / 4.
    assert four_weeks(volumes, 4).total.load == 7.5


def test_four_weeks_need_three_weeks_before() -> None:
    volumes = by_week(FOUR_WEEKS, [])

    with pytest.raises(ValueError, match="three weeks before"):
        four_weeks(volumes, 2)


# --- which sports there are -------------------------------------------------------------------


def test_sports_present_are_in_order_and_only_those_with_an_activity() -> None:
    volumes = by_week(
        FOUR_WEEKS,
        [
            # With no time and no load it is still an activity.
            done(SUNDAY, "swim", seconds=None),
            done(FOUR_WEEKS[0].first_day, "bike"),
        ],
    )

    assert sports_present(volumes) == ["bike", "swim"]
    assert sports_present([]) == []


# --- whatever the activities ------------------------------------------------------------------

_activities = st.lists(
    st.builds(
        Done,
        day=st.dates(FOUR_WEEKS[0].first_day - timedelta(days=3), SUNDAY + timedelta(days=3)),
        sport=st.sampled_from(["bike", "run", "swim", "other", "rowing"]),
        strength=st.booleans(),
        seconds=st.none() | st.integers(0, 6 * 3600),
        brought=st.none()
        | st.builds(
            Brought,
            # 0, or a load of at least 1, in tenths.
            load=st.just(0.0) | st.integers(10, 3000).map(lambda tenths: tenths / 10),
            source=st.sampled_from(["ours", "intervals"]),
        ),
    ),
    max_size=20,
)


@given(activities=_activities, data=st.data())
def test_the_sports_add_up_to_the_week_in_whatever_order_the_activities_come(
    activities: list[Done], data: st.DataObject
) -> None:
    volumes = by_week(FOUR_WEEKS, activities)

    for volume in volumes:
        sports = volume.by_sport.values()
        assert sum(one.activities for one in sports) == volume.total.activities
        assert sum(one.seconds for one in sports) == volume.total.seconds
    again = by_week(FOUR_WEEKS, data.draw(st.permutations(activities)))
    assert again == volumes
    assert four_weeks(again, 3) == four_weeks(volumes, 3)


@given(activities=_activities)
def test_telling_strength_apart_only_splits_the_other_sports(activities: list[Done]) -> None:
    """The totals and the three sports are what they are with no strength named, and strength
    and the rest add up to what the other sports were."""
    named = by_week(FOUR_WEEKS, activities)
    unnamed = by_week(FOUR_WEEKS, [replace(one, strength=False) for one in activities])

    for with_it, without in zip(named, unnamed, strict=True):
        assert with_it.total == without.total
        for sport in ("bike", "run", "swim"):
            assert with_it.by_sport[sport] == without.by_sport[sport]
        strength, rest, was = (
            with_it.by_sport["strength"],
            with_it.by_sport["other"],
            without.by_sport["other"],
        )
        assert without.by_sport["strength"] == NOTHING
        assert strength.activities + rest.activities == was.activities
        assert strength.seconds + rest.seconds == was.seconds
        assert strength.load + rest.load == pytest.approx(was.load)
    assert four_weeks(named, 3).total == four_weeks(unnamed, 3).total
