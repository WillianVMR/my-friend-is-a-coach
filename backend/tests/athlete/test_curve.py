"""The athlete's power curve: the best of the rides' curves (spec 8.2).

Every ride here is made up.
"""

from datetime import date, timedelta

from app.athlete.curve import BestEffort, RideCurve, best_efforts, windows

TODAY = date(2026, 11, 30)


def ride(days_ago: int, **best: float) -> RideCurve:
    """A ride `days_ago` days before TODAY, with its best watts by duration, as s5=..., s60=..."""
    return RideCurve(
        day=TODAY - timedelta(days=days_ago),
        best={int(name.removeprefix("s")): watts for name, watts in best.items()},
    )


# --- the best of the rides ------------------------------------------------------------------


def test_the_best_at_each_duration_is_the_highest_of_the_rides_with_its_day() -> None:
    rides = [ride(3, s5=700.0, s60=400.0), ride(10, s5=650.0, s60=420.0)]

    assert best_efforts(rides) == [
        BestEffort(seconds=5, watts=700.0, day=TODAY - timedelta(days=3)),
        BestEffort(seconds=60, watts=420.0, day=TODAY - timedelta(days=10)),
    ]


def test_a_duration_only_some_rides_reach_is_taken_from_those() -> None:
    rides = [ride(1, s5=600.0), ride(2, s5=500.0, s3600=210.0)]

    assert best_efforts(rides) == [
        BestEffort(seconds=5, watts=600.0, day=TODAY - timedelta(days=1)),
        BestEffort(seconds=3600, watts=210.0, day=TODAY - timedelta(days=2)),
    ]


def test_durations_come_shortest_first_whatever_order_the_rides_have_them_in() -> None:
    efforts = best_efforts([ride(1, s300=300.0, s5=600.0), ride(2, s60=400.0)])

    assert [effort.seconds for effort in efforts] == [5, 60, 300]


def test_when_two_rides_tie_the_later_one_holds_the_best() -> None:
    earlier, later = ride(20, s60=400.0), ride(4, s60=400.0)

    for rides in ([earlier, later], [later, earlier]):
        assert best_efforts(rides) == [
            BestEffort(seconds=60, watts=400.0, day=TODAY - timedelta(days=4))
        ]


def test_no_rides_no_curve() -> None:
    assert best_efforts([]) == []


# --- the periods the curve is shown for -------------------------------------------------------


def test_the_last_90_days_end_today_and_the_90_before_end_where_they_start() -> None:
    last, previous, all_time = windows(TODAY)

    assert (last.name, previous.name, all_time.name) == (
        "last_90_days",
        "previous_90_days",
        "all_time",
    )
    assert (last.first_day, last.last_day) == (TODAY - timedelta(days=89), TODAY)
    assert (previous.first_day, previous.last_day) == (
        TODAY - timedelta(days=179),
        TODAY - timedelta(days=90),
    )
    assert (all_time.first_day, all_time.last_day) == (None, None)


def test_a_day_belongs_to_the_periods_that_hold_it() -> None:
    last, previous, all_time = windows(TODAY)

    def holding(days_ago: int) -> list[str]:
        day = TODAY - timedelta(days=days_ago)
        return [window.name for window in (last, previous, all_time) if window.holds(day)]

    assert holding(0) == ["last_90_days", "all_time"]
    assert holding(89) == ["last_90_days", "all_time"]
    assert holding(90) == ["previous_90_days", "all_time"]
    assert holding(179) == ["previous_90_days", "all_time"]
    assert holding(180) == ["all_time"]
