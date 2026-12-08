"""The options of an edit and the commands agree (spec 12.1; step 12 of stage 3).

Drawn by `tests.strategies.edit_cases`, whose commands are not used here: a week with
legs of bricks and every sport, its sessions' flags and statuses, a today in or around
it, the sports planned, a snapshot that may lack thresholds and either methodology.
For every listed session, each kind of command is sent alone, with arguments taken
from the options where the kind is listed, and the answer of `apply` is held against
whether the options list it.
"""

from datetime import time
from uuid import UUID

from hypothesis import given
from hypothesis import strategies as st

from app.editing.commands import (
    AddSession,
    ChangeLevel,
    Command,
    DeleteSession,
    Held,
    LockSession,
    MoveSession,
    Refusal,
    ReplaceSession,
    ResizeSession,
    SkipSession,
    SwapSessions,
    UnlockSession,
    apply,
)
from app.editing.options import (
    SESSION_COMMANDS,
    SessionCommand,
    SessionOption,
    WeekOptions,
    options,
)
from tests.strategies import EditCase, edit_cases

# A length a resize takes when nothing refuses it first, for a resize not listed.
_HOUR = 3_600


def _command(
    data: st.DataObject,
    kind: SessionCommand,
    one: SessionOption,
    found: WeekOptions,
    held: Held,
    others: list[UUID],
    every_template: list[str],
) -> Command | None:
    """A command of the kind naming the session: with arguments from the options when the
    kind is listed, any otherwise. None when the options give nothing to send it with
    (a listed replace with no template, a listed resize with no length)."""
    listed = kind in one.takes
    session = held.session
    open_days = [day.day for day in found.days if day.open]
    match kind:
        case "move_session":
            day = data.draw(st.sampled_from(open_days)) if listed else session.day
            start = data.draw(st.sampled_from([session.start, time(5, 0), time(19, 30)]))
            return MoveSession(one.id, day, start)
        case "swap_sessions":
            if listed:
                return SwapSessions(one.id, data.draw(st.sampled_from(others)))
            other = data.draw(st.sampled_from([*others, one.id]))
            return SwapSessions(one.id, other)
        case "replace_session":
            if listed:
                if not found.templates:
                    return None
                template = data.draw(st.sampled_from(found.templates))
                level = (
                    data.draw(st.none() | st.integers(0, template.levels - 1))
                    if template.levels is not None
                    else None
                )
                return ReplaceSession(one.id, template.id, level)
            return ReplaceSession(one.id, data.draw(st.sampled_from(every_template)), None)
        case "resize_session":
            if listed:
                assert one.lengths is not None
                if not one.lengths:
                    return None
                return ResizeSession(one.id, data.draw(st.sampled_from(one.lengths)))
            return ResizeSession(one.id, _HOUR)
        case "change_level":
            if listed:
                assert one.levels is not None
                return ChangeLevel(one.id, data.draw(st.integers(0, one.levels - 1)))
            return ChangeLevel(one.id, 0)
        case "skip_session":
            return SkipSession(one.id)
        case "delete_session":
            return DeleteSession(one.id)
        case "lock_session":
            return LockSession(one.id)
        case "unlock_session":
            return UnlockSession(one.id)


@given(edit_cases(), st.data())
def test_a_kind_listed_is_applied_and_one_not_listed_is_refused(
    case: EditCase, data: st.DataObject
) -> None:
    found = options(case.sessions, case.editing, {})
    held_by_id = {one.id: one for one in case.sessions}
    phase = case.editing.methodology.phase(case.editing.phase)
    every_template = [one.id for one in phase.key_sessions.templates] + [
        one.id for one in phase.fill_sessions.templates
    ]
    changeable = [one.id for one in found.sessions if "move_session" in one.takes]
    for one in found.sessions:
        held = held_by_id[one.id]
        others = [other for other in changeable if other != one.id]
        for kind in SESSION_COMMANDS:
            command = _command(data, kind, one, found, held, others, every_template)
            if command is None:
                continue
            answer = apply(case.sessions, [command], case.editing)
            if kind in one.takes:
                # Applied; or, for a session already changed by hand and locked, a
                # change to what it already is, which only such a session can be.
                named = [held] + (
                    [held_by_id[command.other]] if isinstance(command, SwapSessions) else []
                )
                assert not isinstance(answer, Refusal) or (
                    answer.case == "changes_nothing"
                    and all(n.origin == "manual" and n.locked for n in named)
                ), (kind, answer)
            else:
                assert isinstance(answer, Refusal), (kind, answer)


@given(edit_cases(), st.data())
def test_a_session_added_from_the_options_is_applied(case: EditCase, data: st.DataObject) -> None:
    found = options(case.sessions, case.editing, {})
    open_days = [day.day for day in found.days if day.open]
    addable = [one for one in found.templates if one.key or one.lengths]
    assert found.adds == (bool(open_days) and bool(found.templates))
    if not found.adds or not addable:
        return
    template = data.draw(st.sampled_from(addable))
    if template.key:
        level = (
            None
            if template.levels is None
            else data.draw(st.none() | st.integers(0, template.levels - 1))
        )
        seconds = None
    else:
        assert template.lengths
        level = None
        seconds = data.draw(st.sampled_from(template.lengths))
    command = AddSession(
        day=data.draw(st.sampled_from(open_days)),
        start=data.draw(st.sampled_from([time(5, 0), time(18, 0)])),
        template=template.id,
        level=level,
        seconds=seconds,
    )

    answer = apply(case.sessions, [command], case.editing)

    assert not isinstance(answer, Refusal), answer
    assert len(answer) == len(case.sessions) + 1
