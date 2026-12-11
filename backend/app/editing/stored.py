"""The stored shapes of a change to a week, as plain JSON (spec 12.2, step 11 of stage 3).

Pure functions between the values of editing and what the JSON columns of
`plan_change` hold: dicts, lists, strings, numbers, booleans and None, with
nothing lost. A `*_from_json` refuses, with a ValueError, any shape it did not
write rather than guess: a key missing or one too many, a value of another
kind. What the constructors refuse is a ValueError too.

- A command: `type`, the command's name in snake case (`COMMAND_TYPES`), then
  its fields by name; an id and a day as text, a start as `HH:MM:SS`.
- A held session (`held_to_json`): the form the preview's token hashes
  (`app.editing.preview.token`), so the history and the token cannot describe
  a session apart.
- A change's `before` and `after`: lists of held sessions in that form, read
  back together into the commands' `Change` (`change_from_json`).
- A violation after the change: its invariant, case, where (week, day, start,
  step place) and whether it is new. No measured number and no sentence: the
  sentence is its case's (`app.validation.violation.case_of`).
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, fields
from datetime import date, time
from typing import Any, cast, get_args
from uuid import UUID

from app.editing.commands import (
    AddSession,
    ApplyThreshold,
    Change,
    ChangeLevel,
    Command,
    DeleteSession,
    Held,
    LockSession,
    MoveSession,
    Origin,
    RegenerateWeek,
    ReplaceSession,
    ResizeSession,
    RevertChange,
    SkipSession,
    Status,
    SwapSessions,
    UnlockSession,
    WriteSessions,
)
from app.methodology.schema import Category, Environment, Sport
from app.planner.model import PlannedSession, Reason, Written
from app.planner.stored import (
    snapshot_from_json,
    snapshot_to_json,
    steps_from_json,
    steps_to_json,
)
from app.planner.written import parse_session, session_json
from app.validation.violation import Violation, Where, case_of

# Each command by the name it is stored and sent with.
COMMAND_TYPES: dict[str, type[Command]] = {
    "move_session": MoveSession,
    "swap_sessions": SwapSessions,
    "replace_session": ReplaceSession,
    "resize_session": ResizeSession,
    "change_level": ChangeLevel,
    "skip_session": SkipSession,
    "delete_session": DeleteSession,
    "lock_session": LockSession,
    "unlock_session": UnlockSession,
    "add_session": AddSession,
    "revert_change": RevertChange,
    # Step 14 of stage 3: commands that name nothing, stored as their type alone.
    "regenerate_week": RegenerateWeek,
    "apply_threshold": ApplyThreshold,
    # Step C4 of the coach: the coach's draft the athlete accepted, its sessions to
    # remove by id, its written sessions as `session_json` writes them, and remove_all.
    "write_sessions": WriteSessions,
}
_TYPE_OF: dict[type[Command], str] = {kind: name for name, kind in COMMAND_TYPES.items()}

_SESSION_KEYS = frozenset({"id", "day", "start", "title", "origin", "locked", "status", "session"})
_VALUE_KEYS = frozenset(
    {
        "sport",
        "environment",
        "template_id",
        "level",
        "key",
        "reason",
        "category",
        "steps",
        "load",
        "snapshot",
        "brick",
    }
)
# A session the coach wrote (step C4 of the coach) holds `written` beside them, and only
# it: a session of a template is stored as before, so its stored form, and the token
# that hashes it, are what they were.
_WRITTEN_KEY = "written"
_WRITTEN_KEYS = frozenset({"title", "purpose"})
_VIOLATION_KEYS = frozenset({"invariant", "case", "where", "new"})
_WHERE_KEYS = frozenset({"week", "day", "start", "step"})


def _shaped(data: Any, keys: frozenset[str], what: str) -> Mapping[str, Any]:
    if not isinstance(data, Mapping) or set(data) != keys:
        raise ValueError(f"{what} is stored with exactly the keys {sorted(keys)}")
    return data


def _text(value: Any, what: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{what} is stored as text")
    return value


def _whole_or_none(value: Any, what: str) -> int | None:
    if value is None:
        return None
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"{what} is stored as a whole number or null")
    return value


def _whole(value: Any, what: str) -> int:
    found = _whole_or_none(value, what)
    if found is None:
        raise ValueError(f"{what} is stored as a whole number")
    return found


def _flag(value: Any, what: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{what} is stored as true or false")
    return value


def _an_id(value: Any) -> UUID:
    return UUID(_text(value, "an id"))


def _a_day(value: Any) -> date:
    return date.fromisoformat(_text(value, "a day"))


def _a_start(value: Any) -> time:
    text = _text(value, "a start")
    if len(text) != len("HH:MM:SS"):
        raise ValueError("a start is stored as HH:MM:SS")
    return time.fromisoformat(text)


def _a_list(value: Any, what: str) -> list[Any]:
    if not isinstance(value, list):
        raise ValueError(f"{what} are stored as a list")
    return value


def _day_or_none(value: date | None) -> str | None:
    return None if value is None else value.isoformat()


# --- commands -----------------------------------------------------------------------------

# How each field of a command is written and read, by its name.
_FIELD_TO_JSON: dict[str, Callable[[Any], Any]] = {
    "session": str,
    "one": str,
    "other": str,
    "day": date.isoformat,
    "start": time.isoformat,
    "template": lambda value: value,
    "level": lambda value: value,
    "seconds": lambda value: value,
    "change": str,
    "remove": lambda value: [str(one) for one in value],
    "add": lambda value: [session_json(one) for one in value],
    "remove_all": lambda value: value,
}
_FIELD_FROM_JSON: dict[str, Callable[[Any], Any]] = {
    "session": _an_id,
    "one": _an_id,
    "other": _an_id,
    "day": _a_day,
    "start": _a_start,
    "template": lambda value: _text(value, "a template"),
    "level": lambda value: _whole_or_none(value, "a level"),
    "seconds": lambda value: _whole_or_none(value, "a length"),
    "change": _an_id,
    "remove": lambda value: tuple(_an_id(one) for one in _a_list(value, "the sessions removed")),
    "add": lambda value: tuple(
        parse_session(one) for one in _a_list(value, "the sessions written")
    ),
    "remove_all": lambda value: _flag(value, "remove all"),
}


def command_to_json(command: Command) -> dict[str, Any]:
    """A command as stored: `{"type": ..., <field>: ...}`, its fields by name."""
    stored: dict[str, Any] = {"type": _TYPE_OF[type(command)]}
    for field in fields(command):
        stored[field.name] = _FIELD_TO_JSON[field.name](getattr(command, field.name))
    return stored


def command_from_json(data: Any) -> Command:
    """A command from what `command_to_json` stored; a ValueError for any other shape."""
    if not isinstance(data, Mapping) or data.get("type") not in COMMAND_TYPES:
        raise ValueError("a command is stored with a type of its own")
    kind = COMMAND_TYPES[data["type"]]
    names = [field.name for field in fields(kind)]
    stored = _shaped(data, frozenset({"type", *names}), "a command")
    return kind(**{name: _FIELD_FROM_JSON[name](stored[name]) for name in names})


# --- held sessions ------------------------------------------------------------------------


def held_to_json(held: Held) -> dict[str, Any]:
    """A held session as stored: `id` (null for one no table holds yet), `day`, `start`,
    `title`, `origin`, `locked`, `status`, and `session`, the planner's value in its
    stored form (`sport`, `environment`, `template_id`, `level`, `key`, `reason`,
    `category`, `steps` by `steps_to_json`, `load`, `snapshot` by `snapshot_to_json`,
    `brick`, and for a session the coach wrote, `written`, its title and purpose; its
    `template_id` is null). The preview's token hashes this form."""
    session = held.session
    stored: dict[str, Any] = {
        "id": None if held.id is None else str(held.id),
        "day": session.day.isoformat(),
        "start": session.start.isoformat(),
        "title": held.title,
        "origin": held.origin,
        "locked": held.locked,
        "status": held.status,
        # The session in its stored form (`app.planner.store.row_values`).
        "session": {
            "sport": session.sport,
            "environment": session.environment,
            "template_id": session.template_id,
            "level": session.level,
            "key": session.key,
            "reason": session.reason,
            "category": session.category,
            "steps": steps_to_json(session.steps),
            "load": session.load,
            "snapshot": snapshot_to_json(session.snapshot),
            "brick": session.brick,
        },
    }
    if session.written is not None:
        stored["session"][_WRITTEN_KEY] = {
            "title": session.written.title,
            "purpose": session.written.purpose,
        }
    return stored


def _written_from_json(value: Mapping[str, Any]) -> Written | None:
    if _WRITTEN_KEY not in value:
        return None
    written = _shaped(value[_WRITTEN_KEY], _WRITTEN_KEYS, "a written session's text")
    return Written(
        title=_text(written["title"], "a title"), purpose=_text(written["purpose"], "a purpose")
    )


def held_from_json(data: Any) -> Held:
    """A held session from what `held_to_json` stored; a ValueError for any other shape."""
    stored = _shaped(data, _SESSION_KEYS, "a held session")
    given = stored["session"]
    keys = (
        _VALUE_KEYS | {_WRITTEN_KEY}
        if isinstance(given, Mapping) and _WRITTEN_KEY in given
        else _VALUE_KEYS
    )
    value = _shaped(given, keys, "a session's stored form")
    template_id = value["template_id"]
    load = value["load"]
    if not isinstance(load, int | float) or isinstance(load, bool):
        raise ValueError("a session's load is stored as a number")
    origin = _text(stored["origin"], "an origin")
    status = _text(stored["status"], "a status")
    if origin not in get_args(Origin) or status not in get_args(Status):
        raise ValueError("a session's origin and status are stored as their names")
    return Held(
        id=None if stored["id"] is None else _an_id(stored["id"]),
        session=PlannedSession(
            day=_a_day(stored["day"]),
            start=_a_start(stored["start"]),
            # The constructor refuses what the plan does not know.
            sport=cast(Sport, _text(value["sport"], "a sport")),
            environment=cast(Environment, _text(value["environment"], "an environment")),
            template_id=None if template_id is None else _text(template_id, "a template"),
            level=_whole_or_none(value["level"], "a level"),
            key=_flag(value["key"], "a key flag"),
            reason=cast(Reason, _text(value["reason"], "a reason")),
            category=cast(Category, _text(value["category"], "a category")),
            steps=steps_from_json(value["steps"]),
            load=float(load),
            snapshot=snapshot_from_json(value["snapshot"]),
            brick=_whole_or_none(value["brick"], "a place in a brick"),
            written=_written_from_json(value),
        ),
        title=_text(stored["title"], "a title"),
        origin=cast(Origin, origin),
        locked=_flag(stored["locked"], "a lock"),
        status=cast(Status, status),
    )


def change_from_json(before: Any, after: Any) -> Change:
    """A stored change from its `before` and `after` columns, each a list of held sessions
    as `held_to_json` stored them; a ValueError for any other shape, and for what the
    change's constructor refuses (a session with no id included)."""
    if not isinstance(before, list) or not isinstance(after, list):
        raise ValueError("a change's before and after are stored as lists of sessions")
    return Change(
        before=tuple(held_from_json(one) for one in before),
        after=tuple(held_from_json(one) for one in after),
    )


# --- violations ---------------------------------------------------------------------------


@dataclass(frozen=True)
class StoredViolation:
    """A violation after a change as stored: its invariant, case and where, whether it is
    new, and its case's sentence."""

    invariant: str
    case: str
    where: Where
    new: bool

    @property
    def sentence(self) -> str:
        return case_of(self.invariant, self.case).sentence


def where_to_json(where: Where) -> dict[str, Any]:
    """Where a violation is: `week`, `day`, `start` (`HH:MM:SS`) and `step` (its place, a
    list of whole numbers), each null where the violation has none."""
    return {
        "week": where.week_first_day.isoformat(),
        "day": _day_or_none(where.day),
        "start": None if where.start is None else where.start.isoformat(),
        "step": None if where.step is None else list(where.step),
    }


def violation_to_json(violation: Violation, new: bool) -> dict[str, Any]:
    """A violation after a change as stored: `invariant`, `case`, `where` and `new`."""
    return {
        "invariant": violation.invariant,
        "case": violation.case,
        "where": where_to_json(violation.where),
        "new": new,
    }


def violation_from_json(data: Any) -> StoredViolation:
    """A violation from what `violation_to_json` stored; a ValueError for any other shape,
    or for a case the table of cases does not hold."""
    stored = _shaped(data, _VIOLATION_KEYS, "a violation")
    where = _shaped(stored["where"], _WHERE_KEYS, "where a violation is")
    step = where["step"]
    if step is not None and (not isinstance(step, list) or not step):
        raise ValueError("a step's place is stored as a list of whole numbers")
    found = StoredViolation(
        invariant=_text(stored["invariant"], "an invariant"),
        case=_text(stored["case"], "a case"),
        where=Where(
            week_first_day=_a_day(where["week"]),
            day=None if where["day"] is None else _a_day(where["day"]),
            start=None if where["start"] is None else _a_start(where["start"]),
            step=None if step is None else tuple(_whole(one, "a step's place") for one in step),  # type: ignore[arg-type]
        ),
        new=_flag(stored["new"], "new"),
    )
    case_of(found.invariant, found.case)
    return found
