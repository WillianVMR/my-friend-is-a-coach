"""Where a week's easy rides go and how long each is (spec 9.2, 10.2 item 5, 10.3, 10.5).

Pure functions. `fill_slots` finds the windows an easy ride may take, each with
the fill template it would be made of and the least and most it may last, in
the order they are filled: the long ride's first, then one on each day that has
none yet, then the rest. How much easy riding a week gets is the caller's.

Every length is in whole seconds and a multiple of `STEP`: easy rides are
planned in steps of five minutes.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, time

from app.athlete.availability import WEEKDAYS, Limits, Window, length_seconds
from app.athlete.preferences import Preferences
from app.methodology.schema import FillTemplate, Methodology
from app.planner.model import PlannedSession, Snapshot
from app.planner.sessions import can_resolve
from app.validation.week import sessions_per_day_max

# Easy rides are planned in steps of five minutes, in seconds.
STEP = 300

# The sport of the easy rides of stage 2.
BIKE = "bike"


@dataclass(frozen=True)
class Slot:
    """A window an easy ride may take: its day, the template it would be made of, and the
    least and most it may last there, in seconds and multiples of `STEP`."""

    day: date
    window: Window
    template: FillTemplate
    least: int
    most: int


def _seconds(moment: time) -> int:
    return moment.hour * 3_600 + moment.minute * 60 + moment.second


def _up(seconds: int) -> int:
    return math.ceil(seconds / STEP) * STEP


def _down(seconds: int) -> int:
    return seconds // STEP * STEP


def _templates(
    phase: Methodology, preferences: Preferences, snapshot: Snapshot
) -> list[FillTemplate]:
    """The phase's fill templates of the bike the snapshot can resolve: those of the
    preferred environment first, then the others, each group in the file's order."""
    usable = [
        one
        for one in phase.fill_sessions.templates
        if one.sport == BIKE and can_resolve(one, snapshot)
    ]
    preferred = [one for one in usable if one.environment == preferences.easy_rides]
    return preferred + [one for one in usable if one.environment != preferences.easy_rides]


def _slot(day: date, window: Window, templates: Sequence[FillTemplate]) -> Slot | None:
    """The window as a slot of the first template that fits it, or None when none does.

    A template fits when its least, rounded up to a step, is at most the lower of
    the window's length and its most, rounded down to a step.
    """
    for template in templates:
        least = _up(template.duration.min)
        most = _down(min(length_seconds(window), template.duration.max))
        if least <= most:
            return Slot(day=day, window=window, template=template, least=least, most=most)
    return None


def _largest(slot: Slot) -> tuple[int, int, int]:
    """The order of slots: the largest most first, then the earliest day, then the earliest
    start."""
    return (-slot.most, slot.day.toordinal(), _seconds(slot.window.start))


def fill_slots(
    *,
    phase: Methodology,
    days: Sequence[date],
    windows: Mapping[date, Sequence[Window]],
    keys: Sequence[PlannedSession],
    limits: Limits,
    preferences: Preferences,
    snapshot: Snapshot,
) -> tuple[Slot, ...]:
    """Every window of the week an easy ride may take, in the order they are filled.

    `phase` is the merged view of the week's phase, `days` the week's planned
    days in order, and `keys` its key sessions as placed. Only the windows of
    `days` are read.

    A window is a slot when it allows the bike (a window naming no sports
    allows any), holds no key session (a key session sits in the window of its
    day that starts when it starts), is not on the athlete's rest day, and one
    of the templates fits it (`_templates`, `_slot`). The rest day is a wish
    (spec 3.4): it gives way to a key session that fits nowhere else, never to
    an easy ride. A day holds at most `sessions_per_day_max` sessions, key
    sessions included (spec 3.3): of its slots it keeps as many as that leaves,
    the largest most first and the earliest start among equals.

    The order: first the long ride's slot, the largest of the long ride's day
    when that day is planned and has one, otherwise the largest of all; then
    the largest of each day that has neither a key session nor the long ride's
    slot; then every slot left. Each part takes the largest most first, then
    the earliest day, then the earliest start (spec 10.3: the long session on
    the longest window, honouring the preferred day, and the rest spread
    across the week).
    """
    templates = _templates(phase, preferences, snapshot)
    most_a_day = sessions_per_day_max(phase, limits)
    candidates: list[Slot] = []
    for day in days:
        if WEEKDAYS[day.weekday()] == preferences.rest_day:
            continue
        on_day = [one for one in keys if one.day == day]
        starts = {_seconds(one.start) for one in on_day}
        of_day: list[Slot] = []
        for window in windows.get(day, ()):
            if window.sports is not None and BIKE not in window.sports:
                continue
            if _seconds(window.start) in starts:
                continue
            slot = _slot(day, window, templates)
            if slot is not None:
                of_day.append(slot)
        room = max(most_a_day - len(on_day), 0)
        candidates.extend(sorted(of_day, key=_largest)[:room])

    if not candidates:
        return ()
    long_days = [day for day in days if WEEKDAYS[day.weekday()] == preferences.long_ride_day]
    on_long_day = [one for one in candidates if one.day in long_days]
    long = min(on_long_day or candidates, key=_largest)

    key_days = {one.day for one in keys}
    firsts: dict[date, Slot] = {}
    for slot in sorted(candidates, key=_largest):
        if slot.day not in key_days and slot.day != long.day:
            firsts.setdefault(slot.day, slot)
    second = sorted(firsts.values(), key=_largest)
    # Two slots of a day are two windows, which never overlap: no two slots are equal.
    rest = sorted((one for one in candidates if one != long and one not in second), key=_largest)
    return (long, *second, *rest)
