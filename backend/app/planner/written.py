"""A session the coach writes itself, and the week as the coach's sessions would leave it
(step C4 of the coach; the athlete chose on 2026-12-11 that the coach writes the
sessions and code computes and warns).

The coach gives a session's structure: its day, start, sport, environment, title,
purpose and steps, each step a kind, a length (seconds, or metres for a swim), an
anchor and a range of it. Everything derived is worked out here and nowhere else:
each target against the thresholds (`targets.resolve`), the seconds a swim step by
distance takes (`targets.seconds_by_distance`), the planned load (`load.planned_load`),
the category, whether the session is key, and its reason. A written session has no
template and no level (`PlannedSession.written`).

What cannot be a session is refused here, whole, with one fixed sentence a case
(`SENTENCES`): a shape the model or the workout text cannot hold, a threshold the
snapshot lacks, a target outside S-TARGET's sane bounds, a day outside the week or
passed, two sessions overlapping, a session to remove that is not there, is locked or
was already trained (step 2 of stage 4, R265), and a draft that changes nothing.
Everything else a week rule finds is a warning of the validator's, never a refusal.

The shapes check themselves when made and raise `Refused`; its `where` names the field
inside the value refused (`steps[2].seconds`). `parse_session` reads a session from
JSON-like values and names the field from the session (`steps[2].steps[0].anchor`);
`week_as_written` names it from its arguments (`add[1].steps[0].range`). Pure: no
table, no clock (today is given), no client.
"""

import math
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Any, Literal, Protocol, get_args
from uuid import UUID

from app.athlete.week import Week
from app.methodology.schema import ANCHORS, ENVIRONMENTS, Category, Environment, Sport
from app.planner.load import planned_load
from app.planner.model import (
    SECONDS_IN_A_DAY,
    WRITTEN_PURPOSE_MAX,
    WRITTEN_TITLE_MAX,
    Anchor,
    Fractions,
    Item,
    PlannedRepeat,
    PlannedSession,
    PlannedStep,
    Reason,
    Snapshot,
    StepKind,
    TargetRange,
    Written,
    one_line,
)
from app.planner.targets import resolve, seconds_by_distance
from app.planner.zones import ZONES, zone_of
from app.validation.week import target_bounds

# --- section 1's limits (the contract of step C4) ---------------------------------------------

STEPS_MAX = 30
STEP_SECONDS_MIN = 1
STEP_SECONDS_MAX = 21_600
STEP_METRES_MIN = 25
STEP_METRES_MAX = 10_000
REPEAT_MIN = 2
REPEAT_MAX = 60
REPEAT_STEPS_MAX = 10
SESSION_SECONDS_MAX = 36_000

# --- the refusals ------------------------------------------------------------------------------

RefusalCase = Literal[
    "not_a_shape",
    "no_threshold",
    "target_out_of_bounds",
    "outside_the_week",
    "past_day",
    "overlap",
    "no_such_session",
    "locked_session",
    "trained_session",
    "changes_nothing",
]

# One fixed sentence a case, with no number and nothing of the athlete's. Which session
# and field is `WrittenRefusal.where`, never the sentence.
SENTENCES: dict[RefusalCase, str] = {
    "not_a_shape": "A session is not in the shape the engine reads.",
    "no_threshold": "A session needs a threshold that is not set.",
    "target_out_of_bounds": "A target is outside what the engine accepts.",
    "outside_the_week": "A session is outside the week.",
    "past_day": "A session is on a day that has passed.",
    "overlap": "Two sessions overlap in time.",
    "no_such_session": "A session to remove is not in the week.",
    "locked_session": "A session to remove is locked.",
    "trained_session": "A session to remove was already trained.",
    "changes_nothing": "The draft changes nothing.",
}


@dataclass(frozen=True)
class WrittenRefusal:
    """Why a written session or a draft cannot be: its case, and where, when one place says
    it (`add[1].steps[0].seconds`, `remove[0]`), else None."""

    case: RefusalCase
    where: str | None = None

    def __post_init__(self) -> None:
        if self.case not in get_args(RefusalCase):
            raise ValueError("a written refusal's case is one of RefusalCase")

    @property
    def sentence(self) -> str:
        return SENTENCES[self.case]

    def within(self, prefix: str) -> WrittenRefusal:
        """The same refusal with `where` named from `prefix` (`add[2]`)."""
        return WrittenRefusal(self.case, _join(prefix, self.where))


class Refused(ValueError):
    """Raised by the shapes and by `build` with the refusal that says why."""

    def __init__(self, refusal: WrittenRefusal) -> None:
        super().__init__(f"{refusal.case} at {refusal.where}")
        self.refusal = refusal


def _join(prefix: str, where: str | None) -> str:
    if not where:
        return prefix
    return f"{prefix}{where}" if where.startswith("[") else f"{prefix}.{where}"


def _shape(where: str) -> Refused:
    return Refused(WrittenRefusal("not_a_shape", where))


def _whole(value: object) -> bool:
    # True and False are ints to Python, and never a count or a length.
    return isinstance(value, int) and not isinstance(value, bool)


def _number(value: object) -> bool:
    return (
        isinstance(value, int | float)
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _a_range(value: object, *, above_zero: bool) -> bool:
    if not isinstance(value, tuple) or len(value) != 2:
        return False
    low, high = value
    if not (_number(low) and _number(high) and low <= high):
        return False
    return not above_zero or low > 0


# --- the shapes --------------------------------------------------------------------------------


@dataclass(frozen=True)
class WrittenStep:
    """A stretch of a written session at one target, as the coach gives it.

    Exactly one of `seconds` (whole, `STEP_SECONDS_MIN` to `STEP_SECONDS_MAX`) and
    `metres` (whole, `STEP_METRES_MIN` to `STEP_METRES_MAX`, only against CSS). `range`
    is the target as `PlannedStep.range` means it: shares of FTP, LTHR or threshold
    speed, above zero, or seconds per 100 m added to CSS. `power_equivalent`, shares of
    FTP, is there exactly when the anchor is LTHR. Whether the anchor is the session's
    sport's is the session's check.
    """

    kind: StepKind
    anchor: Anchor
    range: TargetRange
    seconds: int | None = None
    metres: int | None = None
    power_equivalent: Fractions | None = None

    def __post_init__(self) -> None:
        if self.kind not in get_args(StepKind):
            raise _shape("kind")
        if self.anchor not in get_args(Anchor):
            raise _shape("anchor")
        if (self.seconds is None) == (self.metres is None):
            raise _shape("seconds")
        if self.seconds is not None and not (
            _whole(self.seconds) and STEP_SECONDS_MIN <= self.seconds <= STEP_SECONDS_MAX
        ):
            raise _shape("seconds")
        if self.metres is not None and not (
            _whole(self.metres)
            and STEP_METRES_MIN <= self.metres <= STEP_METRES_MAX
            and self.anchor == "css"
        ):
            raise _shape("metres")
        if not _a_range(self.range, above_zero=self.anchor != "css"):
            raise _shape("range")
        if (self.anchor == "lthr") != (self.power_equivalent is not None):
            raise _shape("power_equivalent")
        if self.power_equivalent is not None and not _a_range(
            self.power_equivalent, above_zero=True
        ):
            raise _shape("power_equivalent")


@dataclass(frozen=True)
class WrittenRepeat:
    """Steps done `repeat` times over (`REPEAT_MIN` to `REPEAT_MAX`): 1 to
    `REPEAT_STEPS_MAX` steps, never a repeat."""

    repeat: int
    steps: tuple[WrittenStep, ...]

    def __post_init__(self) -> None:
        if not (_whole(self.repeat) and REPEAT_MIN <= self.repeat <= REPEAT_MAX):
            raise _shape("repeat")
        if not isinstance(self.steps, tuple) or not 1 <= len(self.steps) <= REPEAT_STEPS_MAX:
            raise _shape("steps")
        for index, one in enumerate(self.steps):
            if not isinstance(one, WrittenStep):
                raise _shape(f"steps[{index}]")


WrittenItem = WrittenStep | WrittenRepeat


def _placed(items: Sequence[WrittenItem]) -> Iterable[tuple[str, WrittenStep]]:
    """Each step once with where it is, a repeat's steps by the repeat's place and theirs."""
    for index, item in enumerate(items):
        if isinstance(item, WrittenRepeat):
            for inner, one in enumerate(item.steps):
                yield f"steps[{index}].steps[{inner}]", one
        else:
            yield f"steps[{index}]", item


@dataclass(frozen=True)
class WrittenSession:
    """A session as the coach writes it.

    `day` is a date and `start` a whole minute on the athlete's clock ("HH:MM"). The
    environment is one of the sport's; `title` one line of 1 to `WRITTEN_TITLE_MAX`
    characters and `purpose` one of 1 to `WRITTEN_PURPOSE_MAX`; `long` says it is the
    week's long session of its sport. 1 to `STEPS_MAX` steps or repeats; every step
    against one of the sport's anchors, all against the same one (the workout text
    writes one kind of target a session), and a session of steps by time lasts at most
    `SESSION_SECONDS_MAX` (one with steps by distance is held to it when built, which
    knows the CSS). Whether the day is inside the week and not passed is the draft's
    check (`week_as_written`).
    """

    day: date
    start: time
    sport: Sport
    environment: Environment
    title: str
    purpose: str
    steps: tuple[WrittenItem, ...]
    long: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.day, date) or isinstance(self.day, datetime):
            raise _shape("day")
        if (
            not isinstance(self.start, time)
            or self.start.tzinfo is not None
            or self.start.second
            or self.start.microsecond
        ):
            raise _shape("start")
        if self.sport not in get_args(Sport):
            raise _shape("sport")
        if self.environment not in ENVIRONMENTS[self.sport]:
            raise _shape("environment")
        if not one_line(self.title, WRITTEN_TITLE_MAX):
            raise _shape("title")
        if not one_line(self.purpose, WRITTEN_PURPOSE_MAX):
            raise _shape("purpose")
        if not isinstance(self.long, bool):
            raise _shape("long")
        if not isinstance(self.steps, tuple) or not 1 <= len(self.steps) <= STEPS_MAX:
            raise _shape("steps")
        for index, item in enumerate(self.steps):
            if not isinstance(item, WrittenStep | WrittenRepeat):
                raise _shape(f"steps[{index}]")
        anchors: set[str] = set()
        for where, one in _placed(self.steps):
            if one.anchor not in ANCHORS[self.sport]:
                raise _shape(f"{where}.anchor")
            anchors.add(one.anchor)
            if len(anchors) > 1:
                raise _shape(f"{where}.anchor")
        by_time = all(one.seconds is not None for _, one in _placed(self.steps))
        if by_time and _written_seconds(self.steps) > SESSION_SECONDS_MAX:
            raise _shape("steps")


def _written_seconds(items: Sequence[WrittenItem]) -> int:
    total = 0
    for item in items:
        if isinstance(item, WrittenRepeat):
            total += item.repeat * sum(one.seconds or 0 for one in item.steps)
        else:
            total += item.seconds or 0
    return total


# --- reading a session from JSON-like values ---------------------------------------------------

_SESSION_FIELDS = frozenset(
    {"day", "start", "sport", "environment", "title", "purpose", "long", "steps"}
)
_STEP_FIELDS = frozenset({"kind", "seconds", "metres", "anchor", "range", "power_equivalent"})
_REPEAT_FIELDS = frozenset({"repeat", "steps"})


def _a_day(value: object) -> date:
    if not isinstance(value, str):
        raise _shape("day")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise _shape("day") from None


def _a_start(value: object) -> time:
    if (
        not isinstance(value, str)
        or len(value) != 5
        or value[2] != ":"
        or not (value[:2] + value[3:]).isdigit()
    ):
        raise _shape("start")
    hour, minute = int(value[:2]), int(value[3:])
    if hour > 23 or minute > 59:
        raise _shape("start")
    return time(hour, minute)


def _a_pair(value: object, where: str) -> tuple[float, float]:
    if not isinstance(value, list | tuple) or len(value) != 2:
        raise _shape(where)
    low, high = value
    if not (_number(low) and _number(high)):
        raise _shape(where)
    return (float(low), float(high))


def _a_step(value: object) -> WrittenStep:
    if not isinstance(value, Mapping) or not set(value) <= _STEP_FIELDS:
        raise _shape("")
    for name in ("kind", "anchor", "range"):
        if name not in value:
            raise _shape(name)
    equivalent = value.get("power_equivalent")
    return WrittenStep(
        kind=value["kind"],
        anchor=value["anchor"],
        range=_a_pair(value["range"], "range"),
        seconds=value.get("seconds"),
        metres=value.get("metres"),
        power_equivalent=None if equivalent is None else _a_pair(equivalent, "power_equivalent"),
    )


def _an_item(value: object) -> WrittenItem:
    if isinstance(value, Mapping) and "repeat" in value:
        if not set(value) <= _REPEAT_FIELDS:
            raise _shape("")
        steps = value.get("steps")
        if not isinstance(steps, list | tuple):
            raise _shape("steps")
        inner: list[WrittenStep] = []
        for index, one in enumerate(steps):
            if isinstance(one, Mapping) and "repeat" in one:
                raise _shape(f"steps[{index}].repeat")
            try:
                inner.append(_a_step(one))
            except Refused as refused:
                raise Refused(refused.refusal.within(f"steps[{index}]")) from None
        return WrittenRepeat(repeat=value["repeat"], steps=tuple(inner))
    return _a_step(value)


def parse_session(value: object) -> WrittenSession:
    """A written session from JSON-like values, with section 1's field names: `day` an ISO
    date, `start` "HH:MM", each step `{kind, seconds | metres, anchor, range,
    power_equivalent}` and each repeat `{repeat, steps}`; ranges as lists of two numbers.
    Raises `Refused` (`not_a_shape`), its `where` named from the session; an unknown
    field is refused where it is."""
    if not isinstance(value, Mapping):
        raise _shape("")
    unknown = sorted(str(one) for one in set(value) - _SESSION_FIELDS)
    if unknown:
        raise _shape(unknown[0])
    for name in ("day", "start", "sport", "environment", "title", "purpose", "steps"):
        if name not in value:
            raise _shape(name)
    steps = value["steps"]
    if not isinstance(steps, list | tuple):
        raise _shape("steps")
    items: list[WrittenItem] = []
    for index, one in enumerate(steps):
        try:
            items.append(_an_item(one))
        except Refused as refused:
            raise Refused(refused.refusal.within(f"steps[{index}]")) from None
    return WrittenSession(
        day=_a_day(value["day"]),
        start=_a_start(value["start"]),
        sport=value["sport"],
        environment=value["environment"],
        title=value["title"],
        purpose=value["purpose"],
        steps=tuple(items),
        long=value.get("long", False),
    )


def _range_json(bounds: tuple[float, float]) -> list[float]:
    return [bounds[0], bounds[1]]


def _step_json(one: WrittenStep) -> dict[str, Any]:
    found: dict[str, Any] = {"kind": one.kind}
    if one.seconds is not None:
        found["seconds"] = one.seconds
    else:
        found["metres"] = one.metres
    found["anchor"] = one.anchor
    found["range"] = _range_json(one.range)
    if one.power_equivalent is not None:
        found["power_equivalent"] = _range_json(one.power_equivalent)
    return found


def session_json(one: WrittenSession) -> dict[str, Any]:
    """The session as JSON-like values, which `parse_session` reads back equal."""
    return {
        "day": one.day.isoformat(),
        "start": one.start.strftime("%H:%M"),
        "sport": one.sport,
        "environment": one.environment,
        "title": one.title,
        "purpose": one.purpose,
        "long": one.long,
        "steps": [
            {"repeat": item.repeat, "steps": [_step_json(step) for step in item.steps]}
            if isinstance(item, WrittenRepeat)
            else _step_json(item)
            for item in one.steps
        ],
    }


# --- the derived numbers -----------------------------------------------------------------------

_ZONE_ORDER = {zone: at for at, zone in enumerate(ZONES)}


def category_of(items: Iterable[Item]) -> Category:
    """A written session's category: the highest zone a work step reaches, each step zoned
    by the middle of its range against its own anchor's boundaries
    (`app.planner.zones.zone_of`, the zones W-DIST counts time in); low when the session
    has no work step.

    Measured against every key and fill template of the four methodology files, phase
    overrides included, on 2026-12-11 (`tests/planner/test_written.py`): the rule gives
    the file's own category to all 61 of them (37 key, 24 fill; a fill template's one
    target counted as its work), and to none differently. Taking the highest zone of any
    step, not only work steps, agrees on all 61 too; work steps are the rule because a
    warm-up or recovery that touches a higher zone does not make a session hard.
    """
    highest: Category = "low"
    for item in items:
        steps = item.steps if isinstance(item, PlannedRepeat) else (item,)
        for one in steps:
            if one.kind != "work":
                continue
            zone = zone_of(one.anchor, one.range)
            if _ZONE_ORDER[zone] > _ZONE_ORDER[highest]:
                highest = zone
    return highest


def reason_of(key: bool, long: bool) -> Reason:
    """`key` for a key session, else `long` for the week's long session, else `fill`."""
    if key:
        return "key"
    return "long" if long else "fill"


def _built_step(one: WrittenStep, snapshot: Snapshot) -> PlannedStep:
    resolved = resolve(one.anchor, one.range, snapshot)
    if resolved is None:
        raise Refused(WrittenRefusal("no_threshold", "anchor"))
    least, most = target_bounds(one.anchor)
    if resolved[0] < least or resolved[1] > most:
        raise Refused(WrittenRefusal("target_out_of_bounds", "range"))
    seconds = one.seconds
    if one.metres is not None:
        # A step by distance is against CSS, and the target resolved, so the CSS is there
        # and the pace at the middle of the range within the bounds, above zero.
        css = snapshot.css
        if css is None:
            raise Refused(WrittenRefusal("no_threshold", "anchor"))
        seconds = seconds_by_distance(one.metres, one.range, css)
    if seconds is None:
        # Cannot happen: a step has seconds or metres (`WrittenStep`).
        raise _shape("seconds")
    return PlannedStep(
        kind=one.kind,
        seconds=seconds,
        anchor=one.anchor,
        range=one.range,
        power_equivalent=one.power_equivalent,
        resolved=resolved,
        metres=one.metres,
    )


def build(one: WrittenSession, *, snapshot: Snapshot) -> PlannedSession:
    """The planned session the written one is, against the snapshot's thresholds.

    Each step's target resolved (`targets.resolve`), a swim step by distance given the
    seconds its metres take (`targets.seconds_by_distance`), the planned load
    (`load.planned_load`), the category (`category_of`), key when the category is above
    low, and the reason (`reason_of`). No template, no level; `written` holds the title
    and the purpose.

    Raises `Refused`, its `where` named from the session: `no_threshold` when the
    snapshot lacks a step's anchor; `target_out_of_bounds` when a resolved end is
    outside S-TARGET's sane bounds (`app.validation.week.target_bounds`); `not_a_shape`
    at `steps` when the whole session lasts more than `SESSION_SECONDS_MAX`.
    """
    items: list[Item] = []
    for index, item in enumerate(one.steps):
        if isinstance(item, WrittenRepeat):
            inner: list[PlannedStep] = []
            for at, step in enumerate(item.steps):
                try:
                    inner.append(_built_step(step, snapshot))
                except Refused as refused:
                    raise Refused(refused.refusal.within(f"steps[{index}].steps[{at}]")) from None
            items.append(PlannedRepeat(count=item.repeat, steps=tuple(inner)))
        else:
            try:
                items.append(_built_step(item, snapshot))
            except Refused as refused:
                raise Refused(refused.refusal.within(f"steps[{index}]")) from None
    steps = tuple(items)
    category = category_of(steps)
    key = category != "low"
    session = PlannedSession(
        day=one.day,
        start=one.start,
        sport=one.sport,
        environment=one.environment,
        template_id=None,
        level=None,
        key=key,
        reason=reason_of(key, one.long),
        category=category,
        steps=steps,
        load=planned_load(one.sport, steps, snapshot),
        snapshot=snapshot,
        written=Written(title=one.title, purpose=one.purpose),
    )
    if session.seconds > SESSION_SECONDS_MAX:
        raise _shape("steps")
    return session


# --- the week as the coach's sessions would leave it ------------------------------------------


class HeldSession(Protocol):
    """A stored session of the week as the draft reads it: what `app.editing.commands.Held`
    holds. `id` None is a session no table holds yet."""

    @property
    def id(self) -> UUID | None: ...

    @property
    def session(self) -> PlannedSession: ...

    @property
    def locked(self) -> bool: ...

    @property
    def status(self) -> str: ...


@dataclass(frozen=True)
class WrittenWeek[H: HeldSession]:
    """The week as a draft leaves it.

    `stays` are the held sessions that stay, deleted ones left out, in the order held;
    `removed` those the draft takes away, in the order held; `added` the written
    sessions built, in the order given. `sessions` are the planned sessions of the week
    as it would stand: those that stay and are planned (not skipped), then the added,
    in time order.
    """

    stays: tuple[H, ...]
    removed: tuple[H, ...]
    added: tuple[PlannedSession, ...]

    @property
    def sessions(self) -> tuple[PlannedSession, ...]:
        standing = [one.session for one in self.stays if one.status == "planned"]
        return tuple(
            sorted(
                (*standing, *self.added),
                key=lambda one: (one.day, one.start_seconds, one.end_seconds),
            )
        )


def _absolute(session: PlannedSession) -> tuple[int, int]:
    start = session.day.toordinal() * SECONDS_IN_A_DAY + session.start_seconds
    return start, start + session.seconds


def week_as_written[H: HeldSession](
    held: Sequence[H],
    remove: Sequence[UUID],
    add: Sequence[WrittenSession],
    *,
    remove_all: bool,
    week: Week,
    today: date,
    snapshot: Snapshot,
    trained: Collection[UUID],
) -> WrittenWeek[H] | WrittenRefusal:
    """The week's sessions as they would stand after the draft, or why the draft cannot be.

    `held` are the week's stored sessions, deleted ones included (they are not in the
    week and are passed over). `trained` are the ids of the week's sessions paired with
    an activity (`app.adaptation.matching`): a session already trained is kept like a
    day that has passed (step 2 of stage 4, R265). `remove` names sessions by id; with
    `remove_all`, every held session that is not deleted, not locked, not of a day
    before `today` and not trained goes too, and those stay without an error. Each of
    `add` is built against `snapshot` (`build`).

    Checked in this order, the first found answered, its `where` named from the
    arguments:

    1. Each id of `remove`, in order: `no_such_session` when no held session that is
       not deleted has it (or it is named twice), `locked_session` when it is locked,
       `past_day` when its day is before `today`, `trained_session` when it is among
       `trained`.
    2. Each session of `add`, in order: `outside_the_week` when its day is not one of
       the week's, `past_day` when it is before `today`, then `build`'s refusals.
    3. `overlap`, among the added and the held sessions that stay planned, on the
       athlete's clock: in time order, the first session that overlaps one before it
       where one of the two is added, at the added one (the later when both are);
       one that ends when the next starts does not overlap it. Two held sessions
       that overlap already are not the draft's.
    4. `changes_nothing` when nothing is removed and nothing added.
    """
    standing = [one for one in held if one.status != "deleted"]
    by_id = {one.id: one for one in standing if one.id is not None}
    going: dict[UUID, H] = {}
    for index, session_id in enumerate(remove):
        where = f"remove[{index}]"
        found = by_id.get(session_id)
        if found is None or session_id in going:
            return WrittenRefusal("no_such_session", where)
        if found.locked:
            return WrittenRefusal("locked_session", where)
        if found.session.day < today:
            return WrittenRefusal("past_day", where)
        if session_id in trained:
            return WrittenRefusal("trained_session", where)
        going[session_id] = found
    if remove_all:
        for one in standing:
            if (
                one.id is not None
                and not one.locked
                and one.session.day >= today
                and one.id not in trained
                and one.id not in going
            ):
                going[one.id] = one
    added: list[PlannedSession] = []
    for index, written in enumerate(add):
        where = f"add[{index}]"
        if not week.first_day <= written.day <= week.last_day:
            return WrittenRefusal("outside_the_week", f"{where}.day")
        if written.day < today:
            return WrittenRefusal("past_day", f"{where}.day")
        try:
            added.append(build(written, snapshot=snapshot))
        except Refused as refused:
            return refused.refusal.within(where)
    stays = tuple(one for one in standing if one.id is None or one.id not in going)
    timed: list[tuple[int, int, int | None]] = [
        (*_absolute(one.session), None) for one in stays if one.status == "planned"
    ]
    timed.extend((*_absolute(one), index) for index, one in enumerate(added))
    timed.sort(key=lambda one: (one[0], one[1]))
    for at, (start, _end, added_at) in enumerate(timed):
        for _start, earlier_end, earlier in timed[:at]:
            if start < earlier_end and (added_at is not None or earlier is not None):
                named = added_at if added_at is not None else earlier
                return WrittenRefusal("overlap", f"add[{named}]")
    if not going and not added:
        return WrittenRefusal("changes_nothing")
    removed = tuple(one for one in standing if one.id is not None and one.id in going)
    return WrittenWeek(stays=stays, removed=removed, added=tuple(added))
