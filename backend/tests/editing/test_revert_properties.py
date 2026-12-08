"""Properties of the revert of a change (spec 11.2 and 12.4, step 13 of stage 3).

Drawn by `tests.strategies.taken_changes` and `revert_cases`: a week as `edit_cases`
draws it, with legs of bricks and every sport, its sessions' flags and statuses and a
today in or around it, and a change the commands take, one or two commands drawn from
the week's options; for a revert, also the day it is asked on.

The property of spec 11.2, "applying a command and then undoing it restores the
previous plan exactly", is held here as a ruling approved with the plan: every
session stored before the change is as it was, and every session the change added
is deleted with its other fields as the change left it (no row is ever removed).
"""

import dataclasses
import json
from datetime import timedelta
from uuid import UUID

from hypothesis import given

from app.editing.commands import Change, Editing, Refusal, RevertChange, apply, change_of
from app.editing.history import takes_revert
from app.editing.stored import change_from_json, command_from_json, command_to_json, held_to_json
from tests.strategies import RevertCase, TakenChange, revert_cases, taken_changes

# The id the change is stored with, and the id of its revert: no session of a drawn
# week has either (theirs are from 1 to 20, and the id of none is 10,000).
CHANGE = UUID(int=30_001)
REVERT = UUID(int=30_002)


def with_changes(editing: Editing, **changes: Change) -> Editing:
    by_id = {CHANGE if name == "change" else REVERT: one for name, one in changes.items()}
    return dataclasses.replace(editing, changes=by_id)


@given(taken_changes())
def test_a_change_reverted_leaves_the_week_as_it_was(taken: TakenChange) -> None:
    case, after = taken.case, taken.after
    change = change_of(case.sessions, after)

    reverted = apply(after, [RevertChange(CHANGE)], with_changes(case.editing, change=change))

    # The commands refuse a session of a day that has passed, so a change applied
    # today reaches none, and its revert on the same day is applied.
    assert isinstance(reverted, tuple), reverted
    given = len(case.sessions)
    assert reverted[:given] == case.sessions
    assert reverted[given:] == tuple(
        dataclasses.replace(one, status="deleted") for one in after[given:]
    )


@given(taken_changes())
def test_a_revert_reverted_leaves_the_week_as_the_change_left_it(taken: TakenChange) -> None:
    case, after = taken.case, taken.after
    change = change_of(case.sessions, after)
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
    case, after = drawn.taken.case, drawn.taken.after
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


@given(taken_changes())
def test_a_revert_and_a_change_read_back_as_they_were_stored(taken: TakenChange) -> None:
    command = RevertChange(CHANGE)
    assert command_from_json(through_json(command_to_json(command))) == command
    change = change_of(taken.case.sessions, taken.after)
    before_column = [held_to_json(one) for one in change.before]
    after_column = [held_to_json(one) for one in change.after]
    assert change_from_json(through_json(before_column), through_json(after_column)) == change
