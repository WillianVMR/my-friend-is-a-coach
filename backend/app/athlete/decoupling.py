"""How far power over heart rate fell from the first half of a steady ride to the second
(spec 8).

A pure function: no database, no clock and no rounding. `assess` takes the decoded channels
of one ride and answers its decoupling in percent, or the one reason why it is not measured.
Nothing it answers is stored. The rules, in this order:

1. **The recording on seconds** is `app.adaptation.measured`'s first rule, its own functions
   called here (`on_seconds`, `laid`): a sample stands for the seconds until the next one,
   and a pause is no time. Where each second is on the recording's own clock, pauses
   included, is `app.adaptation.thinned.moments`.
2. **The stretch** is every second after the first `warm_up_seconds` recorded and before the
   last `cool_down_seconds` recorded: a pause in either does not shorten it. Its span on the
   clock goes from its earliest moment to its latest plus one second. No second left is
   `too_short`.
3. **A reading.** A second is kept when its power is a number, not negative and no spike, its
   heart rate a number at or above the floor of the stream checks, and its place on the clock
   is known. Zero watts is a reading.
4. **`holes`** when too large a share of the stretch's seconds is not kept, or a flagged
   stretch meets its span.
5. **`too_short`** when too few seconds are kept.
6. **The halves** are the first and the last `n // 2` of the `n` seconds kept, in order. Each
   has its plain mean power, its mean heart rate, and the first over the second. `whole` is
   the same two means over exactly the seconds of both.
7. **`not_steady`** when the first half has no power, when the halves' power is too far
   apart, or when the normalized power of the kept seconds is too far above their mean.
8. **Decoupling** is how much of the first half's ratio the second lost, in percent. Above
   zero, the heart rate rose against the same work.

A value on a bound is within it, by the validators' allowance (`ON_THE_BOUND`).
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from app.adaptation.measured import laid, on_seconds
from app.adaptation.thinned import moments
from app.athlete.power import normalized_power
from app.athlete.quality import HEART_RATE_FLOOR, is_spike
from app.validation.violation import ON_THE_BOUND

# Every limit below is a default no source gives. They wait for the measurement
# `python -m app.athlete.decoupling_check` and for the athlete to accept them.

# Left out of the start of the recording, in seconds recorded: the heart rate is still
# climbing to the work.
WARM_UP_SECONDS = 600
# Left out of the end of the recording, in seconds recorded: nothing, by default. Only the two
# that `Limits` names ask with another value.
COOL_DOWN_SECONDS = 0
# The fewest seconds kept: 40 minutes, so a half is 20.
KEPT_SECONDS_MIN = 2400
# The largest share of the stretch's seconds that may have no reading.
MISSING_SHARE_MAX = 0.10
# How far apart the halves' mean power may be, as a share of the first half's.
HALVES_APART_MAX = 0.05
# The highest normalized power over mean power, of the seconds kept.
VARIABILITY_MAX = 1.05

NotMeasuredCase = Literal["holes", "too_short", "not_steady"]


@dataclass(frozen=True)
class Limits:
    """What a ride has to hold to be measured. Two ask with others: the check
    (`app.athlete.decoupling_check`), and the steady hour of a benchmark ride
    (`app.adaptation.benchmarks.steady_hour`), whose warm-up and cool-down are what lies
    before and after that hour."""

    warm_up_seconds: int = WARM_UP_SECONDS
    kept_seconds_min: int = KEPT_SECONDS_MIN
    missing_share_max: float = MISSING_SHARE_MAX
    halves_apart_max: float = HALVES_APART_MAX
    variability_max: float = VARIABILITY_MAX
    cool_down_seconds: int = COOL_DOWN_SECONDS


DEFAULTS = Limits()


@dataclass(frozen=True)
class Half:
    """One half of the kept seconds, or both together: the mean power in watts and the mean
    heart rate in bpm."""

    power: float
    heart_rate: float

    @property
    def ratio(self) -> float:
        return self.power / self.heart_rate


@dataclass(frozen=True)
class Steady:
    """A ride that was steady enough, and what its two halves show."""

    decoupling_percent: float
    # The stretch's span on the recording's own clock, in seconds, its end left out.
    starts_at: float
    ends_at: float
    first: Half
    second: Half
    # The means over the seconds of both halves: of an odd number kept, the middle one is in
    # neither half and not here.
    whole: Half


@dataclass(frozen=True)
class NotMeasured:
    """Why a ride's decoupling is not measured: the first rule it does not pass."""

    case: NotMeasuredCase


def assess(
    time: Sequence[float],
    power: Sequence[float],
    heart_rate: Sequence[float],
    *,
    flagged: Sequence[tuple[float, float]] = (),
    limits: Limits = DEFAULTS,
) -> Steady | NotMeasured:
    """The decoupling of one ride with measured power, or why it is not measured.

    Missing samples are NaN, as `decode_samples` gives them. `flagged` holds the first and
    last moment, both inside, of each stretch the stream checks flagged as a gap or a
    heart-rate dropout, on the recording's own clock. The caller leaves the other kind out: a
    power spike is no reading by rule 3, and nothing more.

    Raises a ValueError for a channel that is not as long as the time channel, and for a
    warm-up or a cool-down below zero.
    """
    if not len(time) == len(power) == len(heart_rate):
        raise ValueError("every channel of an activity is as long as its time channel")
    if limits.warm_up_seconds < 0 or limits.cool_down_seconds < 0:
        raise ValueError("a warm-up and a cool-down are not negative")
    spans = on_seconds(time)
    recorded = list(zip(moments(time), laid(power, spans), laid(heart_rate, spans), strict=True))
    stretch = recorded[limits.warm_up_seconds : max(len(recorded) - limits.cool_down_seconds, 0)]
    if not stretch:
        return NotMeasured("too_short")

    kept = [
        (watts, beats)
        for moment, watts, beats in stretch
        if math.isfinite(moment) and _is_power(watts) and _is_heart_rate(beats)
    ]
    missing = len(stretch) - len(kept)
    if missing / len(stretch) > limits.missing_share_max + ON_THE_BOUND:
        return NotMeasured("holes")
    on_the_clock = [moment for moment, _, _ in stretch if math.isfinite(moment)]
    # With no moment known no second is kept, and the ride is too short below.
    starts_at = min(on_the_clock, default=0.0)
    ends_at = max(on_the_clock, default=-1.0) + 1
    if any(starts_at <= last and first < ends_at for first, last in flagged):
        return NotMeasured("holes")
    # Two halves need a second each, whatever the limit.
    if len(kept) < max(limits.kept_seconds_min, 2):
        return NotMeasured("too_short")

    half = len(kept) // 2
    first, second = _half(kept[:half]), _half(kept[-half:])
    if first.power == 0:
        return NotMeasured("not_steady")
    if abs(second.power - first.power) / first.power > limits.halves_apart_max + ON_THE_BOUND:
        return NotMeasured("not_steady")
    watts_kept = [watts for watts, _ in kept]
    # None under 30 seconds, which only other limits than the defaults let through.
    normalized = normalized_power(watts_kept)
    mean = sum(watts_kept) / len(watts_kept)
    if normalized is not None and normalized / mean > limits.variability_max + ON_THE_BOUND:
        return NotMeasured("not_steady")

    return Steady(
        decoupling_percent=(first.ratio - second.ratio) / first.ratio * 100,
        starts_at=starts_at,
        ends_at=ends_at,
        first=first,
        second=second,
        whole=_half(kept[:half] + kept[-half:]),
    )


def _is_power(watts: float) -> bool:
    return math.isfinite(watts) and watts >= 0 and not is_spike(watts)


def _is_heart_rate(beats: float) -> bool:
    return math.isfinite(beats) and beats >= HEART_RATE_FLOOR


def _half(seconds: Sequence[tuple[float, float]]) -> Half:
    count = len(seconds)
    return Half(
        power=sum(watts for watts, _ in seconds) / count,
        heart_rate=sum(beats for _, beats in seconds) / count,
    )
