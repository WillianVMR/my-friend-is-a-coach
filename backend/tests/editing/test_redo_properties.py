"""Properties of a week made again and of thresholds applied (spec 11.2 and 12.1, step 14 of
stage 3).

Drawn by `tests.strategies.redo_cases`: a week of `brief_week_inputs` as the builder
makes it, with sessions no file has added at times, each session's flags and status,
a today in or around the week and thresholds in force. The cases worked out by hand
are in `test_regenerate.py`.

The property of spec 11.2, "applying a command and then undoing it restores the
previous plan exactly", is held as the revert's own properties state it: every session
stored before the change is as it was, and every session the change added is deleted
with its other fields as the change left it.
"""

import dataclasses
import json
from uuid import UUID

from hypothesis import given, settings

from app.editing.commands import (
    ApplyThreshold,
    Command,
    Editing,
    Held,
    Refusal,
    RegenerateWeek,
    RevertChange,
    apply,
    change_of,
)
from app.editing.options import options
from app.editing.stored import held_from_json, held_to_json
from app.planner.sessions import on_thresholds
from tests.strategies import RedoCase, redo_cases

# The ids the rows of added sessions are stored with, and the id of the change: no
# session of a drawn week has one (theirs are from 1 to the number of sessions).
ADDED_FROM = 20_000
CHANGE = UUID(int=30_001)


def with_ids(given: int, answer: tuple[Held, ...]) -> tuple[Held, ...]:
    added = tuple(
        dataclasses.replace(one, id=UUID(int=ADDED_FROM + at))
        for at, one in enumerate(answer[given:])
    )
    return (*answer[:given], *added)


def through_json(data: object) -> object:
    """What a JSONB column gives back of `data`."""
    return json.loads(json.dumps(data))


def reverted_as_it_was(
    sessions: tuple[Held, ...], command: Command, answer: tuple[Held, ...], editing: Editing
) -> None:
    """The change of `command`, stored with ids for what it added, reverted the same day,
    leaves every session given as it was and every session added deleted."""
    after = with_ids(len(sessions), answer)
    change = change_of(sessions, after)

    reverted = apply(
        after, [RevertChange(CHANGE)], dataclasses.replace(editing, changes={CHANGE: change})
    )

    assert isinstance(reverted, tuple), (command, reverted)
    assert reverted[: len(sessions)] == sessions
    assert reverted[len(sessions) :] == tuple(
        dataclasses.replace(one, status="deleted") for one in after[len(sessions) :]
    )


# Three times the profile's examples: about a third of the weeks drawn take each command,
# the others being refused (a week of no session, today past the week, the week's own
# thresholds), and each example takes a few tens of milliseconds.
EXAMPLES = 300


@settings(max_examples=EXAMPLES)
@given(redo_cases())
def test_a_week_made_again_keeps_what_it_keeps_and_adds_the_engines(case: RedoCase) -> None:
    sessions, editing = case.sessions, case.editing
    today = editing.today

    answer = apply(sessions, [RegenerateWeek()], editing)

    assert options(sessions, editing, {}).regenerates == (not isinstance(answer, Refusal))
    if isinstance(answer, Refusal):
        assert answer.at == 0
        assert answer.case in {"no_day_left", "week_not_made", "changes_nothing"}
        assert (answer.builder is not None) == (answer.case == "week_not_made")
        return
    given = len(sessions)
    assert len(answer) >= given
    locked_brick_days = {
        one.session.day
        for one in sessions
        if one.status == "planned" and one.locked and one.session.brick is not None
    }
    for before, after in zip(sessions, answer, strict=False):
        assert after.id == before.id
        kept = (
            before.session.day < today
            or before.status != "planned"
            or before.locked
            or (before.session.brick is not None and before.session.day in locked_brick_days)
        )
        if kept:
            assert after == before
        else:
            # Replaced: untouched when made again exactly, else deleted and only that.
            assert after in (before, dataclasses.replace(before, status="deleted"))
    skipped_ahead = [
        one.session for one in sessions if one.status == "skipped" and one.session.day >= today
    ]
    for one in answer[given:]:
        assert (one.id, one.origin, one.locked, one.status) == (None, "engine", False, "planned")
        # A skipped session from today on is not brought back: nothing added overlaps it.
        for skipped in skipped_ahead:
            assert skipped.day != one.session.day or (
                one.session.end_seconds <= skipped.start_seconds
                or skipped.end_seconds <= one.session.start_seconds
            )
        assert one.session.day >= today
        assert editing.week.first_day <= one.session.day <= editing.week.last_day
        # Written and read back like any held session.
        assert held_from_json(through_json(held_to_json(one))) == one
    # Made again from its own result, nothing changes.
    stored = with_ids(given, answer)
    assert apply(stored, [RegenerateWeek()], editing) == Refusal(at=0, case="changes_nothing")
    reverted_as_it_was(sessions, RegenerateWeek(), answer, editing)


@settings(max_examples=EXAMPLES)
@given(redo_cases())
def test_thresholds_applied_set_every_standing_session_from_today_on(case: RedoCase) -> None:
    sessions, editing = case.sessions, case.editing
    thresholds = editing.thresholds
    assert thresholds is not None

    answer = apply(sessions, [ApplyThreshold()], editing)

    assert options(sessions, editing, {}).applies_thresholds == (not isinstance(answer, Refusal))
    if isinstance(answer, Refusal):
        assert answer.at == 0
        assert answer.case in {"thresholds_cannot_make", "thresholds_already"}
        return
    assert len(answer) == len(sessions)
    for before, after in zip(sessions, answer, strict=True):
        if before.status == "planned" and before.session.day >= editing.today:
            assert after.session.snapshot == thresholds
            assert after == dataclasses.replace(
                before, session=on_thresholds(before.session, thresholds)
            )
        else:
            assert after == before
    reverted_as_it_was(sessions, ApplyThreshold(), answer, editing)
