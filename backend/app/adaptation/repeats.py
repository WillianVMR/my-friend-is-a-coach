"""The work steps of a key session one by one, as its recording holds them: the rows of
the table of repeats on the page of an activity (the activity's page, part 2).

A pure function: no database and no clock. `app.adaptation.measured` finds where each
work step was done; `repeats` says what was held in each of those windows. The rules:

1. **One row a work step**, in the order they are done, a repeat unrolled, with its
   place in the plan (`measured.work_places`). A step left out of the recording is not
   found: its row has its target and nothing measured.
2. **The clock.** A row starts at the moment of its window's first second, to the whole
   second before it, and ends one second after the whole second of its last. With a
   pause inside the window that is longer than the step, on purpose: it is where the
   repeat lies on the recording. A moment that is no finite number has no place on the
   clock, and the row then has neither end.
3. **What was held** is one number for the whole window, not the reading of each second
   that `measure` counts: the mean of its power to a whole watt; 1000 over its mean
   speed to a whole second per kilometre, a speed of 0 counted, none when the mean is
   not above 0; the mean of its heart rate to a whole beat, a reading below
   `HEART_RATE_FLOOR` being none. A missing sample is left out of every mean.
4. **The verdict** sets it against the step's range, both ends inside. For pace the
   faster end is the smaller number, so a pace above the range is less effort: `below`.
5. **The heart rate at the end** is the mean of the readings at or above
   `HEART_RATE_FLOOR` in the window's last `HR_END_SECONDS` seconds, or in the whole
   window when it is shorter, to a whole beat.
6. **The rise** is that number less the reference repeat's. The reference is the first
   found repeat of the same block with the same place in the iteration (`part`): a
   ruling of the checker's of 2026-12-28. The plan said "the first found repeat of its
   block", which is the same thing for a block with one work step an iteration. A row
   has a rise only when it is in a block, is not its own reference, lasts at least
   `HR_RISE_MIN_SECONDS` as planned, and both it and the reference have a heart rate at
   the end. A reference without one is not replaced by a later repeat.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from app.adaptation.measured import (
    METRES_PER_KILOMETRE,
    Channel,
    WorkStep,
    measurable,
    work_places,
)
from app.athlete.quality import HEART_RATE_FLOOR
from app.planner.model import Item
from app.planner.targets import nearest_whole

# A repeat's heart rate at its end is the mean of its last 30 seconds. Accepted by the
# athlete with the plan of the activity's page on 2026-12-23 (pick 2); it rests on no
# study.
HR_END_SECONDS = 30

# The rise of heart rate is given only for a repeat planned to last at least 4 minutes.
# Accepted by the athlete with the plan of the activity's page on 2026-12-23 (pick 1);
# it rests on no study.
HR_RISE_MIN_SECONDS = 240

Verdict = Literal["below", "in", "above"]


@dataclass(frozen=True)
class Repeat:
    """One work step: its target, and what its window on the recording held."""

    # Its place in the plan (`measured.WorkPlace`); None outside a repeat.
    block: int | None
    number: int | None
    of: int | None
    # The planned seconds and the two ends of the resolved target, the smaller first.
    seconds: int
    low: int
    high: int
    # Whether it has a window on the recording. Without one, everything below is None.
    found: bool
    # Whole seconds on the recording's own clock, pauses included.
    starts_at: int | None
    ends_at: int | None
    # Whole watts, seconds per kilometre or beats per minute, by the work's channel.
    held: int | None
    verdict: Verdict | None
    # Beats per minute.
    hr_end: int | None
    hr_rise: int | None


def repeats(
    items: Sequence[Item],
    *,
    starts: Sequence[int | None],
    moments: Sequence[float],
    effort: Sequence[float],
    heart_rate: Sequence[float] | None,
) -> tuple[Repeat, ...]:
    """A row for each work step of the session.

    `starts` is `Measured.starts`. The others are on the recording's seconds: `moments`
    as `thinned.moments` gives them, `effort` the channel `measure` was given and
    `heart_rate`, or None without one, both laid by `measured.laid`. Missing samples are
    NaN.

    Raises a ValueError for a session `measure` refuses, for lists that do not match in
    length, and for a window that is not whole inside the recording.
    """
    channel, steps = measurable(items)
    if len(starts) != len(steps):
        raise ValueError("every work step has its start, or None")
    if len(effort) != len(moments) or (heart_rate is not None and len(heart_rate) != len(moments)):
        raise ValueError("every channel is as long as the recording's seconds")
    if any(
        start is not None and not 0 <= start <= len(moments) - step.seconds
        for step, start in zip(steps, starts, strict=True)
    ):
        raise ValueError("a work step's window lies whole inside the recording")

    # The heart rate at the end of the reference repeat of each block and part (rule 6).
    references: dict[tuple[int, int], int | None] = {}
    rows = []
    for step, start, place in zip(steps, starts, work_places(items), strict=True):
        starts_at = ends_at = held = hr_end = hr_rise = None
        if start is not None:
            end = start + step.seconds
            starts_at, ends_at = _on_the_clock(moments[start], moments[end - 1])
            held = _held(channel, effort[start:end])
            if heart_rate is not None:
                hr_end = _held("heart_rate", heart_rate[max(start, end - HR_END_SECONDS) : end])
            if place.block is not None and place.part is not None:
                key = (place.block, place.part)
                if key not in references:
                    references[key] = hr_end
                else:
                    reference = references[key]
                    if (
                        step.seconds >= HR_RISE_MIN_SECONDS
                        and hr_end is not None
                        and reference is not None
                    ):
                        hr_rise = hr_end - reference
        rows.append(
            Repeat(
                block=place.block,
                number=place.number,
                of=place.of,
                seconds=step.seconds,
                low=step.low,
                high=step.high,
                found=start is not None,
                starts_at=starts_at,
                ends_at=ends_at,
                held=held,
                verdict=None if held is None else _verdict(channel, step, held),
                hr_end=hr_end,
                hr_rise=hr_rise,
            )
        )
    return tuple(rows)


def _on_the_clock(first: float, last: float) -> tuple[int, int] | tuple[None, None]:
    """Where a window starts and ends, from the moments of its first and last seconds
    (rule 2)."""
    if not (math.isfinite(first) and math.isfinite(last)):
        return None, None
    return math.floor(first), math.floor(last) + 1


def held_in(channel: Channel, window: Sequence[float]) -> float | None:
    """The one number a window of the recording's seconds held, before it is rounded, None
    without a reading (rule 3): watts, seconds per kilometre from speeds in metres per
    second, or beats per minute. The climbs of a recording read theirs here too
    (`app.adaptation.ascents`)."""
    if channel == "heart_rate":
        # A sample that is not finite (a missing one is NaN) or is below the floor is no
        # reading.
        return _mean([one for one in window if math.isfinite(one) and one >= HEART_RATE_FLOOR])
    mean = _mean([one for one in window if not math.isnan(one)])
    if mean is None or channel == "power":
        return mean
    return METRES_PER_KILOMETRE / mean if mean > 0 else None


def _held(channel: Channel, window: Sequence[float]) -> int | None:
    """What a window held, to a whole number of its unit."""
    held = held_in(channel, window)
    return None if held is None else nearest_whole(held)


def _verdict(channel: Channel, step: WorkStep, held: int) -> Verdict:
    """What was held against the step's range (rule 4)."""
    if step.low <= held <= step.high:
        return "in"
    # The larger number is more effort, but for a pace.
    return "above" if (held > step.high) != (channel == "pace") else "below"


def _mean(readings: Sequence[float]) -> float | None:
    return sum(readings) / len(readings) if readings else None
