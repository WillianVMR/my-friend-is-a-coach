"""Where a week's bricks go and how long their legs are (the brick step of stage 3).

Pure functions, with no table and no clock. The athlete picks a kind of brick
for a weekday (`app.athlete.preferences.Preferences.bricks`); the kinds, their
legs in race order and the main leg are `app.athlete.bricks`'s. As the athlete
decided on 2026-12-07:

- the main leg (the bike when the brick has one, else the run) is sized like
  any easy session of its sport, and may be the week's long ride or long run;
- every other leg lasts the least its easy template allows, rounded up to a
  step (`STEP`), and is never the long session;
- the legs are back to back in one window, in race order, and a brick's day
  holds the brick alone;
- a brick that cannot be held is left out, and the week is planned without it.

`asked` says which of the athlete's bricks a week looks at, `brick_slots` where
one goes and what its legs are, `legs` makes the legs that are not the main
one, `left_out` says which bricks asked a built week does not hold and
`left_out_sentence` why. No brick is planned on an event's day nor on a lighter
day before a B event (step 15 of stage 3). The
week builder (`app.planner.week`) puts them together; the validator judges the
result (`S-BRICK`, and the exceptions of `S-WINDOW`, `W-CROSS`, `S-DAYMAX`).
"""

from collections.abc import Collection, Sequence
from datetime import date

from app.athlete.availability import WEEKDAYS, Weekday, Window, length_seconds
from app.athlete.bricks import BRICKS, BrickKind, main_leg
from app.athlete.preferences import Preferences
from app.athlete.week import Week
from app.methodology.schema import Methodology, Sport
from app.planner.events import event_days, light_days
from app.planner.fill import (
    BrickSlots,
    Leg,
    Slot,
    _allows,
    _fit,
    _seconds,
    _up,
    fill_templates,
    later,
)
from app.planner.model import EventDay, PlannedSession, Snapshot
from app.planner.sessions import fill_session

# A brick asked in a week: its day and its kind.
Asked = tuple[date, BrickKind]


def asked(
    bricks: Sequence[tuple[Weekday, BrickKind]],
    week: Week,
    planned_days: int,
    rest_day: Weekday | None,
    sports: Sequence[Sport],
    events: Collection[EventDay] = (),
) -> tuple[Asked, ...]:
    """The athlete's bricks a week looks at, as (day, kind) in day order.

    A brick is asked when its weekday is one of the week's planned days, the
    first `planned_days` from its Monday, is not the rest day, and every sport
    of its kind is among the week's `sports`. Any other is not looked at.

    Nor is a brick on an event's day, of any priority, or on a lighter day before
    a B event (`on_an_events_days`; step 15 of stage 3): it is not planned that
    week, and `left_out` says it with its own sentence. `events` are none by
    default.
    """
    kinds = dict(bricks)
    found: list[Asked] = []
    away = on_an_events_days(events)
    for day in week.days[:planned_days]:
        weekday = WEEKDAYS[day.weekday()]
        kind = kinds.get(weekday)
        if kind is None or weekday == rest_day or day in away:
            continue
        if all(sport in sports for sport in BRICKS[kind]):
            found.append((day, kind))
    return tuple(found)


def brick_slots(
    day: date,
    kind: BrickKind,
    windows: Sequence[Window],
    *,
    phase: Methodology,
    preferences: Preferences,
    snapshot: Snapshot,
) -> BrickSlots | None:
    """Where the brick of `kind` goes on `day`, among the day's `windows`; None when it has
    no window.

    Each leg that is not the main one (`main_leg`) is of the first of its sport's
    easy templates (`fill_templates`: a run outdoors before the treadmill, a swim in
    the pool), lasting that template's least rounded up to a step; with no
    template, the brick has no window. In each window that allows every sport
    of the kind, the main leg has what the other legs leave of the window's
    length, and is of the first of its sport's templates that fits that
    (`_fit`, the rule of any easy session's slot); a window where none fits
    does not fit. The brick's window is the fitting one where the main leg may
    last the most, the earliest start among equals.

    The legs are back to back in race order from the window's start: the main
    slot starts after the legs before it (`Slot.after`), and the legs after it
    start when it ends, which its length decides (`legs`).
    """
    sports = BRICKS[kind]
    main = main_leg(kind)
    fixed: list[Leg] = []
    for place, sport in enumerate(sports, start=1):
        if sport == main:
            continue
        templates = fill_templates(phase, preferences, snapshot, sport)
        if not templates:
            return None
        first = templates[0]
        fixed.append(Leg(sport=sport, template=first, seconds=_up(first.duration.min), brick=place))
    main_place = sports.index(main) + 1
    main_templates = fill_templates(phase, preferences, snapshot, main)
    taken = sum(one.seconds for one in fixed)
    best: Slot | None = None
    for window in windows:
        if not all(_allows(window, sport) for sport in sports):
            continue
        found = _fit(length_seconds(window) - taken, main_templates)
        if found is None:
            continue
        template, least, most = found
        if best is not None and (-best.most, _seconds(best.window.start)) <= (
            -most,
            _seconds(window.start),
        ):
            continue
        best = Slot(
            day=day,
            window=window,
            template=template,
            least=least,
            most=most,
            after=sum(one.seconds for one in fixed if one.brick < main_place),
            brick=main_place,
        )
    if best is None:
        return None
    return BrickSlots(
        day=day,
        kind=kind,
        main=best,
        before=tuple(one for one in fixed if one.brick < main_place),
        after=tuple(one for one in fixed if one.brick > main_place),
    )


def legs(
    brick: BrickSlots, main_seconds: int | None, snapshot: Snapshot
) -> tuple[PlannedSession, ...]:
    """The brick's legs that are not the main one, as sessions in race order, each an easy
    session of its template (`fill_session`), never long, with its place in the brick.

    Those before the main leg start at the window's start, each when the one
    before it ends. Those after it start when the main leg ends, `main_seconds`
    after it starts; with None, a main leg of no length in this week, where it
    would start.
    """
    made: list[PlannedSession] = []
    start = 0
    for leg in brick.before:
        made.append(_leg(brick, leg, start, snapshot))
        start += leg.seconds
    start = brick.main.after + (main_seconds or 0)
    for leg in brick.after:
        made.append(_leg(brick, leg, start, snapshot))
        start += leg.seconds
    return tuple(made)


def _leg(brick: BrickSlots, leg: Leg, after: int, snapshot: Snapshot) -> PlannedSession:
    return fill_session(
        leg.template,
        leg.seconds,
        day=brick.day,
        start=later(brick.main.window.start, after),
        snapshot=snapshot,
        long=False,
        brick=leg.brick,
    )


# The fixed sentence for a brick asked of a week that the week does not hold
# (`left_out`): it holds no number and nothing of the athlete's.
LEFT_OUT = (
    "This brick was left out: no window of its day allows all its sports with room for them,"
    " a key session took the day, or the week had no room for it."
)


# The fixed sentence for a brick left out because its day is an event's day or a
# lighter day before a B event (`left_out_sentence`; step 15 of stage 3), a ruling
# of the checker of 2026-12-09.
LEFT_OUT_FOR_AN_EVENT = (
    "This brick was left out: its day is an event's day or one of the lighter days before"
    " a B event."
)


def on_an_events_days(events: Collection[EventDay]) -> frozenset[date]:
    """The days no brick is planned on: every event's day, of any priority, and every
    lighter day before a B event (`app.planner.events`)."""
    return event_days(events) | light_days(events)


def left_out(
    bricks: Sequence[tuple[Weekday, BrickKind]],
    week: Week,
    planned_days: int,
    rest_day: Weekday | None,
    sports: Sequence[Sport],
    sessions: Sequence[PlannedSession],
) -> tuple[Asked, ...]:
    """The bricks asked in the week (`asked`) that its sessions do not hold, as (day, kind)
    in day order: those whose day holds no session with `brick` set.

    A brick on an event's day or a lighter day is among them: `asked` with no
    event looks at it, and the week holds no leg of it (step 15 of stage 3). Why
    each was left out is `left_out_sentence`."""
    with_legs = {one.day for one in sessions if one.brick is not None}
    return tuple(
        one
        for one in asked(bricks, week, planned_days, rest_day, sports)
        if one[0] not in with_legs
    )


def left_out_sentence(day: date, events: Collection[EventDay] = ()) -> str:
    """The fixed sentence of a brick left out on `day` (`left_out`): `LEFT_OUT_FOR_AN_EVENT`
    when the day is an event's day or a lighter day before a B event of `events`
    (`on_an_events_days`), `LEFT_OUT` otherwise, and so always with no event."""
    return LEFT_OUT_FOR_AN_EVENT if day in on_an_events_days(events) else LEFT_OUT
