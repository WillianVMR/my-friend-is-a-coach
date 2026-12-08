"""The reading of a week's history (spec 12.4, step 13 of stage 3).

Which change a list of commands reverts, which changes are reverted, whether a later
change also changed a session of a change, and whether a change takes a revert now.
The sessions are made-up ones of the made-up file of three sports, in the week of
`tests.editing.test_commands` (Monday 23 to Sunday 29 November 2026, today the
Wednesday). Every expected answer is written out by hand.
"""

import dataclasses
from datetime import time
from uuid import UUID

import pytest

from app.editing.commands import (
    Change,
    Command,
    Held,
    LockSession,
    Refusal,
    RevertChange,
    SkipSession,
    apply,
)
from app.editing.history import changed_later, reverted, reverts, takes_revert
from app.methodology.loader import LoadedMethodology, load_file
from tests.editing.test_commands import MONDAY, THURSDAY, an_id, easy, held
from tests.editing.test_commands import editing as editing_of
from tests.methodology.documents import three_sports, write

A = an_id(201)
B = an_id(202)
C = an_id(203)
D = an_id(204)
E = an_id(205)


@pytest.fixture(scope="module")
def three(tmp_path_factory: pytest.TempPathFactory) -> LoadedMethodology:
    return load_file(write(tmp_path_factory.mktemp("three_sports"), three_sports()))


def week_of_two(three: LoadedMethodology) -> tuple[Held, Held]:
    """An easy ride on Thursday, ahead, and an easy swim on Monday, passed."""
    return (
        held(
            1,
            easy(three, "bike_made_up_easy_trainer", 3_600, THURSDAY, time(18, 0)),
            "Made-up easy ride indoors",
        ),
        held(2, easy(three, "swim_made_up_easy", 1_800, MONDAY, time(6, 0)), "Made-up easy swim"),
    )


# --- reverts ------------------------------------------------------------------------------


def test_a_list_of_one_revert_reverts_the_change_it_names() -> None:
    assert reverts([RevertChange(A)]) == A
    assert reverts([SkipSession(an_id(1))]) is None
    assert reverts([]) is None
    # A list a revert is not alone in is never stored; it reverts nothing.
    assert reverts([RevertChange(A), LockSession(an_id(1))]) is None


# --- reverted -----------------------------------------------------------------------------


def made(*changes: tuple[UUID, list[Command]]) -> list[tuple[UUID, list[Command]]]:
    return list(changes)


def test_a_change_and_its_revert() -> None:
    changes = made((A, [SkipSession(an_id(1))]), (B, [RevertChange(A)]))
    assert reverted(changes) == frozenset({A})


def test_a_revert_reverted_brings_the_change_back() -> None:
    changes = made(
        (A, [SkipSession(an_id(1))]),
        (B, [RevertChange(A)]),
        (C, [RevertChange(B)]),
    )
    # The first change stands again; the first revert is reverted.
    assert reverted(changes) == frozenset({B})


def test_a_change_reverted_brought_back_and_reverted_again() -> None:
    changes = made(
        (A, [SkipSession(an_id(1))]),
        (B, [RevertChange(A)]),
        (C, [RevertChange(B)]),
        (D, [RevertChange(A)]),
    )
    assert reverted(changes) == frozenset({A, B})


def test_a_revert_naming_no_change_of_the_list_changes_nothing() -> None:
    changes = made(
        (A, [SkipSession(an_id(1))]),
        (B, [RevertChange(E)]),
        (C, [LockSession(an_id(2))]),
    )
    assert reverted(changes) == frozenset()
    # Nor one naming a change made after it.
    assert reverted(made((B, [RevertChange(C)]), (C, [LockSession(an_id(2))]))) == frozenset()
    assert reverted([]) == frozenset()


# --- changed_later ------------------------------------------------------------------------


def test_a_session_changed_by_a_later_change(three: LoadedMethodology) -> None:
    ride, swim = week_of_two(three)
    locked = dataclasses.replace(ride, locked=True)
    change = Change(before=(ride,), after=(locked,))

    # Still as the change left it.
    assert changed_later(change, (locked, swim)) is False
    # A later change skipped it.
    assert changed_later(change, (dataclasses.replace(locked, status="skipped"), swim)) is True
    # A later change set it back as before the change.
    assert changed_later(change, (ride, swim)) is True


def test_a_session_added_and_later_changed(three: LoadedMethodology) -> None:
    ride, swim = week_of_two(three)
    added = dataclasses.replace(ride, id=an_id(3), origin="manual", locked=True)
    change = Change(before=(), after=(added,))

    assert changed_later(change, (ride, swim, added)) is False
    assert changed_later(change, (ride, swim, dataclasses.replace(added, status="deleted")))


def test_a_session_of_a_change_the_week_does_not_hold_is_a_fault(
    three: LoadedMethodology,
) -> None:
    ride, swim = week_of_two(three)
    change = Change(before=(ride,), after=(dataclasses.replace(ride, locked=True),))
    with pytest.raises(LookupError, match="not among the week's sessions"):
        changed_later(change, (swim,))


# --- takes_revert -------------------------------------------------------------------------


def test_whether_a_change_takes_a_revert_now(three: LoadedMethodology) -> None:
    ride, swim = week_of_two(three)
    ride_skipped = dataclasses.replace(ride, status="skipped")
    swim_skipped = dataclasses.replace(swim, status="skipped")
    on_ride = Change(before=(ride,), after=(ride_skipped,))
    on_swim = Change(before=(swim,), after=(swim_skipped,))
    changes = {A: on_ride, B: on_swim}
    editing = editing_of(three, changes=changes)

    now = (ride_skipped, swim_skipped)
    assert takes_revert(A, now, editing) is None
    assert takes_revert(B, now, editing) == "past_change"
    assert takes_revert(C, now, editing) == "no_such_change"
    assert takes_revert(A, (ride, swim_skipped), editing) == "already_as_before"


def test_a_list_apply_refuses_leaves_no_change_to_revert(three: LoadedMethodology) -> None:
    ride, swim = week_of_two(three)
    week = (ride, swim)
    # The swim of Monday has passed: the list is refused, and no change is stored.
    assert apply(week, [SkipSession(an_id(2))], editing_of(three)) == Refusal(
        at=0, case="past_session"
    )
    assert takes_revert(A, week, editing_of(three)) == "no_such_change"
