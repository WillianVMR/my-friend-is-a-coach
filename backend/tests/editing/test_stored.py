"""The stored shapes of a change to a week (spec 12.2, step 11 of stage 3).

Every form is written out by hand from the definition in `app.editing.stored`;
the properties read back what was written, through JSON text as a JSONB column
holds it, for commands, sessions and violations drawn by the strategies of the
commands and the preview.
"""

import json
from dataclasses import replace
from datetime import date, time
from typing import Any
from uuid import UUID

import pytest
from hypothesis import given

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
    Refusal,
    RegenerateWeek,
    ReplaceSession,
    ResizeSession,
    RevertChange,
    SkipSession,
    SwapSessions,
    UnlockSession,
    WriteSessions,
    apply,
)
from app.editing.preview import side
from app.editing.stored import (
    COMMAND_TYPES,
    change_from_json,
    command_from_json,
    command_to_json,
    held_from_json,
    held_to_json,
    violation_from_json,
    violation_to_json,
)
from app.planner.model import PlannedHrCeiling, PlannedSession, PlannedStep, Snapshot, Written
from app.planner.written import parse_session
from app.validation.violation import Where, violation
from tests.strategies import EditCase, PreviewCase, edit_cases, preview_cases

ONE = UUID(int=1)
TWO = UUID(int=2)


def through_json(data: Any) -> Any:
    """What a JSONB column gives back of `data`."""
    return json.loads(json.dumps(data))


# --- commands -----------------------------------------------------------------------------

# The coach's draft (step C4 of the coach): a run of 40 min it wrote.
DRAFTED = {
    "day": "2027-01-21",
    "start": "07:00",
    "sport": "run",
    "environment": "outdoor",
    "title": "Coach's run",
    "purpose": "Aerobic volume.",
    "steps": [{"kind": "work", "seconds": 2_400, "anchor": "threshold_pace", "range": [0.8, 0.9]}],
    "long": False,
}

COMMANDS: list[tuple[Command, dict[str, Any]]] = [
    (
        MoveSession(session=ONE, day=date(2027, 1, 20), start=time(18, 0)),
        {
            "type": "move_session",
            "session": "00000000-0000-0000-0000-000000000001",
            "day": "2027-01-20",
            "start": "18:00:00",
        },
    ),
    (
        SwapSessions(one=ONE, other=TWO),
        {
            "type": "swap_sessions",
            "one": "00000000-0000-0000-0000-000000000001",
            "other": "00000000-0000-0000-0000-000000000002",
        },
    ),
    (
        ReplaceSession(session=ONE, template="bike_vo2max", level=2),
        {
            "type": "replace_session",
            "session": "00000000-0000-0000-0000-000000000001",
            "template": "bike_vo2max",
            "level": 2,
        },
    ),
    (
        ReplaceSession(session=ONE, template="bike_endurance_trainer", level=None),
        {
            "type": "replace_session",
            "session": "00000000-0000-0000-0000-000000000001",
            "template": "bike_endurance_trainer",
            "level": None,
        },
    ),
    (
        ResizeSession(session=ONE, seconds=3_600),
        {
            "type": "resize_session",
            "session": "00000000-0000-0000-0000-000000000001",
            "seconds": 3600,
        },
    ),
    (
        ChangeLevel(session=TWO, level=0),
        {"type": "change_level", "session": "00000000-0000-0000-0000-000000000002", "level": 0},
    ),
    (
        SkipSession(session=ONE),
        {"type": "skip_session", "session": "00000000-0000-0000-0000-000000000001"},
    ),
    (
        DeleteSession(session=ONE),
        {"type": "delete_session", "session": "00000000-0000-0000-0000-000000000001"},
    ),
    (
        LockSession(session=ONE),
        {"type": "lock_session", "session": "00000000-0000-0000-0000-000000000001"},
    ),
    (
        UnlockSession(session=ONE),
        {"type": "unlock_session", "session": "00000000-0000-0000-0000-000000000001"},
    ),
    (
        AddSession(
            day=date(2027, 1, 21),
            start=time(6, 30, 15),
            template="run_endurance_outdoor",
            level=None,
            seconds=2_700,
        ),
        {
            "type": "add_session",
            "day": "2027-01-21",
            "start": "06:30:15",
            "template": "run_endurance_outdoor",
            "level": None,
            "seconds": 2700,
        },
    ),
    (
        RevertChange(change=TWO),
        {"type": "revert_change", "change": "00000000-0000-0000-0000-000000000002"},
    ),
    # Step 14 of stage 3: two commands that name nothing, stored as their type alone.
    (RegenerateWeek(), {"type": "regenerate_week"}),
    (ApplyThreshold(), {"type": "apply_threshold"}),
    (
        WriteSessions(remove=(UUID(int=3),), add=(parse_session(DRAFTED),), remove_all=True),
        {
            "type": "write_sessions",
            "remove": [str(UUID(int=3))],
            "add": [DRAFTED],
            "remove_all": True,
        },
    ),
]


def test_every_command_has_its_example() -> None:
    assert {type(command) for command, _ in COMMANDS} == set(COMMAND_TYPES.values())


@pytest.mark.parametrize(("command", "stored"), COMMANDS)
def test_a_command_is_stored_with_its_type_and_fields(
    command: Command, stored: dict[str, Any]
) -> None:
    assert command_to_json(command) == stored
    assert command_from_json(through_json(stored)) == command


@pytest.mark.parametrize(
    "stored",
    [
        {"type": "teleport_session", "session": "00000000-0000-0000-0000-000000000001"},
        {"session": "00000000-0000-0000-0000-000000000001"},
        {"type": "skip_session"},
        {"type": "skip_session", "session": "00000000-0000-0000-0000-000000000001", "day": None},
        {"type": "skip_session", "session": 1},
        {"type": "resize_session", "session": "00000000-0000-0000-0000-000000000001"},
        {
            "type": "resize_session",
            "session": "00000000-0000-0000-0000-000000000001",
            "seconds": 3600.0,
        },
        {
            "type": "resize_session",
            "session": "00000000-0000-0000-0000-000000000001",
            "seconds": True,
        },
        {
            "type": "move_session",
            "session": "00000000-0000-0000-0000-000000000001",
            "day": "2027-01-20",
            "start": "18:00",
        },
        {
            "type": "change_level",
            "session": "00000000-0000-0000-0000-000000000001",
            "level": None,
        },
        "skip_session",
        {"type": "revert_change"},
        {"type": "revert_change", "change": 2},
        {"type": "revert_change", "change": "not-an-id"},
        {"type": "revert_change", "session": "00000000-0000-0000-0000-000000000002"},
        {
            "type": "revert_change",
            "change": "00000000-0000-0000-0000-000000000002",
            "session": "00000000-0000-0000-0000-000000000001",
        },
    ],
)
def test_a_command_of_another_shape_is_refused(stored: Any) -> None:
    with pytest.raises(ValueError, match=r"."):  # each shape has its own sentence
        command_from_json(stored)


@given(edit_cases())
def test_every_command_reads_back_as_it_was_written(case: EditCase) -> None:
    for command in case.commands:
        assert command_from_json(through_json(command_to_json(command))) == command


# --- held sessions ------------------------------------------------------------------------

SWIM = Held(
    id=ONE,
    session=PlannedSession(
        day=date(2027, 1, 19),
        start=time(7, 0),
        sport="swim",
        environment="pool",
        template_id="swim_endurance_pool",
        level=None,
        key=False,
        reason="fill",
        category="low",
        steps=(
            PlannedStep(
                kind="work",
                seconds=1_800,
                anchor="css",
                range=(8.0, 12.0),
                power_equivalent=None,
                # CSS 100 + 8 and + 12 (`targets.resolve`).
                resolved=(108, 112),
            ),
        ),
        load=20.5,
        snapshot=Snapshot(ftp=None, lthr=None, css=100.0),
        brick=None,
    ),
    title="Endurance swim in the pool",
    origin="manual",
    locked=True,
    status="skipped",
)
SWIM_STORED = {
    "id": "00000000-0000-0000-0000-000000000001",
    "day": "2027-01-19",
    "start": "07:00:00",
    "title": "Endurance swim in the pool",
    "origin": "manual",
    "locked": True,
    "status": "skipped",
    "session": {
        "sport": "swim",
        "environment": "pool",
        "template_id": "swim_endurance_pool",
        "level": None,
        "key": False,
        "reason": "fill",
        "category": "low",
        "steps": [
            {
                "kind": "work",
                "seconds": 1800,
                "anchor": "css",
                "offset": [8.0, 12.0],
                "power_equivalent": None,
                "resolved": [108, 112],
            }
        ],
        "load": 20.5,
        "snapshot": {"ftp": None, "lthr": None, "css": 100.0},
        "brick": None,
    },
}


def test_a_held_session_is_stored_in_the_form_the_token_hashes() -> None:
    assert held_to_json(SWIM) == SWIM_STORED
    assert held_from_json(through_json(SWIM_STORED)) == SWIM


def test_an_added_session_is_stored_with_a_null_id() -> None:
    added = Held(
        id=None,
        session=SWIM.session,
        title=SWIM.title,
        origin="manual",
        locked=True,
        status="planned",
    )
    stored = {**SWIM_STORED, "id": None, "status": "planned"}

    assert held_to_json(added) == stored
    assert held_from_json(through_json(stored)) == added


def test_a_held_run_with_a_heart_rate_ceiling_is_stored_with_it_and_read_back() -> None:
    # The Norwegian step of stage 3: the stored shapes of a held session go through
    # `steps_to_json` and `snapshot_to_json`, so a work step's ceiling and the run's
    # LTHR are carried through. A run's LTHR of 170 less 5 is 165 bpm.
    work = PlannedStep(
        kind="work",
        seconds=180,
        anchor="threshold_pace",
        range=(1.0, 1.05),
        power_equivalent=None,
        # 270 / 1.05 = 257.14 -> 257 and 270 / 1.0 = 270 s/km.
        resolved=(257, 270),
        hr_ceiling=PlannedHrCeiling(below_lthr=5, beats=165),
    )
    run = Held(
        id=ONE,
        session=replace(
            SWIM.session,
            sport="run",
            environment="outdoor",
            template_id="run_made_up_repeats",
            key=True,
            reason="key",
            category="high",
            steps=(work,),
            snapshot=Snapshot(ftp=None, lthr=None, threshold_pace=270.0, run_lthr=170.0),
        ),
        title="Made-up run repeats",
        origin="manual",
        locked=True,
        status="planned",
    )

    stored = held_to_json(run)

    assert stored["session"]["steps"][0]["hr_ceiling"] == {"below_lthr": 5, "beats": 165}
    assert stored["session"]["snapshot"]["run_lthr"] == 170.0
    assert held_from_json(through_json(stored)) == run


# Step C4 of the coach: the same swim as the coach would write it, with no template.
WRITTEN_SWIM = Held(
    id=ONE,
    session=replace(
        SWIM.session,
        template_id=None,
        written=Written(title="Easy half hour", purpose="Loose swimming after the long ride."),
    ),
    title="Easy half hour",
    origin="coach",
    locked=False,
    status="planned",
)
WRITTEN_STORED = {
    **SWIM_STORED,
    "title": "Easy half hour",
    "origin": "coach",
    "locked": False,
    "status": "planned",
    "session": {
        **SWIM_STORED["session"],  # type: ignore[dict-item]
        "template_id": None,
        "written": {"title": "Easy half hour", "purpose": "Loose swimming after the long ride."},
    },
}


def test_a_written_session_is_stored_with_its_text_and_read_back() -> None:
    assert held_to_json(WRITTEN_SWIM) == WRITTEN_STORED
    assert held_from_json(through_json(WRITTEN_STORED)) == WRITTEN_SWIM


def test_a_session_of_a_template_is_stored_without_written_as_before() -> None:
    # Its stored form, which the preview's token hashes, is what it was before step C4.
    assert "written" not in held_to_json(SWIM)["session"]


def test_a_written_session_added_from_the_coachs_draft_has_no_id_and_no_lock() -> None:
    added = replace(WRITTEN_SWIM, id=None)
    assert held_from_json(through_json(held_to_json(added))) == added


@pytest.mark.parametrize(
    "stored",
    [
        # A written session with no text, a text with a key too many, a template with one.
        {**WRITTEN_STORED, "session": {**SWIM_STORED["session"], "template_id": None}},  # type: ignore[dict-item]
        {
            **WRITTEN_STORED,
            "session": {
                **WRITTEN_STORED["session"],  # type: ignore[dict-item]
                "written": {"title": "A", "purpose": "B", "more": 1},
            },
        },
        {**WRITTEN_STORED, "session": {**WRITTEN_STORED["session"], "template_id": "x"}},  # type: ignore[dict-item]
        # The coach's origin on a session of a template, and the other way round.
        {**SWIM_STORED, "origin": "coach"},
        {**WRITTEN_STORED, "origin": "manual"},
    ],
)
def test_a_written_session_of_another_shape_is_refused(stored: Any) -> None:
    with pytest.raises(ValueError, match=r"."):
        held_from_json(stored)


@pytest.mark.parametrize(
    "stored",
    [
        {key: value for key, value in SWIM_STORED.items() if key != "title"},
        {**SWIM_STORED, "more": 1},
        {**SWIM_STORED, "origin": "chat"},
        {**SWIM_STORED, "status": "done"},
        {**SWIM_STORED, "locked": 1},
        {**SWIM_STORED, "start": "07:00"},
        {**SWIM_STORED, "session": {**SWIM_STORED["session"], "load": "20.5"}},  # type: ignore[dict-item]
        {**SWIM_STORED, "session": {**SWIM_STORED["session"], "level": 1.0}},  # type: ignore[dict-item]
        {**SWIM_STORED, "session": {**SWIM_STORED["session"], "sport": "ski"}},  # type: ignore[dict-item]
    ],
)
def test_a_held_session_of_another_shape_is_refused(stored: Any) -> None:
    with pytest.raises(ValueError, match=r"."):  # each shape has its own sentence
        held_from_json(stored)


@given(edit_cases())
def test_every_session_reads_back_as_it_was_written(case: EditCase) -> None:
    answer = apply(case.sessions, case.commands, case.editing)
    after = () if isinstance(answer, Refusal) else answer
    for one in (*case.sessions, *after):
        assert held_from_json(through_json(held_to_json(one))) == one


# --- a change's two columns ----------------------------------------------------------------


def test_a_change_reads_back_from_its_two_columns() -> None:
    planned = Held(
        id=TWO,
        session=SWIM.session,
        title=SWIM.title,
        origin="manual",
        locked=True,
        status="planned",
    )
    before = [{**SWIM_STORED, "status": "planned"}]
    after = [
        SWIM_STORED,
        {**SWIM_STORED, "id": "00000000-0000-0000-0000-000000000002", "status": "planned"},
    ]

    assert change_from_json(through_json(before), through_json(after)) == Change(
        before=(Held(SWIM.id, SWIM.session, SWIM.title, "manual", True, "planned"),),
        after=(SWIM, planned),
    )
    assert change_from_json([], []) == Change(before=(), after=())


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ({"one": SWIM_STORED}, [SWIM_STORED]),
        ([SWIM_STORED], None),
        ([SWIM_STORED], [{**SWIM_STORED, "more": 1}]),
        # An added session is stored with the id of its row.
        ([], [{**SWIM_STORED, "id": None, "status": "planned"}]),
        # The after names the before's sessions first.
        (
            [SWIM_STORED],
            [{**SWIM_STORED, "id": "00000000-0000-0000-0000-000000000002"}],
        ),
        ([SWIM_STORED, SWIM_STORED], [SWIM_STORED, SWIM_STORED]),
    ],
)
def test_a_change_of_another_shape_is_refused(before: Any, after: Any) -> None:
    with pytest.raises(ValueError, match=r"."):  # each shape has its own sentence
        change_from_json(before, after)


# --- violations ---------------------------------------------------------------------------


def test_a_violation_is_stored_with_its_place_and_whether_it_is_new() -> None:
    one = violation(
        "S-TARGET",
        "low_watts_not_derived",
        Where(
            week_first_day=date(2027, 1, 18), day=date(2027, 1, 20), start=time(7, 0), step=(1, 0)
        ),
        measured=140.0,
        bound=125.0,
    )
    stored = {
        "invariant": "S-TARGET",
        "case": "low_watts_not_derived",
        "where": {"week": "2027-01-18", "day": "2027-01-20", "start": "07:00:00", "step": [1, 0]},
        "new": True,
    }

    assert violation_to_json(one, True) == stored
    found = violation_from_json(through_json(stored))
    assert (found.invariant, found.case, found.where, found.new) == (
        one.invariant,
        one.case,
        one.where,
        True,
    )
    # No measured number is kept; the sentence is the case's.
    assert found.sentence == one.sentence


def test_a_violation_of_the_week_has_no_day_start_or_step() -> None:
    one = violation("W-DIST", "low_above_max", Where(week_first_day=date(2027, 1, 18)))

    assert violation_to_json(one, False) == {
        "invariant": "W-DIST",
        "case": "low_above_max",
        "where": {"week": "2027-01-18", "day": None, "start": None, "step": None},
        "new": False,
    }


@pytest.mark.parametrize(
    "stored",
    [
        {
            "invariant": "S-TARGET",
            "case": "no_such_case",
            "where": {"week": "2027-01-18", "day": None, "start": None, "step": None},
            "new": False,
        },
        {
            "invariant": "W-DIST",
            "case": "low_above_max",
            "where": {"week": "2027-01-18", "day": None, "start": None},
            "new": False,
        },
        {
            "invariant": "W-DIST",
            "case": "low_above_max",
            "where": {"week": "2027-01-18", "day": None, "start": None, "step": None},
            "new": "no",
        },
    ],
)
def test_a_violation_of_another_shape_is_refused(stored: Any) -> None:
    with pytest.raises(ValueError, match=r"."):  # each shape has its own sentence
        violation_from_json(stored)


@given(preview_cases())
def test_every_violation_reads_back_as_it_was_written(case: PreviewCase) -> None:
    for at, one in enumerate(side(case.sessions, case.checked).violations):
        new = at % 2 == 0
        found = violation_from_json(through_json(violation_to_json(one, new)))
        assert (found.invariant, found.case, found.where, found.new, found.sentence) == (
            one.invariant,
            one.case,
            one.where,
            new,
            one.sentence,
        )
