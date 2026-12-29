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

Since step 14 of stage 3 a week can be made again around what is kept
(`RegenerateWeek`, "Make again"), by the week builder itself with the week as
`Editing.rebuild` gives it, and set on the thresholds in force
(`ApplyThreshold`, "Apply thresholds") by the planner's own `on_thresholds`.
A benchmark ride (step B2) is left as it is by both: it is ridden at the same watts
every time, and only the athlete puts one in a week or takes it out. Both are
changes of the week like any other, each alone in its list (decided by the athlete
on 2026-12-09, step 14 of stage 3).
"""

import dataclasses
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time
from types import MappingProxyType
from typing import Literal, get_args
from uuid import UUID

from app.athlete.week import Week, week_of
from app.methodology.benchmark_rides import Benchmark, is_benchmark
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import (
    PHASE_NAMES,
    FillTemplate,
    KeyTemplate,
    NamedFormat,
    PhaseName,
    Sport,
)
from app.methodology.threshold_tests import LoadedThresholdTests
from app.planner.distance import hold_distance, planned_phase
from app.planner.model import SECONDS_IN_A_DAY, PlannedSession, Snapshot
from app.planner.plan import refusal_text, title_of
from app.planner.schedule import free_windows
from app.planner.sessions import (
    benchmark_session,
    can_resolve,
    can_set,
    fill_session,
    key_session,
    on_thresholds,
)
from app.planner.week import BuiltWeek, WeekInputs, build_week
from app.planner.week import Refusal as WeekRefusal
from app.planner.written import WrittenRefusal, WrittenSession, week_as_written

# Who made a session as it stands: the week builder, the athlete by hand, or the coach,
# who wrote it (step C4 of the coach). A session the coach wrote stays the coach's when
# moved or swapped by hand, since it has no template (the table holds a template null
# exactly when the origin is the coach's, migration 0033).
Origin = Literal["engine", "manual", "coach"]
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
    "written_session",
    "revert_not_alone",
    "no_such_change",
    "already_as_before",
    "past_change",
    "regenerate_not_alone",
    "no_day_left",
    "week_not_made",
    "apply_not_alone",
    "thresholds_cannot_make",
    "thresholds_already",
    "write_not_alone",
    "draft_not_written",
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
    # Step C4 of the coach: a session the coach wrote has no template to resize or to
    # set at another level from.
    "written_session": "Ask the coach to change this session",
    # A revert's refusals (rulings approved with the plan, step 13 of stage 3), in
    # the order they are checked.
    "revert_not_alone": "A change is reverted on its own",
    "no_such_change": "There is no such change of this week",
    "already_as_before": "The sessions of that change are already as they were before it",
    "past_change": "A change that reaches a day that has passed is not reverted",
    # The refusals of a week made again and of thresholds applied (rulings approved
    # with the plan, step 14 of stage 3), in the order they are checked.
    "regenerate_not_alone": "A week is made again in a change of its own",
    "no_day_left": "That week has no day left to plan",
    # Said only when no refusal of the week builder is carried; otherwise the
    # builder's own sentence is said (`sentence_of`).
    "week_not_made": "No week can be made around the sessions kept",
    "apply_not_alone": "Thresholds are applied in a change of their own",
    "thresholds_cannot_make": "The thresholds in force cannot make a session of this week",
    "thresholds_already": "This week is already on the thresholds in force",
    # The coach's sessions written into the week (step C4 of the coach). Said only when
    # no written refusal is carried; otherwise its own sentence is said (`sentence_of`).
    "write_not_alone": "The coach's sessions are written in a change of their own",
    "draft_not_written": "The coach's sessions cannot be written into this week",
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
    table holds yet: such a session is `manual`, locked and planned when added by
    hand, or the engine's, not locked and planned when a week made again added it
    (a ruling approved with the plan, step 14 of stage 3), or the coach's, not
    locked and planned, when the athlete accepted the coach's draft (step C4 of
    the coach). `title` is its template's name when it was made, or the coach's
    title of a session it wrote.

    The origin is `coach` exactly when the session is written (no template), as
    the table's check holds it.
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
            raise ValueError("a session's origin is engine, manual or coach")
        if (self.origin == "coach") != (self.session.written is not None):
            raise ValueError("a session's origin is the coach's exactly when the coach wrote it")
        if not isinstance(self.locked, bool):
            raise ValueError("a session is locked or not")
        if self.status not in get_args(Status):
            raise ValueError("a session's status is planned, skipped or deleted")
        if self.id is None and (
            self.status != "planned" or self.locked != (self.origin == "manual")
        ):
            raise ValueError(
                "a session with no id was added: by hand, manual, locked and planned, or by "
                "a week made again or the coach's draft, not locked and planned"
            )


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


@dataclass(frozen=True)
class RegenerateWeek:
    """The week made again around what is kept ("Make again", spec 12.1; decided by the
    athlete on 2026-12-09, step 14 of stage 3). It names nothing: what is kept and
    what the week is built from are the editing's (`Editing.rebuild`)."""


@dataclass(frozen=True)
class ApplyThreshold:
    """The week's sessions set on the thresholds in force ("Apply thresholds", spec 12.1;
    a ruling approved with the plan, step 14 of stage 3). It names nothing: the
    thresholds are the editing's (`Editing.thresholds`)."""


@dataclass(frozen=True)
class WriteSessions:
    """The coach's draft written into the week, as the athlete accepted it (step C4 of the
    coach; contract section 5): the sessions of `remove` taken away (marked deleted),
    with `remove_all` every session that is not locked and not of a day gone by too,
    and the sessions of `add` built from what the coach wrote
    (`app.planner.written.week_as_written`) and added, the coach's, not locked.

    It stands alone in its list, as a week made again does: the draft was made against
    the week as a whole and the change it makes is the coach's draft, recorded as such
    (`plan_change.drafted_by`), so no command of the athlete's shares it.
    """

    remove: tuple[UUID, ...]
    add: tuple[WrittenSession, ...]
    remove_all: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.remove, tuple):
            raise ValueError("the sessions a draft removes are a tuple of ids")
        for one in self.remove:
            _an_id(one)
        if not isinstance(self.add, tuple) or not all(
            isinstance(one, WrittenSession) for one in self.add
        ):
            raise ValueError("the sessions a draft adds are a tuple of written sessions")
        if not isinstance(self.remove_all, bool):
            raise ValueError("a draft removes all or not")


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
    | RegenerateWeek
    | ApplyThreshold
    | WriteSessions
)


def sessions_named(command: Command) -> tuple[UUID, ...]:
    """The ids of the stored sessions a command names, in the order of its fields: none for
    an add, a revert, a week made again, thresholds applied and the coach's written
    sessions (whose removals the written rules judge themselves, `trained_session`)."""
    match command:
        case SwapSessions():
            return (command.one, command.other)
        case (
            MoveSession()
            | ReplaceSession()
            | ResizeSession()
            | ChangeLevel()
            | SkipSession()
            | DeleteSession()
            | LockSession()
            | UnlockSession()
        ):
            return (command.session,)
        case _:
            return ()


def names_trained(commands: Sequence[Command], trained: frozenset[UUID]) -> bool:
    """Whether any of the commands names a session already trained (`Editing.trained`, the
    week's sessions paired with an activity today): a change the coach drafts through the
    editor's commands is refused so, when it is drafted and again when it is used (step 9
    of stage 4, ruling 4). The editor by hand never asks it."""
    return any(one in trained for command in commands for one in sessions_named(command))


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
    made with and the name of the week's phase, the week's thresholds, and the
    sports the plan plans, in the order bike, run, swim. `changes` are the plan's
    stored changes by id, which a revert reads (none by default); they are held in
    a copy that cannot be changed.

    `snapshot` is the week's thresholds, which every session a command makes is
    made with: those of the newest change that applied thresholds and is not
    reverted, else the plan's snapshot, the thresholds the week was made with (R12,
    a ruling approved with the plan, step 14 of stage 3; worked out by
    `app.editing.history.week_thresholds`).

    `rebuild` is the week as the week builder takes it, as stored now: every
    day's windows as they hold, nothing kept, and the outline's week with the
    plan's phase, planned days and target; a week made again is built from it
    (`RegenerateWeek`). `thresholds` are the thresholds in force today for the
    plan's sports, which `ApplyThreshold` sets the week on. Both are None by
    default, and a command that needs one is not applied in an editing without
    it: that is the caller's fault, and raises.

    `tests` are the installed threshold tests, by which a session a command makes
    that is a test is titled with the test's name (`title_of`; step 16 of stage 3,
    part 2); None by default, as for an editing of a week whose plan read no marker
    goal.

    `distance` is the distance the plan was made with, as its copy holds it (long
    distance, stage 3), a named triathlon format or None, None by default, or a
    ValueError: the key templates a replace or an add may name are those a plan
    of that distance takes (`app.planner.distance.planned_phase`), never the
    event as it is now. A session's own key template is found by its id in the
    phase's whole list, so a stored session never loses it.

    `trained` are the ids of the week's sessions paired with an activity today
    (`app.adaptation.matching`), read with the week (`app.editing.store.read_week`);
    none by default. The coach's draft reads them (`WriteSessions`, R265; step 2 of
    stage 4), and a week made again keeps them (`RegenerateWeek`, pick 3a of step 8 of
    stage 4): every other command is as it was.

    `not_done` are the ids of the week's standing sessions of days before today that
    no activity carried out (the matching), none by default. A skip, and no other
    command, may name one of them though its day has passed (`past_session` otherwise):
    the rules that adapt the week under way mark a key session not done skipped as they
    make it up (the checker's ruling of step 8 of stage 4). Only their read fills it:
    the editing by hand and the coach's commands leave it empty.

    `benchmark` is the benchmark ride a replace or an add may name beside the templates,
    with the FTP of the athlete's open series, in whole watts, which it is made on
    whatever the week's thresholds are (step B2); None by default, and then its id is no
    template. Its id is a shipped one's, since a stored session is known as a benchmark
    by its id alone (`is_benchmark`).
    """

    week: Week
    today: date
    methodology: LoadedMethodology
    phase: PhaseName
    snapshot: Snapshot
    sports: tuple[Sport, ...]
    changes: Mapping[UUID, Change] = field(default_factory=_no_changes)
    rebuild: WeekInputs | None = None
    thresholds: Snapshot | None = None
    tests: LoadedThresholdTests | None = None
    distance: NamedFormat | None = None
    trained: frozenset[UUID] = frozenset()
    not_done: frozenset[UUID] = frozenset()
    benchmark: tuple[Benchmark, int] | None = None

    def __post_init__(self) -> None:
        hold_distance(self.distance)
        if not isinstance(self.trained, frozenset) or not all(
            isinstance(one, UUID) for one in self.trained
        ):
            raise ValueError("an editing's trained sessions are a frozenset of ids")
        if not isinstance(self.not_done, frozenset) or not all(
            isinstance(one, UUID) for one in self.not_done
        ):
            raise ValueError("an editing's sessions not done are a frozenset of ids")
        if self.not_done & self.trained:
            raise ValueError("a session not done was not trained")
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
        if self.rebuild is not None:
            self._holds_to_the_rebuild(self.rebuild)
        if self.thresholds is not None and not isinstance(self.thresholds, Snapshot):
            raise ValueError("an editing's thresholds in force are a snapshot")
        if self.tests is not None and not isinstance(self.tests, LoadedThresholdTests):
            raise ValueError("an editing's threshold tests are the loaded file")
        if self.benchmark is not None:
            ride, ftp = self.benchmark
            if not isinstance(ride, Benchmark) or not is_benchmark(ride.id):
                raise ValueError("an editing's benchmark is a shipped one")
            if not _whole(ftp) or ftp <= 0:
                raise ValueError("a benchmark's FTP is a whole number of watts above zero")

    def _holds_to_the_rebuild(self, rebuild: WeekInputs) -> None:
        """Refuse a week to build again that is not the editing's own week."""
        if not isinstance(rebuild, WeekInputs):
            raise ValueError("an editing's week to build again is the week builder's inputs")
        if rebuild.methodology is not self.methodology and rebuild.methodology != self.methodology:
            raise ValueError("a week is built again with the methodology it was made with")
        if rebuild.week.phase != self.phase:
            raise ValueError("a week is built again in its own phase")
        if rebuild.week.week != self.week:
            raise ValueError("a week is built again as itself")
        if rebuild.sports != self.sports:
            raise ValueError("a week is built again for the plan's sports")
        if rebuild.snapshot != self.snapshot:
            raise ValueError("a week is built again on the week's thresholds")
        if rebuild.distance != self.distance:
            raise ValueError("a week is built again with the plan's distance")


@dataclass(frozen=True)
class Refusal:
    """Why a list of commands was not applied: the index of the command refused, from 0,
    and its case of `SENTENCES`. `builder` is the week builder's own refusal when a week
    made again could not be built (`week_not_made`), None otherwise; `written` the
    refusal of the coach's draft when it cannot be written into the week
    (`draft_not_written`, step C4 of the coach), None otherwise. A carried refusal's
    sentence is the one said (`sentence_of`)."""

    at: int
    case: RefusalCase
    builder: WeekRefusal | None = None
    written: WrittenRefusal | None = None


def sentence_of(refusal: Refusal) -> str:
    """The one fixed sentence a refusal of the commands is said with, with no full stop at
    the end: the case's of `SENTENCES`; for a week made again that the builder refused,
    the builder's own sentence as a refused Generate says it, what stood in the way
    included (`app.planner.plan.refusal_text`), its last full stop dropped (a ruling
    approved with the plan, step 14 of stage 3); for the coach's draft refused, the
    written refusal's own sentence (`app.planner.written.SENTENCES`), its full stop
    dropped (step C4 of the coach)."""
    if refusal.builder is not None:
        return refusal_text(refusal.builder).removesuffix(".")
    if refusal.written is not None:
        return refusal.written.sentence.removesuffix(".")
    return SENTENCES[refusal.case]


class _Refused(Exception):
    def __init__(
        self,
        case: RefusalCase,
        builder: WeekRefusal | None = None,
        written: WrittenRefusal | None = None,
    ) -> None:
        super().__init__(case)
        self.case = case
        self.builder = builder
        self.written = written


def _by_hand(held: Held, session: PlannedSession) -> Held:
    """The session changed by hand: locked, and `manual`, but for a session the coach wrote
    that stays one (moved or swapped), which stays the coach's (step C4 of the coach)."""
    origin: Origin = "coach" if session.written is not None else "manual"
    return dataclasses.replace(held, session=session, origin=origin, locked=True)


class _Applying:
    """The sessions as the commands applied so far left them."""

    def __init__(self, sessions: Sequence[Held], editing: Editing) -> None:
        self.held = list(sessions)
        self.given = len(self.held)
        self.editing = editing
        phase = editing.methodology.phase(editing.phase)
        # The key templates a replace or an add may name are the plan's group; a
        # session's own is found in the phase's whole list (`key_template_of`).
        self.keys = planned_phase(
            editing.methodology, editing.phase, editing.distance
        ).key_sessions.templates
        self.every_key = phase.key_sessions.templates
        self.fills = phase.fill_sessions.templates
        # The benchmark ride a replace or an add may name, or none.
        self.benchmarks = () if editing.benchmark is None else (editing.benchmark[0],)

    # --- what every command that names a session checks first --------------------------

    def named(self, session: UUID, *, deleting: bool = False, skipping: bool = False) -> int:
        """The index of the session the id names. Only a session given may be named, and
        the first of them with the id, the ids of the table being unique. A skip may name
        a session of a day gone by that is in `Editing.not_done`; nothing else may."""
        found = next((index for index in range(self.given) if self.held[index].id == session), None)
        if found is None or self.held[found].status == "deleted":
            raise _Refused("no_such_session")
        if self.held[found].status == "skipped" and not deleting:
            raise _Refused("skipped_session")
        if self.held[found].session.day < self.editing.today and not (
            skipping and session in self.editing.not_done
        ):
            raise _Refused("past_session")
        return found

    # --- what a day and a template are checked for --------------------------------------

    def a_day(self, day: date) -> None:
        if not self.editing.week.first_day <= day <= self.editing.week.last_day:
            raise _Refused("outside_the_week")
        if day < self.editing.today:
            raise _Refused("past_day")

    def template(self, template_id: str) -> KeyTemplate | FillTemplate | Benchmark:
        templates: tuple[KeyTemplate | FillTemplate | Benchmark, ...] = (
            *self.keys,
            *self.fills,
            *self.benchmarks,
        )
        found = next((one for one in templates if one.id == template_id), None)
        if found is None:
            raise _Refused("no_such_template")
        if found.sport not in self.editing.sports:
            raise _Refused("sport_not_planned")
        # A benchmark is made on its series' FTP, which is always there.
        if not isinstance(found, Benchmark):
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
        phase has none of its id: found in the phase's whole list, whatever the plan's
        distance (long distance, stage 3)."""
        return next((one for one in self.every_key if one.id == session.template_id), None)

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
                index = self.named(command.session, skipping=True)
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
            case RegenerateWeek():
                self.regenerate()
            case ApplyThreshold():
                self.apply_thresholds()
            case WriteSessions():
                self.write_sessions(command)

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

    def a_benchmark(self, day: date, start: time) -> PlannedSession:
        """The benchmark ride, on the week's thresholds with the FTP of its series."""
        if self.editing.benchmark is None:
            # Cannot happen: `template` finds one only when the editing holds it.
            raise ValueError("the editing holds no benchmark")
        ride, ftp = self.editing.benchmark
        snapshot = dataclasses.replace(self.editing.snapshot, ftp=float(ftp))
        return benchmark_session(ride, snapshot, day=day, start=start)

    def made(
        self,
        template: KeyTemplate | FillTemplate | Benchmark,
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
        if isinstance(template, Benchmark):
            return dataclasses.replace(self.a_benchmark(day, start), brick=brick)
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
            _by_hand(held, new), title=title_of(self.editing.methodology, new, self.editing.tests)
        )

    def resize(self, command: ResizeSession) -> None:
        index = self.named(command.session)
        held = self.held[index]
        old = held.session
        if old.written is not None:
            raise _Refused("written_session")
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
        if old.written is not None:
            raise _Refused("written_session")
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
            if isinstance(template, Benchmark):
                # Its length is its file's: none is taken, as for a key session.
                if command.seconds is not None:
                    raise _Refused("key_length")
                seconds = 0
            else:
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
                title=title_of(self.editing.methodology, new, self.editing.tests),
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

    def regenerate(self) -> None:
        """The week made again around what is kept (rulings approved with the plan, R1 to
        R7, step 14 of stage 3; picks 3 and 4 decided by the athlete on 2026-12-09).

        Kept exactly as given: every session of a day before today, whatever its
        status; from today on, every session that stands and is locked or already
        trained (`Editing.trained`: paired with an activity, decided by the athlete on
        2026-12-18, pick 3a of step 8 of stage 4), every standing leg of a brick on a
        day where a standing leg is locked (a brick is kept whole), and every skipped
        and every deleted session. Every other session, standing from today on, is
        replaced. A trained session kept stands, so the builder counts it as it counts
        every other kept session that stands. A standing benchmark ride is kept too, locked
        or not (step B2): the athlete put it there, and the builder plans none. The other
        legs of a brick it is a leg of are kept with it, as with a locked one.

        The week builder is asked with `Editing.rebuild` changed in three things only:
        the kept sessions that stand are its kept; every day before today has no
        window; and the week's target is the plan's less the planned load of the
        skipped sessions of days before today, never below zero, since nothing of the
        days gone by is made up (a standing session there is kept, and counted by the
        builder). A skipped session from today on stays skipped and is not counted.

        Nor is it brought back: on days from today on, a window that the time of a
        skipped session of that day overlaps is not handed to the builder
        (`free_windows`), so no session is planned in its place (a ruling of step 14 of
        stage 3, to hold the athlete's pick 4). It is still not kept for the builder: it
        counts for nothing else, neither the day's sessions, nor its sport on the day,
        nor time, nor load.

        Each session the builder added that equals, as a planned session, a replaced
        session not yet matched, is that session, untouched, with its id, origin and
        lock. Each other session it added is appended, the engine's, not locked and
        planned, in the builder's order. Each replaced session not matched becomes
        `deleted`, every other field as it was.

        `no_day_left` when today is after the week's last day; `week_not_made`, with
        the builder's refusal, when no week can be built. An editing without
        `rebuild` cannot make a week again: that is the caller's fault, and raises,
        before any refusal is looked at (a ruling of step 14 of stage 3).
        """
        editing = self.editing
        rebuild = editing.rebuild
        if rebuild is None:
            raise ValueError("a week is made again only in an editing that holds its rebuild")
        today = editing.today
        if today > editing.week.last_day:
            raise _Refused("no_day_left")
        given = self.held[: self.given]
        locked_brick_days = {
            one.session.day
            for one in given
            if one.status == "planned"
            and (one.locked or is_benchmark(one.session.template_id))
            and one.session.brick is not None
        }

        def kept(one: Held) -> bool:
            if one.session.day < today or one.status != "planned" or one.locked:
                return True
            if one.id is not None and one.id in editing.trained:
                return True
            if is_benchmark(one.session.template_id):
                return True
            return one.session.brick is not None and one.session.day in locked_brick_days

        replaced = [at for at, one in enumerate(given) if not kept(one)]
        standing_kept = tuple(one.session for one in given if kept(one) and one.status == "planned")
        skipped_gone = sum(
            one.session.load for one in given if one.session.day < today and one.status == "skipped"
        )
        skipped_ahead = [
            one.session for one in given if one.session.day >= today and one.status == "skipped"
        ]
        windows = {
            **free_windows(rebuild.windows, skipped_ahead),
            **{day: () for day in editing.week.days if day < today},
        }
        week = dataclasses.replace(
            rebuild.week, target_load=max(0.0, rebuild.week.target_load - skipped_gone)
        )
        built = build_week(
            dataclasses.replace(rebuild, week=week, windows=windows, kept=standing_kept)
        )
        if isinstance(built, WeekRefusal):
            raise _Refused("week_not_made", built)
        self.place(built, standing_kept, replaced)

    def place(
        self, built: BuiltWeek, standing_kept: Sequence[PlannedSession], replaced: Sequence[int]
    ) -> None:
        """The built week laid over the sessions given: each session the builder added is a
        replaced session it equals, not yet matched, or a new session of the engine's;
        each replaced session not matched is deleted."""
        left = Counter(standing_kept)
        unmatched = list(replaced)
        for session in built.week.sessions:
            if left[session] > 0:
                left[session] -= 1
                continue
            match = next((at for at in unmatched if self.held[at].session == session), None)
            if match is not None:
                unmatched.remove(match)
                continue
            self.held.append(
                Held(
                    id=None,
                    session=session,
                    title=title_of(self.editing.methodology, session, self.editing.tests),
                    origin="engine",
                    locked=False,
                    status="planned",
                )
            )
        for at in unmatched:
            self.held[at] = dataclasses.replace(self.held[at], status="deleted")

    def apply_thresholds(self) -> None:
        """Every session that stands on a day from today on, locked or not, set on the
        thresholds in force (`on_thresholds`); its origin, lock, status and title stay
        (R11, a ruling approved with the plan, step 14 of stage 3). Sessions of days
        before today, skipped and deleted ones are not touched, and neither is a benchmark
        ride (step B2), which keeps the FTP of its series and so its watts: the change never
        holds one, since the week's thresholds are read from the sessions it set
        (`app.editing.history.applied_thresholds`).

        `thresholds_cannot_make` when the thresholds cannot set one of them (`can_set`;
        a confirmed threshold is never removed, so it should not happen, and is a
        refusal, not a fault), checked of every session to set before any is set;
        `thresholds_already` when no session would change, a week with no standing
        session to set from today on included (a ruling of step 14 of stage 3: no
        session there is off the thresholds in force). An editing without
        `thresholds` is the caller's fault, and raises.
        """
        thresholds = self.editing.thresholds
        if thresholds is None:
            raise ValueError("thresholds are applied only in an editing that holds them")
        setting = [
            at
            for at in range(len(self.held))
            if self.held[at].status == "planned"
            and self.held[at].session.day >= self.editing.today
            and not is_benchmark(self.held[at].session.template_id)
        ]
        if any(not can_set(self.held[at].session, thresholds) for at in setting):
            raise _Refused("thresholds_cannot_make")
        made = [(at, on_thresholds(self.held[at].session, thresholds)) for at in setting]
        changing = [(at, session) for at, session in made if session != self.held[at].session]
        if not changing:
            raise _Refused("thresholds_already")
        for at, session in changing:
            self.held[at] = dataclasses.replace(self.held[at], session=session)

    def write_sessions(self, command: WriteSessions) -> None:
        """The coach's draft written into the week (step C4 of the coach): the week as
        `week_as_written` leaves it, on the week's thresholds, `today` and the sessions
        already trained (`Editing.trained`). Each session it removes becomes `deleted`,
        every other field as it was; each it adds is appended, the coach's, not locked
        and planned, titled with the coach's title, in the order written.
        `draft_not_written`, carrying the written refusal, when the draft cannot be
        written."""
        editing = self.editing
        found = week_as_written(
            self.held,
            command.remove,
            command.add,
            remove_all=command.remove_all,
            week=editing.week,
            today=editing.today,
            snapshot=editing.snapshot,
            trained=editing.trained,
        )
        if isinstance(found, WrittenRefusal):
            raise _Refused("draft_not_written", written=found)
        removed = {one.id for one in found.removed}
        for at, one in enumerate(self.held):
            if one.id is not None and one.id in removed:
                self.held[at] = dataclasses.replace(one, status="deleted")
        for session in found.added:
            # Every session `week_as_written` adds is written (`build`).
            title = session.written.title if session.written is not None else ""
            self.held.append(
                Held(
                    id=None,
                    session=session,
                    title=title,
                    origin="coach",
                    locked=False,
                    status="planned",
                )
            )

    def stored(self, one: Held) -> int:
        """The index of the session given with the id of a session of a stored change.

        No row of a week is ever deleted (a deleted session is a status), so every
        session a stored change of the week names is among the sessions given; one
        that is not is a fault of the caller, not a refusal, and raises."""
        found = next((at for at in range(self.given) if self.held[at].id == one.id), None)
        if found is None:
            raise LookupError("a session of a stored change is not among the week's sessions")
        return found


# The kinds of command that stand alone in their list, in the order they are checked,
# each with its refusal.
_ALONE: tuple[tuple[type[Command], RefusalCase], ...] = (
    (RevertChange, "revert_not_alone"),
    (RegenerateWeek, "regenerate_not_alone"),
    (ApplyThreshold, "apply_not_alone"),
    (WriteSessions, "write_not_alone"),
)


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

    A week made again (`RegenerateWeek`) and thresholds applied (`ApplyThreshold`)
    stand alone in their list too, refused as `regenerate_not_alone` and
    `apply_not_alone`. The three checks run before any command is applied, in the
    order revert, regenerate, apply, each `at` the index of the first command of its
    kind (rulings approved with the plan, step 14 of stage 3). Thresholds applied
    alone never reach `changes_nothing`: they are refused as `thresholds_already`
    first. A week made again that changes nothing is `changes_nothing`.
    """
    for alone, case in _ALONE:
        found = [at for at, command in enumerate(commands) if isinstance(command, alone)]
        if found and len(commands) > 1:
            return Refusal(at=found[0], case=case)
    applying = _Applying(sessions, editing)
    for at, command in enumerate(commands):
        try:
            applying.apply(command)
        except _Refused as refused:
            return Refusal(
                at=at, case=refused.case, builder=refused.builder, written=refused.written
            )
    answer = tuple(applying.held)
    if answer == tuple(sessions):
        return Refusal(at=max(len(commands) - 1, 0), case="changes_nothing")
    return answer
