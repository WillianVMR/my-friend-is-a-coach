"""Recovery signals and readiness (spec 8.7; step 4 of stage 4).

A pure function: no database and no clock. The wellness values of the days up to
the day judged go in, with the athlete's today; the three signals, readiness and
the server's sentence come out. Every number of the rules is a constant here and
nowhere else, and every sentence lives beside the states in one mapping here.

Worked out when the Calendar is read (`app.api.calendar`) and stored nowhere.
Readiness changes nothing by itself in this step: it is shown, and the
adaptation reads it later (13.2; steps 5 and 8 of stage 4).

The rules, decided by the athlete and ruled by the checker with the step's plan
on 2026-12-16 (spec 8.7, "As built"):

- HRV is read as its natural logarithm. Its baseline is the mean and the sample
  standard deviation of the `BASELINE_DAYS` days before the day judged; it is
  flagged when the mean of the `RECENT_DAYS` days ending on the day judged is
  below the mean less `BAND_DEVIATIONS` deviations.
- Resting heart rate: the same windows, flagged when the recent mean is above
  the mean plus `BAND_DEVIATIONS` deviations.
- Sleep: the baseline is the mean of the `SLEEP_BASELINE_DAYS` days before the
  day judged; flagged when the night of the day judged is more than
  `SLEEP_SHORTFALL_MINUTES` below it.
- A baseline with fewer than `BASELINE_LEAST` values never flags; a recent mean
  needs `RECENT_LEAST` values; a deviation of 0, or one that cannot be worked
  out, never flags. Each of those is "not enough data".
- A missing day or value is left out of a mean, never counted as zero. An HRV of
  0 or below is no value.
- Red when HRV and resting heart rate are both flagged (decided by the athlete
  on 2026-12-16; the spec's "any flag on three consecutive days" is dropped);
  amber on any other day with a flag; green with none.
"""

import math
import statistics
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

# The days of the baseline of HRV and resting heart rate, before the day judged.
BASELINE_DAYS = 60
# The days of the baseline of sleep, before the day judged.
SLEEP_BASELINE_DAYS = 30
# The values a baseline needs before its signal can flag (the spec's 21 days).
BASELINE_LEAST = 21
# The days of the recent mean of HRV and resting heart rate, ending on the day judged.
RECENT_DAYS = 7
# The values the recent mean needs.
RECENT_LEAST = 4
# How many sample standard deviations from the baseline's mean the band reaches.
BAND_DEVIATIONS = 1
# How far below its baseline the night of the day judged is flagged: more than this.
SLEEP_SHORTFALL_MINUTES = 90
SLEEP_SHORTFALL_SECONDS = SLEEP_SHORTFALL_MINUTES * 60
# The day judged is today or, without today's data, this many days before.
LOOK_BACK_DAYS = 1

Signal = Literal["hrv", "resting_hr", "sleep"]
SignalState = Literal["flagged", "fine", "not_enough_data"]
State = Literal["green", "amber", "red", "not_enough_data", "no_recent_data"]

# The three signals, in the order they are answered and their sentences joined.
SIGNALS: tuple[Signal, ...] = ("hrv", "resting_hr", "sleep")

# The server's sentences: one for each flag, joined in the order of `SIGNALS` by one
# space when there are several, and one for each state that has no flag.
FLAG_SENTENCES: Mapping[Signal, str] = {
    "hrv": "HRV below your usual range.",
    "resting_hr": "Resting heart rate above your usual range.",
    "sleep": (f"Last night's sleep more than {SLEEP_SHORTFALL_MINUTES} minutes below your usual."),
}
STATE_SENTENCES: Mapping[Literal["green", "not_enough_data", "no_recent_data"], str] = {
    "green": "No signal outside your usual range.",
    "not_enough_data": f"Not enough data yet: a signal needs {BASELINE_LEAST} days.",
    "no_recent_data": "No wellness data for today or yesterday.",
}
# Said with readiness wherever it is shown (R16).
LABEL = "Decision support, not a medical judgment."


@dataclass(frozen=True)
class Wellness:
    """What the watch recorded of one day; None where it recorded nothing."""

    day: date
    hrv: float | None
    resting_hr: float | None
    sleep_seconds: float | None


@dataclass(frozen=True)
class Readiness:
    state: State
    # The day judged; None only with `no_recent_data`.
    day: date | None
    # True when the day judged is today.
    of_today: bool
    # The state of each signal, in the order of `SIGNALS`.
    signals: tuple[tuple[Signal, SignalState], ...]
    sentence: str
    label: str


def first_day_needed(today: date) -> date:
    """The first day whose values `readiness` can read on `today`: the start of the
    longest baseline of the earliest day that can be judged."""
    return today - timedelta(days=LOOK_BACK_DAYS + max(BASELINE_DAYS, SLEEP_BASELINE_DAYS))


def readiness(days: Iterable[Wellness], today: date) -> Readiness:
    """Readiness on `today`, from the wellness days up to it (one per day).

    The day judged is the latest of today and yesterday that holds at least one
    of the three values; with neither, `no_recent_data`.
    """
    # A day after today is never read.
    by_day = {one.day: one for one in days if one.day <= today}
    judged = next(
        (
            day
            for day in (today - timedelta(days=back) for back in range(LOOK_BACK_DAYS + 1))
            if day in by_day and _holds_a_value(by_day[day])
        ),
        None,
    )
    if judged is None:
        return Readiness(
            state="no_recent_data",
            day=None,
            of_today=False,
            signals=tuple((signal, "not_enough_data") for signal in SIGNALS),
            sentence=STATE_SENTENCES["no_recent_data"],
            label=LABEL,
        )
    states = signal_states(by_day, judged)
    flagged = [signal for signal in SIGNALS if states[signal] == "flagged"]
    state: State
    if all(one == "not_enough_data" for one in states.values()):
        state = "not_enough_data"
    elif not flagged:
        state = "green"
    elif "hrv" in flagged and "resting_hr" in flagged:
        state = "red"
    else:
        state = "amber"
    return Readiness(
        state=state,
        day=judged,
        of_today=judged == today,
        signals=tuple((signal, states[signal]) for signal in SIGNALS),
        sentence=(
            " ".join(FLAG_SENTENCES[signal] for signal in flagged)
            if flagged
            else STATE_SENTENCES["green" if state == "green" else "not_enough_data"]
        ),
        label=LABEL,
    )


def signal_states(by_day: Mapping[date, Wellness], judged: date) -> dict[Signal, SignalState]:
    """Each signal's state on the day judged, from the days in `by_day`."""

    def values(signal: Signal, first: date, last: date) -> list[float]:
        found = (_value(by_day.get(day), signal) for day in _days(first, last))
        return [one for one in found if one is not None]

    before = judged - timedelta(days=1)
    recent_from = judged - timedelta(days=RECENT_DAYS - 1)
    baseline_from = judged - timedelta(days=BASELINE_DAYS)
    hrv = _banded(
        values("hrv", baseline_from, before), values("hrv", recent_from, judged), low=True
    )
    resting_hr = _banded(
        values("resting_hr", baseline_from, before),
        values("resting_hr", recent_from, judged),
        low=False,
    )
    sleep = _sleep(
        values("sleep", judged - timedelta(days=SLEEP_BASELINE_DAYS), before),
        _value(by_day.get(judged), "sleep"),
    )
    return {"hrv": hrv, "resting_hr": resting_hr, "sleep": sleep}


def _banded(baseline: list[float], recent: list[float], *, low: bool) -> SignalState:
    """Flagged when the recent mean is past the baseline's band on its side."""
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


def _sleep(baseline: list[float], night: float | None) -> SignalState:
    if night is None or len(baseline) < BASELINE_LEAST:
        return "not_enough_data"
    return "flagged" if statistics.mean(baseline) - night > SLEEP_SHORTFALL_SECONDS else "fine"


def _value(day: Wellness | None, signal: Signal) -> float | None:
    """A signal's value on a day as the rules read it: HRV as its logarithm."""
    if day is None:
        return None
    if signal == "hrv":
        return math.log(day.hrv) if day.hrv is not None and day.hrv > 0 else None
    if signal == "resting_hr":
        return day.resting_hr
    return day.sleep_seconds


def _holds_a_value(day: Wellness) -> bool:
    return any(_value(day, signal) is not None for signal in SIGNALS)


def _days(first: date, last: date) -> Iterable[date]:
    return (first + timedelta(days=offset) for offset in range((last - first).days + 1))
