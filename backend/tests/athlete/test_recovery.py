"""Recovery signals and readiness (spec 8.7; step 4 of stage 4). Every wellness day is made up.

The history most tests start from, by days before today (Thursday 26 November 2026), so
that each baseline and band is worked out by hand:

- Resting heart rate, 33 values in the 60 days before today: 51 on days 1 to 3, 50 on
  days 10 to 37 (28 values), 45 on day 40 and 52 on day 41. Their deviations from 50 are
  +1 three times, -5 and +2: they add up to 0, so the mean is 50, and their squares add
  up to 3 + 25 + 4 = 32, so the sample variance is 32 / (33 - 1) = 1 and the deviation 1.
  The band's top is 51.
- HRV, read as its logarithm, the same with a unit of 0.125 below 4.0 instead of 1 above
  50: ln HRV 3.875 on days 1 to 3, 4.0 on days 10 to 37, 4.625 on day 40 and 3.75 on day
  41. Mean 4.0, deviation 0.125, the band's bottom 3.875. Every value is a power of two
  apart, so the arithmetic is exact (a test checks that the logarithm gives them back).
- Sleep, 8 hours (28,800 s) on days 1 to 30: mean 28,800; a night is flagged below
  28,800 - 5,400 = 23,400.

The recent mean is of days 0 to 6, of which days 0 to 3 have values. Today's own values
by default: HRV 4.0, so its mean is (4.0 + 3 x 3.875) / 4 = 3.90625, fine; resting heart
rate 50, so (50 + 3 x 51) / 4 = 50.75, fine; sleep 28,800, fine.
"""

import math
from collections.abc import Mapping
from datetime import date, timedelta

import pytest

from app.athlete.recovery import (
    BASELINE_DAYS,
    FLAG_SENTENCES,
    LABEL,
    STATE_SENTENCES,
    Readiness,
    Wellness,
    first_day_needed,
    readiness,
)

TODAY = date(2026, 11, 26)

Values = dict[str, float | None]


def ago(days: int) -> date:
    return TODAY - timedelta(days=days)


def ln(x: float) -> float:
    """An HRV whose logarithm is `x`."""
    return math.exp(x)


def history() -> dict[int, Values]:
    """The history of the module's docstring, by days before today, today included."""
    days: dict[int, Values] = {}

    def put(day: int, **values: float | None) -> None:
        days.setdefault(day, {}).update(values)

    for day in (1, 2, 3):
        put(day, resting_hr=51, hrv=ln(3.875))
    for day in range(10, 38):
        put(day, resting_hr=50, hrv=ln(4.0))
    put(40, resting_hr=45, hrv=ln(4.625))
    put(41, resting_hr=52, hrv=ln(3.75))
    for day in range(1, 31):
        put(day, sleep_seconds=28_800)
    put(0, hrv=ln(4.0), resting_hr=50, sleep_seconds=28_800)
    return days


def wellness(days: Mapping[int, Values]) -> list[Wellness]:
    return [
        Wellness(
            day=ago(back),
            hrv=values.get("hrv"),
            resting_hr=values.get("resting_hr"),
            sleep_seconds=values.get("sleep_seconds"),
        )
        for back, values in days.items()
    ]


def judged(today: Values | None = None, others: Mapping[int, Values] | None = None) -> Readiness:
    """Readiness on today from `history`, today's values changed by `today` and any other
    day's, by days before today, by `others`."""
    days = history()
    if today is not None:
        days[0].update(today)
    for back, values in (others or {}).items():
        days.setdefault(back, {}).update(values)
    return readiness(wellness(days), TODAY)


def states(found: Readiness) -> dict[str, str]:
    return dict(found.signals)


def test_the_logarithms_of_the_made_up_hrv_are_exact() -> None:
    for x in (3.75, 3.875, 4.0, 4.625):
        assert math.log(ln(x)) == x


# --- each signal ------------------------------------------------------------------------------


def test_with_every_signal_fine_readiness_is_green() -> None:
    found = judged()
    assert found == Readiness(
        state="green",
        day=TODAY,
        of_today=True,
        signals=(("hrv", "fine"), ("resting_hr", "fine"), ("sleep", "fine")),
        sentence="No signal outside your usual range.",
        label="Decision support, not a medical judgment.",
    )


def test_hrv_just_at_the_bottom_of_its_band_is_not_flagged() -> None:
    # (3.875 + 3 x 3.875) / 4 = 3.875, the band's bottom: not below it.
    assert states(judged({"hrv": ln(3.875)}))["hrv"] == "fine"


def test_hrv_just_below_its_band_is_flagged() -> None:
    # (3.75 + 3 x 3.875) / 4 = 3.84375 < 3.875.
    found = judged({"hrv": ln(3.75)})
    assert states(found) == {"hrv": "flagged", "resting_hr": "fine", "sleep": "fine"}
    assert (found.state, found.sentence) == ("amber", "HRV below your usual range.")


def test_resting_hr_just_at_the_top_of_its_band_is_not_flagged() -> None:
    # (51 + 3 x 51) / 4 = 51, the band's top: not above it.
    assert states(judged({"resting_hr": 51}))["resting_hr"] == "fine"


def test_resting_hr_just_above_its_band_is_flagged() -> None:
    # (52 + 3 x 51) / 4 = 51.25 > 51.
    found = judged({"resting_hr": 52})
    assert states(found) == {"hrv": "fine", "resting_hr": "flagged", "sleep": "fine"}
    assert (found.state, found.sentence) == (
        "amber",
        "Resting heart rate above your usual range.",
    )


def test_a_night_exactly_90_minutes_below_the_usual_is_not_flagged() -> None:
    assert states(judged({"sleep_seconds": 23_400}))["sleep"] == "fine"


def test_a_night_more_than_90_minutes_below_the_usual_is_flagged() -> None:
    found = judged({"sleep_seconds": 23_399})
    assert states(found) == {"hrv": "fine", "resting_hr": "fine", "sleep": "flagged"}
    assert (found.state, found.sentence) == (
        "amber",
        "Last night's sleep more than 90 minutes below your usual.",
    )


def test_sleep_reads_only_the_30_days_before_the_day_judged() -> None:
    # Nights of 4 hours on days 31 to 60 would pull a 60-day mean down to 6 hours, and
    # 23,399 would no longer be 90 minutes below it.
    longer: dict[int, Values] = {
        day: {"sleep_seconds": 14_400} for day in range(31, BASELINE_DAYS + 1)
    }
    assert states(judged({"sleep_seconds": 23_399}, longer))["sleep"] == "flagged"


def test_hrv_and_resting_hr_read_only_the_60_days_before_the_day_judged() -> None:
    # Day 61 is outside: a value there that would move the band changes nothing.
    found = judged({"resting_hr": 52, "hrv": ln(3.75)}, {61: {"resting_hr": 80, "hrv": ln(1.0)}})
    assert states(found)["resting_hr"] == "flagged"
    assert states(found)["hrv"] == "flagged"


# --- not enough data --------------------------------------------------------------------------


def far_above(baseline_values: int) -> Readiness:
    """Resting heart rate of 60 on days 0 to 3, and baseline values of 49 and 51 by turns
    from day 7 back, so that the baseline holds `baseline_values` values with days 1 to 3.

    With 21: 3 x 60 and 18 others averaging 50 give a mean of (180 + 900) / 21 = 51.4 and a
    deviation of about 3.7, so a top near 55, and a recent mean of 60 is far above it."""
    days: dict[int, Values] = {day: {"resting_hr": 60} for day in range(4)}
    for number in range(baseline_values - 3):
        days[7 + number] = {"resting_hr": 49 if number % 2 == 0 else 51}
    return readiness(wellness(days), TODAY)


def test_a_baseline_of_20_values_is_not_enough() -> None:
    found = far_above(20)
    assert states(found)["resting_hr"] == "not_enough_data"
    assert (found.state, found.sentence) == (
        "not_enough_data",
        "Not enough data yet: a signal needs 21 days.",
    )


def test_a_baseline_of_21_values_is_enough() -> None:
    found = far_above(21)
    assert states(found)["resting_hr"] == "flagged"
    assert found.state == "amber"


def recent(values: int) -> Readiness:
    """Resting heart rate of 60 on the last `values` days of the seven, today first, and 49
    and 51 by turns on days 7 to 46. With four, the baseline is 3 x 60 and those 40: mean
    about 50.7, deviation about 2.8, a top near 53.5, and a recent mean of 60 above it."""
    days: dict[int, Values] = {day: {"resting_hr": 60} for day in range(values)}
    for day in range(7, 47):
        days[day] = {"resting_hr": 49 if day % 2 == 0 else 51}
    return readiness(wellness(days), TODAY)


def test_three_values_in_the_seven_days_are_not_enough() -> None:
    assert states(recent(3))["resting_hr"] == "not_enough_data"


def test_four_values_in_the_seven_days_are_enough() -> None:
    assert states(recent(4))["resting_hr"] == "flagged"


def test_a_baseline_with_no_deviation_never_flags() -> None:
    # 50 on days 4 to 40 and 60 today: the four recent values are days 0, 4, 5 and 6
    # (mean 52.5), and the baseline is 50 alone, so its deviation is 0.
    days: dict[int, Values] = {day: {"resting_hr": 50} for day in range(4, 41)}
    days[0] = {"resting_hr": 60}
    found = readiness(wellness(days), TODAY)
    assert states(found)["resting_hr"] == "not_enough_data"
    assert found.state == "not_enough_data"


def test_a_day_judged_with_no_sleep_has_sleep_not_enough_data() -> None:
    found = judged({"sleep_seconds": None})
    assert states(found) == {"hrv": "fine", "resting_hr": "fine", "sleep": "not_enough_data"}
    assert found.state == "green"


def test_with_no_signal_judged_readiness_is_not_enough_data() -> None:
    # Ten days of everything: no baseline reaches 21 values.
    days: dict[int, Values] = {
        day: {"hrv": ln(4.0), "resting_hr": 50, "sleep_seconds": 28_800} for day in range(10)
    }
    found = readiness(wellness(days), TODAY)
    assert found == Readiness(
        state="not_enough_data",
        day=TODAY,
        of_today=True,
        signals=(
            ("hrv", "not_enough_data"),
            ("resting_hr", "not_enough_data"),
            ("sleep", "not_enough_data"),
        ),
        sentence="Not enough data yet: a signal needs 21 days.",
        label=LABEL,
    )


def test_one_signal_judged_and_fine_is_green() -> None:
    # Without today's HRV its recent mean is of days 1 to 3 alone: 3 values, not enough.
    found = judged({"hrv": None, "sleep_seconds": None})
    assert states(found) == {
        "hrv": "not_enough_data",
        "resting_hr": "fine",
        "sleep": "not_enough_data",
    }
    assert (found.state, found.sentence) == ("green", "No signal outside your usual range.")


# --- missing days and values ------------------------------------------------------------------


def test_missing_days_and_values_are_left_out_never_counted_as_zero() -> None:
    # Rows with no value on the days the history leaves empty change nothing.
    empty: dict[int, Values] = {day: {} for day in (4, 5, 6, 7, 8, 9, 38, 39, *range(42, 61))}
    assert judged({"resting_hr": 52}, empty) == judged({"resting_hr": 52})
    assert judged({"resting_hr": 51}, empty) == judged({"resting_hr": 51})


def test_an_hrv_of_zero_or_below_is_no_value() -> None:
    nothing: dict[int, Values] = {day: {"hrv": 0.0} for day in (4, 5, 6, 7, 8, 9)}
    nothing |= {day: {"hrv": -1.0} for day in (38, 39, 42, 43)}
    assert judged({"hrv": ln(3.875)}, nothing) == judged({"hrv": ln(3.875)})
    assert judged({"hrv": ln(3.75)}, nothing) == judged({"hrv": ln(3.75)})


# --- readiness --------------------------------------------------------------------------------


def test_sleep_with_hrv_is_amber_both_sentences_in_order() -> None:
    found = judged({"hrv": ln(3.75), "sleep_seconds": 20_000})
    assert found.state == "amber"
    assert found.sentence == (
        "HRV below your usual range. Last night's sleep more than 90 minutes below your usual."
    )


def test_sleep_with_resting_hr_is_amber() -> None:
    found = judged({"resting_hr": 52, "sleep_seconds": 20_000})
    assert found.state == "amber"
    assert found.sentence == (
        "Resting heart rate above your usual range."
        " Last night's sleep more than 90 minutes below your usual."
    )


def test_hrv_with_resting_hr_is_red() -> None:
    found = judged({"hrv": ln(3.75), "resting_hr": 52})
    assert states(found) == {"hrv": "flagged", "resting_hr": "flagged", "sleep": "fine"}
    assert found.state == "red"
    assert found.sentence == (
        "HRV below your usual range. Resting heart rate above your usual range."
    )


def test_all_three_flagged_is_red_with_three_sentences_in_order() -> None:
    found = judged({"hrv": ln(3.75), "resting_hr": 52, "sleep_seconds": 20_000})
    assert found.state == "red"
    assert found.sentence == " ".join(
        [
            "HRV below your usual range.",
            "Resting heart rate above your usual range.",
            "Last night's sleep more than 90 minutes below your usual.",
        ]
    )


def test_a_flag_three_days_running_stays_amber() -> None:
    """The spec's "any flag on three consecutive days" was dropped by the athlete on
    2026-12-16: resting heart rate flagged on three days in a row stays amber.

    60 on days 0 to 5, 49 and 51 by turns on days 10 to 60. On the third day of the three
    (today) the baseline holds 5 values of 60 and 51 near 50: mean about 50.9 and deviation
    about 3.0, so a top near 54 and a recent mean of 60 above it; the days before, likewise.
    """
    days: dict[int, Values] = {day: {"resting_hr": 60} for day in range(6)}
    for day in range(10, 61):
        days[day] = {"resting_hr": 49 if day % 2 == 0 else 51}
    for back in (2, 1, 0):
        found = readiness(wellness(days), ago(back))
        assert states(found)["resting_hr"] == "flagged"
        assert found.state == "amber"


# --- the day judged ---------------------------------------------------------------------------


def test_without_todays_data_yesterday_is_judged() -> None:
    days = history()
    del days[0]
    found = readiness(wellness(days), TODAY)
    assert (found.day, found.of_today) == (ago(1), False)
    # Yesterday's own windows: its recent days are 1 to 3 (three values of resting heart
    # rate and HRV), not enough; its night is 8 hours against its 30 days before.
    assert states(found) == {
        "hrv": "not_enough_data",
        "resting_hr": "not_enough_data",
        "sleep": "fine",
    }


def test_a_today_with_no_value_is_no_data_for_today() -> None:
    days = history()
    days[0] = {"hrv": 0.0, "resting_hr": None, "sleep_seconds": None}
    assert readiness(wellness(days), TODAY).day == ago(1)


def test_with_neither_today_nor_yesterday_there_is_no_recent_data() -> None:
    days = history()
    del days[0]
    del days[1]
    found = readiness(wellness(days), TODAY)
    assert found == Readiness(
        state="no_recent_data",
        day=None,
        of_today=False,
        signals=(
            ("hrv", "not_enough_data"),
            ("resting_hr", "not_enough_data"),
            ("sleep", "not_enough_data"),
        ),
        sentence="No wellness data for today or yesterday.",
        label=LABEL,
    )


def test_no_day_at_all_is_no_recent_data() -> None:
    assert readiness([], TODAY).state == "no_recent_data"


def test_a_day_after_today_is_never_read() -> None:
    days = history()
    del days[0]
    found = readiness([*wellness(days), Wellness(TODAY + timedelta(days=1), 50.0, 50, 1)], TODAY)
    assert found.day == ago(1)


def test_the_read_reaches_the_baseline_of_yesterday() -> None:
    assert first_day_needed(TODAY) == ago(61)


# --- the sentences ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("key", "sentence"),
    [
        ("green", "No signal outside your usual range."),
        ("not_enough_data", "Not enough data yet: a signal needs 21 days."),
        ("no_recent_data", "No wellness data for today or yesterday."),
    ],
)
def test_each_state_has_its_sentence(key: str, sentence: str) -> None:
    assert {str(state): one for state, one in STATE_SENTENCES.items()}[key] == sentence


def test_each_flag_has_its_sentence() -> None:
    assert dict(FLAG_SENTENCES) == {
        "hrv": "HRV below your usual range.",
        "resting_hr": "Resting heart rate above your usual range.",
        "sleep": "Last night's sleep more than 90 minutes below your usual.",
    }
    assert LABEL == "Decision support, not a medical judgment."
