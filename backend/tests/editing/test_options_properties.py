"""The options of an edit and the commands agree (spec 12.1; step 12 of stage 3).

Drawn by `tests.strategies.edit_cases`, whose commands are not used here: a week with
legs of bricks and every sport, its sessions' flags and statuses, a today in or around
it, the sports planned, a snapshot that may lack thresholds and either methodology.
For every listed session, each kind of command is sent alone, with arguments taken
from the options where the kind is listed, and the answer of `apply` is held against
whether the options list it.
"""

from hypothesis import given
from hypothesis import strategies as st

from app.editing.commands import Refusal, SwapSessions, apply
from app.editing.options import SESSION_COMMANDS, options
from tests.strategies import EditCase, add_command, addable, edit_cases, session_command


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
            command = session_command(data.draw, kind, one, found, held, others, every_template)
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
    templates = addable(found)
    assert found.adds == (bool(open_days) and bool(found.templates))
    if not found.adds or not templates:
        return
    command = add_command(data.draw, found, templates)

    answer = apply(case.sessions, [command], case.editing)

    assert not isinstance(answer, Refusal), answer
    assert len(answer) == len(case.sessions) + 1
