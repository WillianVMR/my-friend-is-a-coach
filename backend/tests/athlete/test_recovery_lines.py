"""The lines the recovery signals are judged by (spec 8.7), by hand and as properties. Every
wellness day is made up; the history and its bands are `tests.athlete.test_recovery`'s."""

import math
import statistics
from collections.abc import Mapping
from datetime import date, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.athlete.recovery import (
    BAND_DEVIATIONS,
    BASELINE_DAYS,
    BASELINE_LEAST,
    RECENT_DAYS,
    RECENT_LEAST,
    SLEEP_BASELINE_DAYS,
    SLEEP_FLAGGED_ON_A_NIGHT,
    SLEEP_SHORTFALL_SECONDS,
    TOO_FEW_RECENT,
    BandedLines,
    Signal,
    SignalLines,
    SignalState,
    SleepLines,
    UsualRange,
    Wellness,
    first_day_read,
    lines_on,
    recorded_hrv,
    signal_states,
)
from tests.athlete.test_recovery import TODAY, Values, ago, history, ln, wellness


def lines(days: Mapping[int, Values]) -> SignalLines:
    """Today's lines, from values by days before today."""
    return lines_on({one.day: one for one in wellness(days)}, TODAY)


# --- by hand ----------------------------------------------------------------------------------


def test_the_lines_of_the_made_up_history() -> None:
    assert lines(history()) == SignalLines(
        hrv=BandedLines(recent=3.90625, usual=UsualRange(low=3.875, high=4.125)),
        resting_hr=BandedLines(recent=50.75, usual=UsualRange(low=49, high=51)),
        sleep=SleepLines(night=28_800, usual=28_800),
    )
    assert lines(history()).sleep.short_under == 23_400


def test_with_no_day_there_is_no_line() -> None:
    nothing = BandedLines(recent=None, usual=None)
    assert lines({}) == SignalLines(nothing, nothing, SleepLines(night=None, usual=None))
    assert lines({}).sleep.short_under is None


@pytest.mark.parametrize(("values", "drawn"), [(20, False), (21, True)])
def test_a_baseline_needs_21_values(values: int, drawn: bool) -> None:
    # 49 and 51 by turns, and nights of 8 hours, on the days before the seven.
    days: dict[int, Values] = {
        7 + number: {"resting_hr": 49 if number % 2 == 0 else 51, "sleep_seconds": 28_800}
        for number in range(values)
    }
    found = lines(days)
    assert (found.resting_hr.usual is not None, found.sleep.usual is not None) == (drawn, drawn)
    # No value in the seven days: the range stands without the recent mean.
    assert found.resting_hr.recent is None


@pytest.mark.parametrize(("values", "mean"), [(3, None), (4, 51.5)])
def test_a_recent_mean_needs_4_values(values: int, mean: float | None) -> None:
    # 50, 51, 52 and 53 on today and the days before: a mean without any baseline.
    found = lines({back: {"resting_hr": 50 + back} for back in range(values)}).resting_hr
    assert found == BandedLines(recent=mean, usual=None)


def test_a_baseline_with_no_deviation_has_no_range() -> None:
    found = lines({back: {"resting_hr": 50} for back in range(41)}).resting_hr
    assert found == BandedLines(recent=50, usual=None)


def test_a_missing_day_is_left_out_and_never_a_zero() -> None:
    found = lines({0: {"resting_hr": 50}, 2: {"resting_hr": 52}, 4: {}, 5: {"resting_hr": 54}})
    assert found.resting_hr.recent is None
    found = lines({0: {"resting_hr": 50}, 2: {"resting_hr": 52}, 4: {}, 5: {"resting_hr": 54}, 6: {
        "resting_hr": 56
    }})  # fmt: skip
    assert found.resting_hr.recent == 53


def test_an_hrv_of_zero_or_below_is_not_a_recorded_one() -> None:
    def day(hrv: float | None) -> Wellness:
        return Wellness(day=TODAY, hrv=hrv, resting_hr=None, sleep_seconds=None)

    assert [recorded_hrv(day(hrv)) for hrv in (None, 0.0, -1.0, 61.5)] == [None, None, None, 61.5]


def test_the_lines_of_a_day_read_from_the_start_of_its_longest_baseline() -> None:
    assert first_day_read(TODAY) == ago(60)
    # A value there is read, and one the day before is not.
    days = history()
    days[60] = {"resting_hr": 55}
    assert lines(days).resting_hr.usual != lines(history()).resting_hr.usual
    del days[60]
    days[61] = {"resting_hr": 55, "hrv": ln(1.0), "sleep_seconds": 1}
    assert lines(days) == lines(history())


def test_what_is_said_of_any_night_has_the_rules_own_numbers() -> None:
    assert (
        f"Sleep more than {SLEEP_SHORTFALL_SECONDS // 60} minutes below your usual."
    ) == SLEEP_FLAGGED_ON_A_NIGHT
    assert (
        f"Not enough nights for an average: it needs {RECENT_LEAST} of the {RECENT_DAYS}"
        " that end with this one."
    ) == TOO_FEW_RECENT


# --- properties -------------------------------------------------------------------------------

Drawn = tuple[list[float | None], list[float | None]]
# What each signal is on most days, and what its latest days may be: usual, or well apart.
HRV: Drawn = ([None, 0.0, 58.0, 60.0, 61.5, 62.5], [None, 42.0, 48.5, 60.0, 90.0])
RESTING_HR: Drawn = ([None, 48, 49, 50, 51], [None, 44, 50, 55, 58])
SLEEP: Drawn = (
    [None, 25_200, 27_013, 28_800, 30_600],
    [None, 14_400, 21_600, 23_399, 23_400, 28_800],
)
LATEST = 9


@st.composite
def drawn_days(draw: st.DrawFn) -> dict[date, Wellness]:
    """Up to 65 days up to today, the latest of each signal one or two values by turns."""

    def values(of: Drawn, length: int) -> list[float | None]:
        usual, apart = of
        few = draw(st.lists(st.sampled_from(apart), min_size=1, max_size=2))
        return [few[back % len(few)] for back in range(LATEST)] + draw(
            st.lists(st.sampled_from(usual), min_size=length - LATEST, max_size=length - LATEST)
        )

    length = draw(st.sampled_from([9, 30, 45, 65]))
    hrv, resting_hr, sleep = (values(of, length) for of in (HRV, RESTING_HR, SLEEP))
    present = draw(st.lists(st.integers(0, 9), min_size=length, max_size=length))
    return {
        ago(back): Wellness(ago(back), hrv[back], resting_hr[back], sleep[back])
        for back in range(length)
        if present[back] > 0
    }


def signal_states_before(
    by_day: Mapping[date, Wellness], judged: date
) -> dict[Signal, SignalState]:
    """`signal_states` as it was before it was judged from the lines, kept word for word but
    for its helpers standing inside it."""

    def value(day: Wellness | None, signal: Signal) -> float | None:
        if day is None:
            return None
        if signal == "hrv":
            return math.log(day.hrv) if day.hrv is not None and day.hrv > 0 else None
        if signal == "resting_hr":
            return day.resting_hr
        return day.sleep_seconds

    def values(signal: Signal, first: date, last: date) -> list[float]:
        days = (first + timedelta(days=offset) for offset in range((last - first).days + 1))
        found = (value(by_day.get(day), signal) for day in days)
        return [one for one in found if one is not None]

    def banded(baseline: list[float], recent: list[float], *, low: bool) -> SignalState:
        if len(baseline) < BASELINE_LEAST or len(recent) < RECENT_LEAST:
            return "not_enough_data"
        deviation = statistics.stdev(baseline)
        if not math.isfinite(deviation) or deviation <= 0:
            return "not_enough_data"
        mean = statistics.mean(baseline)
        now = statistics.mean(recent)
        if low:
            return "flagged" if now < mean - BAND_DEVIATIONS * deviation else "fine"
        return "flagged" if now > mean + BAND_DEVIATIONS * deviation else "fine"

    def slept(baseline: list[float], night: float | None) -> SignalState:
        if night is None or len(baseline) < BASELINE_LEAST:
            return "not_enough_data"
        return "flagged" if statistics.mean(baseline) - night > SLEEP_SHORTFALL_SECONDS else "fine"

    before = judged - timedelta(days=1)
    recent_from = judged - timedelta(days=RECENT_DAYS - 1)
    baseline_from = judged - timedelta(days=BASELINE_DAYS)
    hrv = banded(values("hrv", baseline_from, before), values("hrv", recent_from, judged), low=True)
    resting_hr = banded(
        values("resting_hr", baseline_from, before),
        values("resting_hr", recent_from, judged),
        low=False,
    )
    sleep = slept(
        values("sleep", judged - timedelta(days=SLEEP_BASELINE_DAYS), before),
        value(by_day.get(judged), "sleep"),
    )
    return {"hrv": hrv, "resting_hr": resting_hr, "sleep": sleep}


@given(drawn_days(), st.integers(0, 2))
def test_the_states_are_as_before_they_were_judged_from_the_lines(
    by_day: dict[date, Wellness], back: int
) -> None:
    assert signal_states(by_day, ago(back)) == signal_states_before(by_day, ago(back))


@given(drawn_days())
def test_a_day_is_flagged_exactly_when_its_lines_say_so(by_day: dict[date, Wellness]) -> None:
    states = signal_states(by_day, TODAY)
    found = lines_on(by_day, TODAY)

    for state, banded in ((states["hrv"], found.hrv), (states["resting_hr"], found.resting_hr)):
        assert (state == "not_enough_data") == (banded.recent is None or banded.usual is None)
        assert banded.usual is None or banded.usual.low < banded.usual.high
    assert (states["hrv"] == "flagged") == (
        found.hrv.recent is not None
        and found.hrv.usual is not None
        and found.hrv.recent < found.hrv.usual.low
    )
    assert (states["resting_hr"] == "flagged") == (
        found.resting_hr.recent is not None
        and found.resting_hr.usual is not None
        and found.resting_hr.recent > found.resting_hr.usual.high
    )
    night, short_under = found.sleep.night, found.sleep.short_under
    assert (states["sleep"] == "not_enough_data") == (night is None or short_under is None)
    assert (states["sleep"] == "flagged") == (
        night is not None and short_under is not None and night < short_under
    )


def test_the_drawn_days_reach_every_state_of_every_signal() -> None:
    seen: set[tuple[Signal, SignalState]] = set()

    @given(drawn_days())
    def look(by_day: dict[date, Wellness]) -> None:
        seen.update(signal_states(by_day, TODAY).items())

    look()
    assert len(seen) == 9
