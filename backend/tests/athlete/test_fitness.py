"""Daily load, fitness, fatigue and form (spec 8.6).

Expected values are worked out from the formula, written out in each test.
None comes from the code under test, and none from a real athlete.
"""

import math
from datetime import date, timedelta

import pytest

from app.athlete.fitness import ALL_SPORTS, ActivityLoad, Day, daily_series, ramp

MONDAY = date(2026, 11, 2)
# What one day adds: 1 - e^(-1/42) of the gap to fitness, 1 - e^(-1/7) to fatigue.
FITNESS_STEP = 1 - math.exp(-1 / 42)
FATIGUE_STEP = 1 - math.exp(-1 / 7)


def activity(
    day_number: int, load: float, sport: str = "bike", type: str = "VirtualRide"
) -> ActivityLoad:
    return ActivityLoad(day=MONDAY + timedelta(days=day_number), sport=sport, type=type, load=load)


def series(activities: list[ActivityLoad], days: int, sport: str = ALL_SPORTS) -> list[Day]:
    """The series of one sport over `days` days starting on MONDAY."""
    everything = daily_series(activities, last_day=MONDAY + timedelta(days=days - 1))
    return [day for day in everything if day.sport == sport]


# --- one series ---------------------------------------------------------------------------


def test_the_first_day_moves_from_zero_toward_its_load() -> None:
    (first,) = series([activity(0, 100)], days=1)

    assert first.day == MONDAY
    assert first.load == 100
    assert first.fitness == pytest.approx(100 * FITNESS_STEP)  # 2.35
    assert first.fatigue == pytest.approx(100 * FATIGUE_STEP)  # 13.31
    assert first.fitness == pytest.approx(2.353, abs=0.001)
    assert first.fatigue == pytest.approx(13.312, abs=0.001)


def test_a_day_without_activity_has_no_load_and_both_fade() -> None:
    _, rest_day = series([activity(0, 100)], days=2)

    assert rest_day.load == 0
    assert rest_day.fitness == pytest.approx(100 * FITNESS_STEP * math.exp(-1 / 42))
    assert rest_day.fatigue == pytest.approx(100 * FATIGUE_STEP * math.exp(-1 / 7))


def test_the_same_load_every_day_closes_the_gap_by_one_over_e_in_42_and_7_days() -> None:
    days = series([activity(number, 100) for number in range(42)], days=42)

    # After n days at a steady load L, each sits at L x (1 - e^(-n / its days)).
    assert days[41].fitness == pytest.approx(100 * (1 - math.exp(-1)))  # 63.2 after 42 days
    assert days[6].fatigue == pytest.approx(100 * (1 - math.exp(-1)))  # the same after 7
    assert days[41].fatigue == pytest.approx(100 * (1 - math.exp(-6)))  # nearly all the way


def test_form_is_fitness_minus_fatigue_of_the_same_day() -> None:
    days = series([activity(0, 100), activity(1, 100)], days=10)

    assert all(day.form == pytest.approx(day.fitness - day.fatigue) for day in days)
    # Tired right after two hard days.
    assert days[1].form < 0
    assert days[9].form > days[1].form


def test_there_is_a_row_for_every_day_from_the_first_activity_to_the_last_day() -> None:
    days = series([activity(3, 50), activity(5, 80)], days=10)

    assert [day.day for day in days] == [MONDAY + timedelta(days=n) for n in range(3, 10)]


def test_activities_on_one_day_add_up() -> None:
    (day,) = series([activity(0, 60), activity(0, 40, sport="swim", type="Swim")], days=1)

    assert day.load == 100
    assert day.fitness == pytest.approx(100 * FITNESS_STEP)


def test_the_order_activities_come_in_does_not_matter() -> None:
    activities = [activity(0, 60), activity(2, 90, "run", "Run"), activity(2, 30), activity(5, 10)]
    last_day = MONDAY + timedelta(days=8)

    forwards = daily_series(activities, last_day=last_day)
    backwards = daily_series(reversed(activities), last_day=last_day)

    assert forwards == backwards


def test_no_activities_no_series() -> None:
    assert daily_series([], last_day=MONDAY) == []


def test_an_activity_after_the_last_day_is_left_out() -> None:
    days = series([activity(0, 100), activity(5, 500)], days=3)

    assert [day.load for day in days] == [100, 0, 0]


def test_a_last_day_before_the_first_activity_gives_no_series() -> None:
    assert daily_series([activity(5, 100)], last_day=MONDAY) == []


# --- per sport and combined -------------------------------------------------------------------


def test_each_sport_has_its_own_series_next_to_the_combined_one() -> None:
    activities = [activity(0, 60), activity(1, 40, sport="swim", type="Swim")]
    everything = daily_series(activities, last_day=MONDAY + timedelta(days=1))

    assert {day.sport for day in everything} == {ALL_SPORTS, "bike", "swim"}
    loads = {(day.sport, day.day): day.load for day in everything}
    assert loads == {
        (ALL_SPORTS, MONDAY): 60,
        (ALL_SPORTS, MONDAY + timedelta(days=1)): 40,
        ("bike", MONDAY): 60,
        ("bike", MONDAY + timedelta(days=1)): 0,
        # Every series starts on the same day, the first activity of all.
        ("swim", MONDAY): 0,
        ("swim", MONDAY + timedelta(days=1)): 40,
    }


def test_a_sport_first_done_after_the_last_day_has_no_series_yet() -> None:
    activities = [activity(0, 60), activity(5, 40, sport="swim", type="Swim")]

    everything = daily_series(activities, last_day=MONDAY + timedelta(days=2))

    assert {day.sport for day in everything} == {ALL_SPORTS, "bike"}


def test_the_sports_add_up_to_the_combined_series() -> None:
    activities = [
        activity(0, 60),
        activity(0, 25, sport="run", type="Run"),
        activity(2, 40, sport="swim", type="Swim"),
        activity(3, 80),
    ]
    everything = daily_series(activities, last_day=MONDAY + timedelta(days=20))

    for number in range(21):
        day = MONDAY + timedelta(days=number)
        combined = next(d for d in everything if d.sport == ALL_SPORTS and d.day == day)
        sports = [d for d in everything if d.sport != ALL_SPORTS and d.day == day]
        # The formula is linear, so what holds for the loads holds for the rest.
        assert combined.load == pytest.approx(sum(d.load for d in sports))
        assert combined.fitness == pytest.approx(sum(d.fitness for d in sports))
        assert combined.fatigue == pytest.approx(sum(d.fatigue for d in sports))


# --- strength work ----------------------------------------------------------------------------


def test_weight_training_tires_but_does_not_count_toward_fitness() -> None:
    (day,) = series([activity(0, 50, sport="other", type="WeightTraining")], days=1)

    assert day.load == 50
    assert day.fitness_load == 0
    assert day.fitness == 0
    assert day.fatigue == pytest.approx(50 * FATIGUE_STEP)
    assert day.form == pytest.approx(-50 * FATIGUE_STEP)


def test_other_activities_count_toward_both() -> None:
    (day,) = series([activity(0, 50, sport="other", type="Pilates")], days=1)

    assert (day.load, day.fitness_load) == (50, 50)
    assert day.fitness == pytest.approx(50 * FITNESS_STEP)


def test_a_day_with_a_ride_and_weights_counts_the_ride_alone_toward_fitness() -> None:
    activities = [activity(0, 80), activity(0, 30, sport="other", type="WeightTraining")]

    (combined,) = series(activities, days=1)
    (other,) = series(activities, days=1, sport="other")

    assert (combined.load, combined.fitness_load) == (110, 80)
    assert combined.fitness == pytest.approx(80 * FITNESS_STEP)
    assert combined.fatigue == pytest.approx(110 * FATIGUE_STEP)
    assert (other.load, other.fitness_load, other.fitness) == (30, 0, 0)


# --- ramp ---------------------------------------------------------------------------------


def test_ramp_is_the_change_in_fitness_over_seven_days() -> None:
    values = [10.0, 11.0, 12.0, 13.0, 14.0, 15.0, 16.0, 18.0, 15.0]
    fitness = {MONDAY + timedelta(days=number): value for number, value in enumerate(values)}

    ramps = ramp(fitness)

    assert ramps[MONDAY + timedelta(days=7)] == 18.0 - 10.0
    assert ramps[MONDAY + timedelta(days=8)] == 15.0 - 11.0


def test_ramp_in_the_first_week_is_measured_against_zero() -> None:
    # Every series starts from zero on its first day, so before that day it stood at zero.
    fitness = {MONDAY: 2.0, MONDAY + timedelta(days=6): 9.5}

    assert ramp(fitness) == {MONDAY: 2.0, MONDAY + timedelta(days=6): 9.5}


def test_ramp_of_no_days_is_empty() -> None:
    assert ramp({}) == {}
