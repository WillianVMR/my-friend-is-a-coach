"""Where a week's easy rides go and how long each is (spec 9.2, 10.2 item 5, 10.3, 10.5).

Pure functions. `fill_slots` finds the windows an easy ride may take, each with
the fill template it would be made of and the least and most it may last, in
the order they are filled: the long ride's first, then one on each day that has
none yet, then the rest. `allocate` lays an amount of easy riding out over the
first of them, as few rides as hold it, the long ride as long as it may be and
the rest even. `fill_sessions` makes the rides. How much easy riding a week
gets is the caller's.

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
from app.planner.sessions import can_resolve, fill_session
from app.validation.week import ON_THE_BOUND, long_session_sessions_min, sessions_per_day_max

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
    when that day is planned and has one (the earliest start among equals),
    otherwise the largest of all, and among equals a slot on a day without a
    key session before one on a day with a key session; then the largest of
    each day that has neither a key session nor the long ride's slot; then
    every slot left. Each part takes the largest most first, then the earliest
    day, then the earliest start (spec 10.3: the long session on the longest
    window, honouring the preferred day, and the rest spread across the week).
    Only a tie looks at the key sessions for the long ride: a larger window on
    a key session's day still wins over a smaller one on a free day.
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
    key_days = {one.day for one in keys}
    long_days = [day for day in days if WEEKDAYS[day.weekday()] == preferences.long_ride_day]
    on_long_day = [one for one in candidates if one.day in long_days]
    if on_long_day:
        long = min(on_long_day, key=_largest)
    else:
        # Among equals, a day without a key session first.
        long = min(
            candidates,
            key=lambda one: (-one.most, one.day in key_days, *_largest(one)[1:]),
        )

    firsts: dict[date, Slot] = {}
    for slot in sorted(candidates, key=_largest):
        if slot.day not in key_days and slot.day != long.day:
            firsts.setdefault(slot.day, slot)
    second = sorted(firsts.values(), key=_largest)
    # Two slots of a day are two windows, which never overlap: no two slots are equal.
    rest = sorted((one for one in candidates if one != long and one not in second), key=_largest)
    return (long, *second, *rest)


def _longest_allowed(share: float, total: int) -> int:
    """The longest ride, a multiple of `STEP`, that W-LONG allows in a week of `total`
    seconds of the sport: share x total, rounded down to a step.

    W-LONG refuses a ride of more than share x total with its allowance of
    `ON_THE_BOUND` (spec 11.1), and this asks the same question of each step, so
    a product on a step on paper that falls a hair under it in floating point
    (0.7 x 21,000 is 14,699.999999999998) is the step, as W-LONG takes it.
    """
    longest = _down(int(share * total))
    while not longest + STEP > share * total + ON_THE_BOUND:
        longest += STEP
    while longest > share * total + ON_THE_BOUND:
        longest -= STEP
    return longest


def _lay_out(slots: Sequence[Slot], seconds: int, cap: int | None) -> tuple[int, ...] | None:
    """The lengths of all of `slots` for `seconds`, each at most `cap` when there is one; None
    when they cannot hold it."""
    mosts = [one.most if cap is None else min(one.most, cap) for one in slots]
    leasts = [one.least for one in slots]
    if any(most < least for most, least in zip(mosts, leasts, strict=True)):
        return None
    first = min(mosts[0], seconds - sum(leasts[1:]))
    if first < leasts[0]:
        return None
    rest = leasts[1:]
    left = seconds - first - sum(rest)
    while left > 0:
        under = [at for at in range(len(rest)) if rest[at] < mosts[at + 1]]
        if not under:
            return None
        # The shortest ride still under its most, the earlier among equals.
        shortest = min(under, key=lambda at: (rest[at], at))
        rest[shortest] += STEP
        left -= STEP
    return (first, *rest)


def allocate(
    slots: Sequence[Slot],
    seconds: int,
    *,
    other_sessions: int,
    other_seconds: int,
    long_share: float | None,
) -> tuple[int, ...] | None:
    """The lengths of the first n slots, in order, for the fewest n that hold `seconds`;
    None when no n does. The lengths sum to `seconds`.

    `seconds` is a positive multiple of `STEP`, or ValueError. `other_sessions`
    and `other_seconds` are the week's other sessions of the bike, its key
    sessions, and their time; `long_share` is the phase's long session share
    for the bike, or None.

    For each n from 1: when the week's `other_sessions + n` sessions are enough
    for W-LONG to check the share (`long_session_sessions_min`), no ride may be
    longer than the share of the week's `other_seconds + seconds`, rounded down
    to a step (`_longest_allowed`), so each slot's most is the lower of its own
    and that; a slot whose most falls under its least fails this n. The first
    slot, the long ride, takes as much as it may: the lower of its most and
    `seconds` less the other slots' leasts, and fails this n under its own
    least. The others start at their leasts, and what is left is handed out a
    step at a time, each to the shortest ride still under its most, the earlier
    among equals; what cannot be handed out fails this n.
    """
    if not isinstance(seconds, int) or isinstance(seconds, bool) or seconds <= 0:
        raise ValueError("an amount of easy riding is a positive multiple of 300 seconds")
    if seconds % STEP:
        raise ValueError("an amount of easy riding is a positive multiple of 300 seconds")
    total = other_seconds + seconds
    for n in range(1, len(slots) + 1):
        checked = long_share is not None and other_sessions + n >= long_session_sessions_min(
            long_share
        )
        cap = _longest_allowed(long_share, total) if checked and long_share is not None else None
        found = _lay_out(slots[:n], seconds, cap)
        if found is not None:
            return found
    return None


def fill_sessions(
    slots: Sequence[Slot], lengths: Sequence[int], snapshot: Snapshot
) -> tuple[PlannedSession, ...]:
    """One easy session a length, in the slots' order: on the slot's day, starting when its
    window starts (spec 10.3), of the slot's template (`fill_session`).

    The first is the week's long ride when there are at least two; a week's
    only easy ride is not called its long ride. More lengths than slots is a
    ValueError.
    """
    if len(lengths) > len(slots):
        raise ValueError("there is one slot for each length, and there are more lengths")
    return tuple(
        fill_session(
            slot.template,
            length,
            day=slot.day,
            start=slot.window.start,
            snapshot=snapshot,
            long=at == 0 and len(lengths) >= 2,
        )
        for at, (slot, length) in enumerate(zip(slots, lengths, strict=False))
    )
