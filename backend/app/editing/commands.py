"""The commands that edit a generated week, as pure functions (spec 12.1, step 11 of stage 3).

`apply` takes every stored session of a week, deleted ones included, and a list
of commands, and answers the sessions as the commands leave them or a
`Refusal`. No table, no clock, no client: the same inputs give an equal answer.

A session is made from the methodology file the week was made with and the
thresholds of the plan's snapshot (the athlete, 2026-12-07: a session added or
replaced takes the thresholds the week was made with), through the planner's
own `key_session`, `fill_session`, `can_resolve` and `title_of`; no rule of
theirs is written again here. Whether the edited week breaks a rule is the
validator's: a command refuses only what cannot be at all, with a fixed
sentence of `SENTENCES` that holds no number and nothing of the athlete's.

A session changed by hand (moved, swapped, replaced, resized or set to another
level) becomes `manual` and locked. Skipping, deleting, locking and unlocking
change only their own field.

Since step 13 of stage 3 a stored change can be reverted (`RevertChange`, spec
12.4): every session the change touched becomes exactly what it was before it,
and every session it added is deleted. A revert makes nothing anew; it reads only
the change as stored (`Change`), which `Editing` holds by id.
"""

import dataclasses
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time
from types import MappingProxyType
from typing import Literal, get_args
from uuid import UUID

from app.athlete.week import Week, week_of
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import PHASE_NAMES, FillTemplate, KeyTemplate, PhaseName, Sport
from app.planner.model import SECONDS_IN_A_DAY, PlannedSession, Snapshot
from app.planner.plan import title_of
from app.planner.sessions import can_resolve, fill_session, key_session

# Who made a session as it stands: the week builder, or the athlete by hand.
Origin = Literal["engine", "manual"]
# A session planned, skipped (kept and marked, adding nothing) or deleted (shown
# nowhere, its row kept), as `planned_session.status` holds it.
Status = Literal["planned", "skipped", "deleted"]

# The order sports are listed in everywhere (`app.athlete.profile`).
_SPORT_ORDER: tuple[Sport, ...] = get_args(Sport)

# A session's length set by hand is a whole number of minutes, from one minute
# to a whole day, both included.
_MINUTE = 60

RefusalCase = Literal[
    "no_such_session",
    "skipped_session",
    "past_session",
    "outside_the_week",
    "past_day",
    "same_session",
    "no_such_template",
    "sport_not_planned",
    "no_threshold",
    "no_levels",
    "no_such_level",
    "key_length",
    "not_a_length",
    "revert_not_alone",
    "no_such_change",
    "already_as_before",
    "past_change",
    "changes_nothing",
]

# One fixed sentence a case, with no number, nothing of the athlete's and no
# full stop at the end, as the other refusals of the application.
SENTENCES: dict[RefusalCase, str] = {
    "no_such_session": "There is no such session in this week",
    "skipped_session": "A skipped session is not changed",
    "past_session": "A session of a day that has passed is not changed",
    "outside_the_week": "A session stays in its own week",
    "past_day": "A session is not moved to a day that has passed",
    "same_session": "A session is not swapped with itself",
    "no_such_template": "This week's methodology has no such template",
    "sport_not_planned": "That sport is not in this week's plan",
    "no_threshold": "The thresholds this week was made with cannot make that session",
    "no_levels": "That template has no levels",
    "no_such_level": "That template has no such level",
    "key_length": "A key session's length follows its level",
    "not_a_length": "A session lasts a whole number of minutes, within one day",
    # A revert's refusals (rulings approved with the plan, step 13 of stage 3), in
    # the order they are checked.
    "revert_not_alone": "A change is reverted on its own",
    "no_such_change": "There is no such change of this week",
    "already_as_before": "The sessions of that change are already as they were before it",
    "past_change": "A change that reaches a day that has passed is not reverted",
    "changes_nothing": "This change leaves the week as it was",
}


def _whole(value: object) -> bool:
    # True and False are ints to Python, and never a level or a number of seconds.
    return isinstance(value, int) and not isinstance(value, bool)


def _a_start(start: object) -> None:
    if not isinstance(start, time) or start.tzinfo is not None or start.microsecond:
        raise ValueError("a start is a whole second on a clock with no zone")


def _a_day(day: object) -> None:
    # A datetime is a date to Python, and never a day.
    if not isinstance(day, date) or isinstance(day, datetime):
        raise ValueError("a day is a date")


def _an_id(value: object) -> None:
    if not isinstance(value, UUID):
        raise ValueError("a session is named by its id")


def _a_level(level: object, *, optional: bool) -> None:
    if level is None and optional:
        return
    if not _whole(level):
        raise ValueError("a level is the whole number of its index")


@dataclass(frozen=True)
class Held:
    """A stored session as editing reads it.

    `id` is the row's, or None for a session a command of the list added and no
    table holds yet: such a session is `manual`, locked and planned. `title` is
    its template's name when it was made.
    """

    id: UUID | None
    session: PlannedSession
    title: str
    origin: Origin
    locked: bool
    status: Status

    def __post_init__(self) -> None:
        if self.id is not None:
            _an_id(self.id)
        if not isinstance(self.session, PlannedSession):
            raise ValueError("a held session holds a planned session")
        if not isinstance(self.title, str) or not self.title.strip():
            raise ValueError("a held session has a title")
        if self.origin not in get_args(Origin):
            raise ValueError("a session's origin is engine or manual")
        if not isinstance(self.locked, bool):
            raise ValueError("a session is locked or not")
        if self.status not in get_args(Status):
            raise ValueError("a session's status is planned, skipped or deleted")
        if self.id is None and (
            self.origin != "manual" or not self.locked or self.status != "planned"
        ):
            raise ValueError("a session with no id was added by hand: manual, locked, planned")


@dataclass(frozen=True)
class MoveSession:
    session: UUID
    day: date
    start: time

    def __post_init__(self) -> None:
        _an_id(self.session)
        _a_day(self.day)
        _a_start(self.start)


@dataclass(frozen=True)
class SwapSessions:
    one: UUID
    other: UUID

    def __post_init__(self) -> None:
        _an_id(self.one)
        _an_id(self.other)


@dataclass(frozen=True)
class ReplaceSession:
    session: UUID
    template: str
    level: int | None

    def __post_init__(self) -> None:
        _an_id(self.session)
        if not isinstance(self.template, str):
            raise ValueError("a template is named by its id")
        _a_level(self.level, optional=True)


@dataclass(frozen=True)
class ResizeSession:
    session: UUID
    seconds: int

    def __post_init__(self) -> None:
        _an_id(self.session)
        if not _whole(self.seconds):
            raise ValueError("a length is a whole number of seconds")


@dataclass(frozen=True)
class ChangeLevel:
    session: UUID
    level: int

    def __post_init__(self) -> None:
        _an_id(self.session)
        _a_level(self.level, optional=False)


@dataclass(frozen=True)
class SkipSession:
    session: UUID

    def __post_init__(self) -> None:
        _an_id(self.session)


@dataclass(frozen=True)
class DeleteSession:
    session: UUID

    def __post_init__(self) -> None:
        _an_id(self.session)


@dataclass(frozen=True)
class LockSession:
    session: UUID

    def __post_init__(self) -> None:
        _an_id(self.session)


@dataclass(frozen=True)
class UnlockSession:
    session: UUID

    def __post_init__(self) -> None:
        _an_id(self.session)


@dataclass(frozen=True)
class AddSession:
    day: date
    start: time
    template: str
    level: int | None
    seconds: int | None

    def __post_init__(self) -> None:
        _a_day(self.day)
        _a_start(self.start)
        if not isinstance(self.template, str):
            raise ValueError("a template is named by its id")
        _a_level(self.level, optional=True)
        if self.seconds is not None and not _whole(self.seconds):
            raise ValueError("a length is a whole number of seconds, or none")


@dataclass(frozen=True)
class RevertChange:
    """The revert of a stored change of the week's plan, named by its id (spec 12.4).

    A ruling approved with the plan: a revert is a command like the others, sent
    alone in its list, previewed and applied through the same routes."""

    change: UUID

    def __post_init__(self) -> None:
        if not isinstance(self.change, UUID):
            raise ValueError("a change is named by its id")


Command = (
    MoveSession
    | SwapSessions
    | ReplaceSession
    | ResizeSession
    | ChangeLevel
    | SkipSession
    | DeleteSession
    | LockSession
    | UnlockSession
    | AddSession
    | RevertChange
)


@dataclass(frozen=True)
class Change:
    """A stored change as the commands read it, from its `before` and `after` columns.

    `before` holds every stored session the change touched, as it was; `after` the
    same sessions as they became, in the same order, then each session the change
    added. Every session in it has its id: the added ones carry the ids their rows
    were stored with.
    """

    before: tuple[Held, ...]
    after: tuple[Held, ...]

    def __post_init__(self) -> None:
        for sessions in (self.before, self.after):
            if not isinstance(sessions, tuple) or not all(
                isinstance(one, Held) for one in sessions
            ):
                raise ValueError("a change holds tuples of held sessions")
            if any(one.id is None for one in sessions):
                raise ValueError("every session of a stored change has its id")
            if len({one.id for one in sessions}) != len(sessions):
                raise ValueError("a session is once in a change's before and once in its after")
        if len(self.after) < len(self.before):
            raise ValueError("a change's after holds every session of its before")
        if [one.id for one in self.after[: len(self.before)]] != [one.id for one in self.before]:
            raise ValueError("a change's after names the sessions of its before first, in order")

    @property
    def added(self) -> tuple[Held, ...]:
        """The sessions the change added, as it left them."""
        return self.after[len(self.before) :]


def change_of(before: Sequence[Held], after: Sequence[Held]) -> Change:
    """The change from a week's sessions before it to the same sessions after it.

    `before` is every stored session of the week as read (as `apply` takes them),
    and `after` those same sessions in the same order as the commands left them,
    then each session added with the id its row is stored with. The change holds
    the sessions whose held value differs, in the order given, then the added ones.
    """
    given = len(before)
    if len(after) < given or [one.id for one in after[:given]] != [one.id for one in before]:
        raise ValueError("a week after a change holds the sessions before it first, in order")
    touched = [at for at in range(given) if after[at] != before[at]]
    return Change(
        before=tuple(before[at] for at in touched),
        after=(*(after[at] for at in touched), *after[given:]),
    )


def _no_changes() -> Mapping[UUID, Change]:
    return MappingProxyType({})


@dataclass(frozen=True)
class Editing:
    """What a list of commands is applied in.

    The week, `today` on the athlete's calendar, the methodology the week was
    made with and the name of the week's phase, the snapshot of the thresholds
    the week was made with, and the sports the plan plans, in the order bike,
    run, swim. `changes` are the plan's stored changes by id, which a revert
    reads (none by default); they are held in a copy that cannot be changed.
    """

    week: Week
    today: date
    methodology: LoadedMethodology
    phase: PhaseName
    snapshot: Snapshot
    sports: tuple[Sport, ...]
    changes: Mapping[UUID, Change] = field(default_factory=_no_changes)

    def __post_init__(self) -> None:
        if not isinstance(self.changes, Mapping) or not all(
            isinstance(key, UUID) and isinstance(value, Change)
            for key, value in self.changes.items()
        ):
            raise ValueError("an editing holds the plan's changes by their ids")
        # A copy behind a read-only view: what the caller holds cannot change it.
        object.__setattr__(self, "changes", MappingProxyType(dict(self.changes)))
        if self.week != week_of(self.week.first_day):
            raise ValueError("a week runs from a Monday to the Sunday after it")
        _a_day(self.today)
        if self.phase not in PHASE_NAMES:
            raise ValueError("a week's phase is base, build, peak or taper")
        if not isinstance(self.snapshot, Snapshot):
            raise ValueError("an editing holds the snapshot its week was made with")
        if not self.sports or self.sports != tuple(
            sport for sport in _SPORT_ORDER if sport in self.sports
        ):
            raise ValueError("a plan plans one sport or more, once each, bike, run, swim in order")


@dataclass(frozen=True)
class Refusal:
    """Why a list of commands was not applied: the index of the command refused, from 0,
    and its case of `SENTENCES`."""

    at: int
    case: RefusalCase


class _Refused(Exception):
    def __init__(self, case: RefusalCase) -> None:
        super().__init__(case)
        self.case = case


def _by_hand(held: Held, session: PlannedSession) -> Held:
    return dataclasses.replace(held, session=session, origin="manual", locked=True)


class _Applying:
    """The sessions as the commands applied so far left them."""

    def __init__(self, sessions: Sequence[Held], editing: Editing) -> None:
        self.held = list(sessions)
        self.given = len(self.held)
        self.editing = editing
        phase = editing.methodology.phase(editing.phase)
        self.keys = phase.key_sessions.templates
        self.fills = phase.fill_sessions.templates

    # --- what every command that names a session checks first --------------------------

    def named(self, session: UUID, *, deleting: bool = False) -> int:
        """The index of the session the id names. Only a session given may be named, and
        the first of them with the id, the ids of the table being unique."""
        found = next((index for index in range(self.given) if self.held[index].id == session), None)
        if found is None or self.held[found].status == "deleted":
            raise _Refused("no_such_session")
        if self.held[found].status == "skipped" and not deleting:
            raise _Refused("skipped_session")
        if self.held[found].session.day < self.editing.today:
            raise _Refused("past_session")
        return found

    # --- what a day and a template are checked for --------------------------------------

    def a_day(self, day: date) -> None:
        if not self.editing.week.first_day <= day <= self.editing.week.last_day:
            raise _Refused("outside_the_week")
        if day < self.editing.today:
            raise _Refused("past_day")

    def template(self, template_id: str) -> KeyTemplate | FillTemplate:
        templates: tuple[KeyTemplate | FillTemplate, ...] = (*self.keys, *self.fills)
        found = next((one for one in templates if one.id == template_id), None)
        if found is None:
            raise _Refused("no_such_template")
        if found.sport not in self.editing.sports:
            raise _Refused("sport_not_planned")
        self.resolvable(found)
        return found

    def resolvable(self, template: KeyTemplate | FillTemplate) -> None:
        if not can_resolve(template, self.editing.snapshot):
            raise _Refused("no_threshold")

    @staticmethod
    def level(template: KeyTemplate, level: int | None) -> int | None:
        """The level a key session of the template takes when `level` is asked: its first
        when none is, and none for a template without levels."""
        if template.levels is None:
            if level is not None:
                raise _Refused("no_levels")
            return None
        if level is None:
            return 0
        if not 0 <= level < len(template.levels):
            raise _Refused("no_such_level")
        return level

    def easy_template_of(self, session: PlannedSession) -> FillTemplate | None:
        """The easy template of the week's phase a session was made from, or None when the
        phase has none of its id."""
        return next((one for one in self.fills if one.id == session.template_id), None)

    def key_template_of(self, session: PlannedSession) -> KeyTemplate | None:
        """The key template of the week's phase a session was made from, or None when the
        phase has none of its id."""
        return next((one for one in self.keys if one.id == session.template_id), None)

    @staticmethod
    def a_length(seconds: int | None) -> int:
        if seconds is None or seconds % _MINUTE or not _MINUTE <= seconds <= SECONDS_IN_A_DAY:
            raise _Refused("not_a_length")
        return seconds

    # --- the commands -------------------------------------------------------------------

    def apply(self, command: Command) -> None:
        match command:
            case MoveSession():
                self.move(command)
            case SwapSessions():
                self.swap(command)
            case ReplaceSession():
                self.replace(command)
            case ResizeSession():
                self.resize(command)
            case ChangeLevel():
                self.change_level(command)
            case SkipSession():
                index = self.named(command.session)
                self.held[index] = dataclasses.replace(self.held[index], status="skipped")
            case DeleteSession():
                index = self.named(command.session, deleting=True)
                self.held[index] = dataclasses.replace(self.held[index], status="deleted")
            case LockSession():
                index = self.named(command.session)
                self.held[index] = dataclasses.replace(self.held[index], locked=True)
            case UnlockSession():
                index = self.named(command.session)
                self.held[index] = dataclasses.replace(self.held[index], locked=False)
            case AddSession():
                self.add(command)
            case RevertChange():
                self.revert(command)

    def move(self, command: MoveSession) -> None:
        index = self.named(command.session)
        self.a_day(command.day)
        held = self.held[index]
        moved = dataclasses.replace(held.session, day=command.day, start=command.start)
        self.held[index] = _by_hand(held, moved)

    def swap(self, command: SwapSessions) -> None:
        one = self.named(command.one)
        other = self.named(command.other)
        if command.one == command.other:
            raise _Refused("same_session")
        first, second = self.held[one], self.held[other]
        a, b = first.session, second.session
        self.held[one] = _by_hand(
            first, dataclasses.replace(a, day=b.day, start=b.start, brick=b.brick)
        )
        self.held[other] = _by_hand(
            second, dataclasses.replace(b, day=a.day, start=a.start, brick=a.brick)
        )

    def made(
        self,
        template: KeyTemplate | FillTemplate,
        level: int | None,
        seconds: int,
        *,
        day: date,
        start: time,
        long: bool,
        brick: int | None,
    ) -> PlannedSession:
        """A session of the template, its level or its length already checked."""
        snapshot = self.editing.snapshot
        if isinstance(template, KeyTemplate):
            made = key_session(template, level, day=day, start=start, snapshot=snapshot)
            return dataclasses.replace(made, brick=brick)
        return fill_session(
            template, seconds, day=day, start=start, snapshot=snapshot, long=long, brick=brick
        )

    def replace(self, command: ReplaceSession) -> None:
        index = self.named(command.session)
        template = self.template(command.template)
        held = self.held[index]
        old = held.session
        if isinstance(template, KeyTemplate):
            level = self.level(template, command.level)
        elif command.level is not None:
            raise _Refused("no_levels")
        else:
            level = None
        new = self.made(
            template,
            level,
            old.seconds,
            day=old.day,
            start=old.start,
            long=old.reason == "long" and template.sport == old.sport,
            brick=old.brick,
        )
        self.held[index] = dataclasses.replace(
            _by_hand(held, new), title=title_of(self.editing.methodology, new)
        )

    def resize(self, command: ResizeSession) -> None:
        index = self.named(command.session)
        held = self.held[index]
        old = held.session
        if old.key:
            raise _Refused("key_length")
        seconds = self.a_length(command.seconds)
        template = self.easy_template_of(old)
        if template is None:
            raise _Refused("no_such_template")
        self.resolvable(template)
        new = fill_session(
            template,
            seconds,
            day=old.day,
            start=old.start,
            snapshot=self.editing.snapshot,
            long=old.reason == "long",
            brick=old.brick,
        )
        self.held[index] = _by_hand(held, new)

    def change_level(self, command: ChangeLevel) -> None:
        index = self.named(command.session)
        held = self.held[index]
        old = held.session
        if not old.key:
            raise _Refused("no_levels")
        template = self.key_template_of(old)
        if template is None:
            raise _Refused("no_such_template")
        if template.levels is None:
            raise _Refused("no_levels")
        level = self.level(template, command.level)
        self.resolvable(template)
        new = self.made(
            template, level, 0, day=old.day, start=old.start, long=False, brick=old.brick
        )
        self.held[index] = _by_hand(held, new)

    def add(self, command: AddSession) -> None:
        self.a_day(command.day)
        template = self.template(command.template)
        if isinstance(template, KeyTemplate):
            if command.seconds is not None:
                raise _Refused("key_length")
            level = self.level(template, command.level)
            seconds = 0
        else:
            if command.level is not None:
                raise _Refused("no_levels")
            level = None
            seconds = self.a_length(command.seconds)
        new = self.made(
            template,
            level,
            seconds,
            day=command.day,
            start=command.start,
            long=False,
            brick=None,
        )
        self.held.append(
            Held(
                id=None,
                session=new,
                title=title_of(self.editing.methodology, new),
                origin="manual",
                locked=True,
                status="planned",
            )
        )

    def revert(self, command: RevertChange) -> None:
        """Every session of the change set back: a session of its `before` becomes exactly
        that held value, every field, origin, lock and status included; a session it added
        keeps every field and becomes `deleted` (a ruling approved with the plan). Only the
        sessions not already so are set, and only they are looked at for a day that has
        passed, now or once set back (decided by the athlete on 2026-12-08, step 13 of
        stage 3: such a change is not reverted, whole). Nothing is made anew: no template,
        no snapshot, and a session set back is not made `manual` or locked by it."""
        change = self.editing.changes.get(command.change)
        if change is None:
            raise _Refused("no_such_change")
        wanted: list[tuple[int, Held]] = [(self.stored(one), one) for one in change.before]
        for one in change.added:
            at = self.stored(one)
            wanted.append((at, dataclasses.replace(self.held[at], status="deleted")))
        setting = [(at, one) for at, one in wanted if self.held[at] != one]
        if not setting:
            raise _Refused("already_as_before")
        today = self.editing.today
        if any(self.held[at].session.day < today or one.session.day < today for at, one in setting):
            raise _Refused("past_change")
        for at, one in setting:
            self.held[at] = one

    def stored(self, one: Held) -> int:
        """The index of the session given with the id of a session of a stored change.

        No row of a week is ever deleted (a deleted session is a status), so every
        session a stored change of the week names is among the sessions given; one
        that is not is a fault of the caller, not a refusal, and raises."""
        found = next((at for at in range(self.given) if self.held[at].id == one.id), None)
        if found is None:
            raise LookupError("a session of a stored change is not among the week's sessions")
        return found


def apply(
    sessions: Sequence[Held], commands: Sequence[Command], editing: Editing
) -> tuple[Held, ...] | Refusal:
    """The week's sessions as the commands, applied in order, leave them, or a refusal.

    `sessions` are every stored session of the week, deleted ones included. Each
    command works on what the ones before it left; the first that cannot be
    applied refuses the whole list, `at` its index. The answer holds every session
    given, in the order given, changed or not, then the sessions added, in the
    order added. A list that leaves every session as it was given and adds none,
    an empty one too, is refused as `changes_nothing`, `at` its last index (0 for
    an empty list).

    A revert stands alone in its list: a list holding one and any other command,
    a second revert included, is refused as `revert_not_alone` before any command
    of it is applied, `at` the index of its first revert (a ruling approved with
    the plan). A revert alone never reaches `changes_nothing`: it is refused as
    `already_as_before` first when it would set no session.
    """
    reverts = [at for at, command in enumerate(commands) if isinstance(command, RevertChange)]
    if reverts and len(commands) > 1:
        return Refusal(at=reverts[0], case="revert_not_alone")
    applying = _Applying(sessions, editing)
    for at, command in enumerate(commands):
        try:
            applying.apply(command)
        except _Refused as refused:
            return Refusal(at=at, case=refused.case)
    answer = tuple(applying.held)
    if answer == tuple(sessions):
        return Refusal(at=max(len(commands) - 1, 0), case="changes_nothing")
    return answer
