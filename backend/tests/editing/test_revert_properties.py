"""Properties of the revert of a change (spec 11.2 and 12.4, step 13 of stage 3).

Drawn by `tests.strategies.edit_cases` and `revert_cases`: a week with legs of
bricks and every sport, its sessions' flags and statuses, a today in or around it,
one to four commands, and for a revert the day it is asked on.

The property of spec 11.2, "applying a command and then undoing it restores the
previous plan exactly", is held here as a ruling approved with the plan: every
session stored before the change is as it was, and every session the change added
is deleted with its other fields as the change left it (no row is ever removed).
"""

import dataclasses
import json
from datetime import timedelta
from uuid import UUID

from hypothesis import assume, given

from app.editing.commands import Change, Editing, Held, Refusal, RevertChange, apply, change_of
from app.editing.history import takes_revert
from app.editing.stored import change_from_json, command_from_json, command_to_json, held_to_json
from tests.strategies import EditCase, RevertCase, edit_cases, revert_cases

# The id the change is stored with, and the id of its revert: no session of a drawn
# week has either (theirs are from 1 to 20, and the id of none is 10,000).
CHANGE = UUID(int=30_001)
REVERT = UUID(int=30_002)


def stored(case: EditCase) -> tuple[Held, ...] | None:
    """The week as the change leaves it, as the store keeps it: every session given, then
    each session added with the id of its new row; None when `apply` refuses."""
    answer = apply(case.sessions, case.commands, case.editing)
    if isinstance(answer, Refusal):
        return None
    given = len(case.sessions)
    added = tuple(
        dataclasses.replace(one, id=UUID(int=20_000 + number))
        for number, one in enumerate(answer[given:])
    )
    return (*answer[:given], *added)


def with_changes(editing: Editing, **changes: Change) -> Editing:
    by_id = {CHANGE if name == "change" else REVERT: one for name, one in changes.items()}
    return dataclasses.replace(editing, changes=by_id)


def reaches_a_passed_day(change: Change, editing: Editing) -> bool:
    return any(one.session.day < editing.today for one in (*change.before, *change.after))


@given(edit_cases())
def test_a_change_reverted_leaves_the_week_as_it_was(case: EditCase) -> None:
    after = stored(case)
    # A list `apply` refuses stores no change, so there is nothing to revert.
    assume(after is not None)
    assert after is not None
    change = change_of(case.sessions, after)
    # The commands refuse a session of a day that has passed, so a change applied
    # today never reaches one; this only guards the property against that rule.
    assume(not reaches_a_passed_day(change, case.editing))

    reverted = apply(after, [RevertChange(CHANGE)], with_changes(case.editing, change=change))

    assert isinstance(reverted, tuple), reverted
    given = len(case.sessions)
    assert reverted[:given] == case.sessions
    assert reverted[given:] == tuple(
        dataclasses.replace(one, status="deleted") for one in after[given:]
    )


@given(edit_cases())
def test_a_revert_reverted_leaves_the_week_as_the_change_left_it(case: EditCase) -> None:
    after = stored(case)
    # As above: a refused list stores no change.
    assume(after is not None)
    assert after is not None
    change = change_of(case.sessions, after)
    # As above: a change applied today reaches no day that has passed.
    assume(not reaches_a_passed_day(change, case.editing))
    reverted = apply(after, [RevertChange(CHANGE)], with_changes(case.editing, change=change))
    assert isinstance(reverted, tuple), reverted
    revert = change_of(after, reverted)

    redone = apply(
        reverted,
        [RevertChange(REVERT)],
        with_changes(case.editing, change=change, revert=revert),
    )

    assert redone == after


@given(revert_cases())
def test_a_change_takes_a_revert_exactly_when_the_revert_is_applied(drawn: RevertCase) -> None:
    case = drawn.case
    after = stored(case)
    if after is None:
        # A refused list stores no change: the plan holds none to revert. Asked here
        # rather than discarded, since most lists drawn are refused.
        assert takes_revert(CHANGE, case.sessions, case.editing) == "no_such_change"
        assert apply(case.sessions, [RevertChange(CHANGE)], case.editing) == Refusal(
            at=0, case="no_such_change"
        )
        return
    change = change_of(case.sessions, after)
    editing = dataclasses.replace(
        with_changes(case.editing, change=change),
        today=case.editing.week.first_day + timedelta(days=drawn.later),
    )
    named = CHANGE if drawn.named else REVERT

    answer = apply(after, [RevertChange(named)], editing)

    if isinstance(answer, Refusal):
        assert takes_revert(named, after, editing) == answer.case
        assert answer.at == 0
    else:
        assert takes_revert(named, after, editing) is None
    if not drawn.named:
        assert answer == Refusal(at=0, case="no_such_change")


def through_json(data: object) -> object:
    """What a JSONB column gives back of `data`."""
    return json.loads(json.dumps(data))


@given(edit_cases())
def test_a_revert_and_a_change_read_back_as_they_were_stored(case: EditCase) -> None:
    command = RevertChange(CHANGE)
    assert command_from_json(through_json(command_to_json(command))) == command
    after = stored(case)
    # A refused list stores no change.
    assume(after is not None)
    assert after is not None
    change = change_of(case.sessions, after)
    before_column = [held_to_json(one) for one in change.before]
    after_column = [held_to_json(one) for one in change.after]
    assert change_from_json(through_json(before_column), through_json(after_column)) == change
