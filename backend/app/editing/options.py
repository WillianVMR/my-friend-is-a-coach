"""What an edit of a generated week may hold now, as a pure function (spec 12.1; step 12 of
stage 3).

`options` answers, from the sessions a week holds, what the commands are applied in
(`Editing`) and each day's windows, what the editor offers: each of the week's
seven days, open or passed, with its windows; each listed session with the kinds of
command it takes now; and the templates a replace or an add may name. No table, no
clock, no client: the same inputs give an equal answer.

A ruling approved with the plan: the screen offers only what is listed here and
decides nothing by a date, a status or a key flag itself. So each condition is the
commands' own first check, asked of the commands themselves (`_Applying`): a
session takes a kind exactly when that command, sent alone with arguments taken
from these options, is not refused (a property holds the two together). Lock is
listed only for a session that is not locked and unlock only for one that is, the
other changing nothing.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from functools import partial
from typing import Literal, get_args
from uuid import UUID

from app.athlete.availability import Window
from app.editing.commands import (
    ApplyThreshold,
    Editing,
    Held,
    Refusal,
    RegenerateWeek,
    _a_day,
    _an_id,
    _Applying,
    _Refused,
    _whole,
    apply,
)
from app.methodology.benchmark_rides import Benchmark, is_benchmark
from app.methodology.schema import FillTemplate, KeyTemplate, Sport
from app.planner.fill import STEP, _down, _up
from app.planner.sessions import can_resolve

# The kinds of command that name one session, by the names they are sent and stored
# with, in the order of spec 12.1's table.
SessionCommand = Literal[
    "move_session",
    "swap_sessions",
    "replace_session",
    "resize_session",
    "change_level",
    "skip_session",
    "delete_session",
    "lock_session",
    "unlock_session",
]
SESSION_COMMANDS: tuple[SessionCommand, ...] = get_args(SessionCommand)

_DAYS_IN_A_WEEK = 7


def lengths_of(template: FillTemplate) -> tuple[int, ...]:
    """Every length a session of the easy template may be set to, in seconds: from its least
    rounded up to the week builder's step (`STEP`) to its most rounded down to it, one step
    apart, by the builder's own rounding (`app.planner.fill`), as `brief.long_lengths`
    lists a long session's. The empty tuple when no step lies between the two.

    A ruling approved with the plan: the screen offers these and types no length,
    though a command takes any whole number of minutes.
    """
    return tuple(range(_up(template.duration.min), _down(template.duration.max) + 1, STEP))


def _lengths(lengths: object) -> None:
    if not isinstance(lengths, tuple) or not all(_whole(one) and one > 0 for one in lengths):
        raise ValueError("lengths are whole numbers of seconds above zero")


def _levels(levels: object) -> None:
    if not _whole(levels) or levels < 1:  # type: ignore[operator]
        raise ValueError("a number of levels is a whole number from one")


@dataclass(frozen=True)
class DayOption:
    """A day of the week: whether a session may still be put on it (it has not passed), and
    its windows as given."""

    day: date
    open: bool
    windows: tuple[Window, ...]

    def __post_init__(self) -> None:
        _a_day(self.day)
        if not isinstance(self.open, bool):
            raise ValueError("a day is open or not")
        if not isinstance(self.windows, tuple) or not all(
            isinstance(one, Window) for one in self.windows
        ):
            raise ValueError("a day's windows are a tuple of windows")


@dataclass(frozen=True)
class SessionOption:
    """A listed session and the kinds of command it takes now, in the order of
    `SESSION_COMMANDS`; the lengths it may be resized to exactly when it takes a resize, and
    how many levels its template has exactly when it takes a change of level."""

    id: UUID
    takes: tuple[SessionCommand, ...]
    lengths: tuple[int, ...] | None
    levels: int | None

    def __post_init__(self) -> None:
        _an_id(self.id)
        if not isinstance(self.takes, tuple) or self.takes != tuple(
            one for one in SESSION_COMMANDS if one in self.takes
        ):
            raise ValueError("a session takes kinds of command, once each, in their order")
        if ("resize_session" in self.takes) != (self.lengths is not None):
            raise ValueError("a session has lengths exactly when it takes a resize")
        if self.lengths is not None:
            _lengths(self.lengths)
        if ("change_level" in self.takes) != (self.levels is not None):
            raise ValueError("a session has levels exactly when it takes a change of level")
        if self.levels is not None:
            _levels(self.levels)


@dataclass(frozen=True)
class TemplateOption:
    """A template a replace or an add may name: its id, name and sport, whether it is key,
    how many levels it has (None for a key template without levels and for an easy one)
    and, for an easy one, its lengths (`lengths_of`; None for a key one). A benchmark ride
    (step B2) is not key and has neither: it is always the same session."""

    id: str
    name: str
    sport: Sport
    key: bool
    levels: int | None
    lengths: tuple[int, ...] | None

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id:
            raise ValueError("a template is named by its id")
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("a template has a name")
        if self.sport not in get_args(Sport):
            raise ValueError("a template's sport is bike, run or swim")
        if not isinstance(self.key, bool):
            raise ValueError("a template is key or not")
        if self.key and self.lengths is not None:
            raise ValueError("a key template's length follows its level")
        if not self.key and self.levels is not None:
            raise ValueError("an easy template and a benchmark have no levels")
        if not self.key and (self.lengths is None) != is_benchmark(self.id):
            raise ValueError("an easy template has lengths, and a benchmark has none")
        if self.levels is not None:
            _levels(self.levels)
        if self.lengths is not None:
            _lengths(self.lengths)


@dataclass(frozen=True)
class WeekOptions:
    """What an edit of the week may hold now: its seven days from its Monday, its listed
    sessions with what each takes, the templates a replace or an add may name, whether
    a session can be added (a day is open and there is a template), and whether the
    week can be made again and set on the thresholds in force (step 14 of stage 3).
    Those two are False unless told otherwise, so that options made before the step
    stand as they were (a ruling of step 14 of stage 3)."""

    days: tuple[DayOption, ...]
    sessions: tuple[SessionOption, ...]
    templates: tuple[TemplateOption, ...]
    adds: bool
    regenerates: bool = False
    applies_thresholds: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.days, tuple) or len(self.days) != _DAYS_IN_A_WEEK:
            raise ValueError("a week's options hold its seven days")
        if not all(isinstance(one, DayOption) for one in self.days) or any(
            (later.day - earlier.day).days != 1
            for earlier, later in zip(self.days, self.days[1:], strict=False)
        ):
            raise ValueError("a week's days follow one another")
        if not all(isinstance(one, SessionOption) for one in self.sessions):
            raise ValueError("a week's sessions are session options")
        if len({one.id for one in self.sessions}) != len(self.sessions):
            raise ValueError("a session is listed once")
        if not all(isinstance(one, TemplateOption) for one in self.templates):
            raise ValueError("a week's templates are template options")
        if not isinstance(self.adds, bool):
            raise ValueError("a session can be added or not")
        if not isinstance(self.regenerates, bool):
            raise ValueError("a week can be made again or not")
        if not isinstance(self.applies_thresholds, bool):
            raise ValueError("a week can be set on the thresholds in force or not")


def _passes(check: Callable[[], object]) -> bool:
    """Whether a check of the commands (a call that raises their refusal) passes."""
    try:
        check()
    except _Refused:
        return False
    return True


def _changes(applying: _Applying, session_id: UUID, *, deleting: bool = False) -> bool:
    """Whether a command may name the session: the first check of every command that names
    one (`named`), a delete's taking a skipped session too."""
    return _passes(lambda: applying.named(session_id, deleting=deleting))


def _offered(applying: _Applying, template: KeyTemplate | FillTemplate | Benchmark) -> bool:
    """Whether a replace or an add may name the template: the commands' own check of a
    template named by its id, which finds this one."""
    found: list[KeyTemplate | FillTemplate | Benchmark] = []
    return _passes(lambda: found.append(applying.template(template.id))) and found[0] is template


def _session(applying: _Applying, at: int, others: Sequence[int]) -> SessionOption:
    held = applying.held[at]
    session_id = held.id
    if session_id is None:
        raise ValueError("a session listed for an edit is a stored one, with its id")
    session = held.session
    # Not skipped and not past: the first check of every command but delete.
    changes = _changes(applying, session_id)
    # Not past: the first check of a delete, which takes a skipped session too.
    deletes = _changes(applying, session_id, deleting=True)
    easy = None if session.key else applying.easy_template_of(session)
    key = applying.key_template_of(session) if session.key else None
    resizes = changes and easy is not None and can_resolve(easy, applying.editing.snapshot)
    levels = (
        len(key.levels)
        if changes
        and key is not None
        and key.levels is not None
        and can_resolve(key, applying.editing.snapshot)
        else None
    )
    taken: dict[SessionCommand, bool] = {
        "move_session": changes,
        "swap_sessions": changes and bool(others),
        "replace_session": changes,
        "resize_session": resizes,
        "change_level": levels is not None,
        "skip_session": changes,
        "delete_session": deletes,
        "lock_session": changes and not held.locked,
        "unlock_session": changes and held.locked,
    }
    return SessionOption(
        id=session_id,
        takes=tuple(kind for kind in SESSION_COMMANDS if taken[kind]),
        lengths=lengths_of(easy) if resizes and easy is not None else None,
        levels=levels,
    )


def _template(one: KeyTemplate | FillTemplate | Benchmark) -> TemplateOption:
    if isinstance(one, Benchmark):
        return TemplateOption(
            id=one.id, name=one.name, sport=one.sport, key=False, levels=None, lengths=None
        )
    if isinstance(one, KeyTemplate):
        return TemplateOption(
            id=one.id,
            name=one.name,
            sport=one.sport,
            key=True,
            levels=None if one.levels is None else len(one.levels),
            lengths=None,
        )
    return TemplateOption(
        id=one.id, name=one.name, sport=one.sport, key=False, levels=None, lengths=lengths_of(one)
    )


def options(
    sessions: Sequence[Held], editing: Editing, windows: Mapping[date, Sequence[Window]]
) -> WeekOptions:
    """What an edit of the week may hold now.

    `sessions` are every stored session of the week, deleted ones included, as
    `apply` takes them; `windows` each day's windows, a day missing from it having
    none. The answer holds:

    - each of the week's seven days, open when it is not before `editing.today`
      (the commands' own check of a day), with its windows as given;
    - each listed session (not deleted), in the order given, with the kinds it
      takes: a delete when it is not past; a move, a replace and a skip when it is
      not skipped and not past; a swap when, besides, another listed session is
      not skipped and not past either; a lock when, besides, it is not locked, an
      unlock when it is; a resize when, besides, it is not key, its template is
      still an easy template of the week's phase and the plan's snapshot can make
      it, with that template's lengths; a change of level when, besides, it is
      key, its template is still a key template of the phase with levels and the
      snapshot can make it, with how many levels it has;
    - every key and easy template of the week's phase whose sport the plan plans
      and that the snapshot can make (the commands' own check of a template), keys
      first and then easy ones, each in the file's order, then the benchmark ride when
      the editing holds one (`Editing.benchmark`, step B2);
    - whether a session can be added: some day is open and there is a template;
    - whether the week can be made again (`regenerates`) and set on the thresholds in
      force (`applies_thresholds`): whether `[RegenerateWeek()]` and
      `[ApplyThreshold()]` are applied now, asked of `apply` itself, and False when
      the editing lacks what the command needs (`rebuild`, `thresholds`), as R15, a
      ruling approved with the plan, says (step 14 of stage 3).
    """
    applying = _Applying(sessions, editing)
    every: tuple[KeyTemplate | FillTemplate | Benchmark, ...] = (
        *applying.keys,
        *applying.fills,
        *applying.benchmarks,
    )
    days = tuple(
        DayOption(
            day=day,
            open=_passes(partial(applying.a_day, day)),
            windows=tuple(windows.get(day, ())),
        )
        for day in editing.week.days
    )
    listed = [at for at, one in enumerate(applying.held) if one.status != "deleted"]
    changeable = {
        at
        for at in listed
        if (held_id := applying.held[at].id) is not None and _changes(applying, held_id)
    }
    templates = tuple(_template(one) for one in every if _offered(applying, one))
    return WeekOptions(
        days=days,
        sessions=tuple(
            _session(applying, at, [other for other in changeable if other != at]) for at in listed
        ),
        templates=templates,
        adds=any(one.open for one in days) and bool(templates),
        regenerates=editing.rebuild is not None
        and not isinstance(apply(sessions, [RegenerateWeek()], editing), Refusal),
        applies_thresholds=editing.thresholds is not None
        and not isinstance(apply(sessions, [ApplyThreshold()], editing), Refusal),
    )
