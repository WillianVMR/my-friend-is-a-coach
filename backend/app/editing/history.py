"""The reading of a week's history, as pure functions (spec 12.4, step 13 of stage 3).

What the history of a generated week says of each change, worked out when read
from the stored changes and the week's sessions as they are now. No table, no
clock: the same inputs give an equal answer.

A ruling approved with the plan: no column says that a change was reverted. A
revert names the change it reverts in its stored commands, `plan_change` rows are
only ever added, and whether a change is reverted is worked out here
(`reverted`). Whether a change takes a revert now is asked of the command itself
(`takes_revert`), never decided a second way.
"""

from collections.abc import Sequence
from uuid import UUID

from app.editing.commands import (
    ApplyThreshold,
    Change,
    Command,
    Editing,
    Held,
    Refusal,
    RefusalCase,
    RevertChange,
    apply,
)
from app.planner.model import Snapshot


def reverts(commands: Sequence[Command]) -> UUID | None:
    """The id of the change a stored list of commands reverts: the change a list of one
    `RevertChange` names, else None."""
    if len(commands) == 1 and isinstance(commands[0], RevertChange):
        return commands[0].change
    return None


def reverted(changes: Sequence[tuple[UUID, Sequence[Command]]]) -> frozenset[UUID]:
    """The ids of the plan's changes that are reverted, the changes given in the order they
    were made, each with its id and its commands.

    A change is reverted when a revert of it stands: a later change that reverts it
    and is not itself reverted. Worked out from the newest back, so a revert's own
    revert is known before the revert is read. A revert naming no earlier change of
    the list changes nothing.
    """
    found: set[UUID] = set()
    for at in range(len(changes) - 1, -1, -1):
        change_id, commands = changes[at]
        if change_id in found:
            continue
        target = reverts(commands)
        if target is not None and any(earlier == target for earlier, _ in changes[:at]):
            found.add(target)
    return frozenset(found)


def changed_later(change: Change, sessions: Sequence[Held]) -> bool:
    """Whether a later change also changed a session of the change: some session of its
    `after` is not, in the week's sessions as they are now, what that `after` holds.

    So a revert of it would undo that later change's work on that session too
    (decided by the athlete on 2026-12-08, step 13 of stage 3: the history says so).
    `sessions` are every stored session of the week, deleted ones included; no row
    of a week is ever deleted, so one a stored change names that is not there is a
    fault of the caller, and raises.
    """
    now = {one.id: one for one in sessions}
    for one in change.after:
        if one.id not in now:
            raise LookupError("a session of a stored change is not among the week's sessions")
        if now[one.id] != one:
            return True
    return False


def takes_revert(change: UUID, sessions: Sequence[Held], editing: Editing) -> RefusalCase | None:
    """Whether the change takes a revert now: None when `[RevertChange(change)]` applied
    to the week's sessions in `editing` is applied, else the case of its refusal."""
    answer = apply(sessions, [RevertChange(change)], editing)
    return answer.case if isinstance(answer, Refusal) else None


def applied_thresholds(
    changes: Sequence[tuple[UUID, Sequence[Command], Change]],
) -> Snapshot | None:
    """The thresholds of the newest "Apply thresholds" of the plan's changes that is not
    reverted, or None when there is none (R12, a ruling approved with the plan, step 14
    of stage 3; None, a ruling of the follow-up of step 14 of stage 3).

    `changes` are the plan's stored changes in the order they were made, each with its
    id, its commands and its `Change`. A change applied thresholds when its commands
    are one `ApplyThreshold`, and its thresholds are the snapshot of the sessions in
    its `after`, which it set on them. So whether the week's thresholds come from an
    apply that stands is said here, from the stored changes, and never by comparing
    values (`week_thresholds` reads it, and so does "Made from"). An apply that holds
    no session in its `after` cannot be stored (it is refused as
    `thresholds_already`), so one is a fault of the caller, and raises.
    """
    undone = reverted([(change_id, commands) for change_id, commands, _ in changes])
    for change_id, commands, change in reversed(changes):
        applies = len(commands) == 1 and isinstance(commands[0], ApplyThreshold)
        if not applies or change_id in undone:
            continue
        if not change.after:
            raise ValueError("a change that applied thresholds holds the sessions it set")
        return change.after[0].session.snapshot
    return None


def week_thresholds(
    plan: Snapshot, changes: Sequence[tuple[UUID, Sequence[Command], Change]]
) -> Snapshot:
    """The week's thresholds, which every session an edit makes is made with (R12, a ruling
    approved with the plan, step 14 of stage 3).

    `plan` is the plan's snapshot, the thresholds the week was made with, and `changes`
    the plan's stored changes in the order they were made, each with its id, its
    commands and its `Change`. The week's thresholds are those of the newest change
    whose commands are one `ApplyThreshold` and that is not reverted
    (`applied_thresholds`): the snapshot of the sessions in its `after`, which it set
    on those thresholds. With no such change, the plan's snapshot. Nothing is stored
    for it: it is worked out from the stored changes.
    """
    applied = applied_thresholds(changes)
    return plan if applied is None else applied
