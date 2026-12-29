"""Properties of the benchmark ride in a week (step B2).

A week as the builder makes it, and as an edit finds it, with a benchmark made on the FTP of
a series that is not the week's. The cases worked out by hand are in `test_benchmark.py`.
"""

import dataclasses
from datetime import time
from uuid import UUID

from hypothesis import assume, given
from hypothesis import strategies as st

from app.editing.commands import (
    AddSession,
    ApplyThreshold,
    Held,
    Refusal,
    RegenerateWeek,
    SwapSessions,
    apply,
)
from app.editing.options import SESSION_COMMANDS, options
from app.methodology.benchmark_rides import is_benchmark, shipped
from app.planner.model import PlannedSession, PlannedWeek
from app.planner.week import WeekInputs
from app.validation.violation import Violation
from app.validation.week import WeekContext, validate_week
from tests.strategies import (
    SERIES_FTPS,
    Draw,
    EditCase,
    RedoCase,
    a_benchmark,
    add_command,
    addable,
    edit_cases,
    redo_cases,
    session_command,
)


def violations(case: RedoCase, *more: PlannedSession) -> list[Violation]:
    """What the checks find in the sessions that stand, with those added, against the week
    as the builder took it."""
    editing = case.editing
    given = editing.rebuild
    assert isinstance(given, WeekInputs)
    standing = [one.session for one in case.sessions if one.status == "planned"]
    context = WeekContext(
        methodology=given.methodology,
        windows=given.windows,
        limits=given.limits,
        fitness_before=given.fitness_before,
        before=given.before,
        planned_days=given.week.planned_days,
        events=given.events,
    )
    return validate_week(PlannedWeek(editing.week, editing.phase, (*standing, *more)), context)


def a_place(draw: Draw, case: RedoCase) -> PlannedSession:
    day = draw(st.sampled_from(case.editing.week.days))
    start = draw(st.sampled_from([time(5, 0), time(12, 0), time(18, 0)]))
    return a_benchmark(day, start, draw(SERIES_FTPS), case.editing.snapshot)


@given(redo_cases(), st.data())
def test_a_series_ftp_breaks_nothing_and_thresholds_applied_leave_its_watts(
    case: RedoCase, data: st.DataObject
) -> None:
    benchmark = a_place(data.draw, case)
    week_ftp = case.editing.snapshot.ftp
    assume(benchmark.snapshot.ftp != week_ftp)

    found = violations(case, benchmark)

    before = violations(case)
    new = [one for one in found if one not in before]
    # Its targets are derived from its own snapshot, it is no key session, and its length,
    # its place on the trainer and a lighter day are held to no template's.
    own_rules = ("S-TARGET", "S-LENGTH", "S-ENV", "W-KEYS", "W-SPACING", "W-EVENT", "W-DOUBLE")
    assert [one for one in new if one.invariant in own_rules] == []
    # Whatever another hour and a quarter of easy riding breaks there, it breaks on the
    # week's own FTP just the same: the series' changes nothing.
    if week_ftp is not None:
        same_ride = a_benchmark(
            benchmark.day, benchmark.start, round(week_ftp), case.editing.snapshot
        )
        assert found == violations(case, same_ride)

    held = Held(UUID(int=900), benchmark, "Benchmark ride", "manual", True, "planned")
    answer = apply((*case.sessions, held), [ApplyThreshold()], case.editing)

    # As without it: applied to the others, or refused as it was.
    alone = apply(case.sessions, [ApplyThreshold()], case.editing)
    if isinstance(answer, Refusal):
        assert answer == alone
    else:
        assert answer == (*alone, held) if isinstance(alone, tuple) else False


@given(redo_cases(), st.booleans(), st.data())
def test_a_week_made_again_keeps_the_benchmark(
    case: RedoCase, locked: bool, data: st.DataObject
) -> None:
    held = Held(
        UUID(int=900), a_place(data.draw, case), "Benchmark ride", "manual", locked, "planned"
    )
    stored = (*case.sessions, held)

    answer = apply(stored, [RegenerateWeek()], case.editing)

    if isinstance(answer, Refusal):
        assert answer.case in {"no_day_left", "week_not_made", "changes_nothing"}
        return
    assert answer[len(case.sessions)] == held
    assert not any(is_benchmark(one.session.template_id) for one in answer[len(stored) :])


@given(edit_cases(benchmark=True), st.data())
def test_a_kind_listed_is_applied_and_one_not_listed_is_refused_beside_a_benchmark(
    case: EditCase, data: st.DataObject
) -> None:
    found = options(case.sessions, case.editing, {})
    offered = case.editing.benchmark is not None and "bike" in case.editing.sports
    assert [one.id for one in found.templates if is_benchmark(one.id)] == (
        [shipped().ride.id] if offered else []
    )
    held_by_id = {one.id: one for one in case.sessions}
    phase = case.editing.methodology.phase(case.editing.phase)
    every_template = [
        *(one.id for one in phase.key_sessions.templates),
        *(one.id for one in phase.fill_sessions.templates),
        shipped().ride.id,
    ]
    changeable = [one.id for one in found.sessions if "move_session" in one.takes]
    for one in found.sessions:
        stored = held_by_id[one.id]
        others = [other for other in changeable if other != one.id]
        for kind in SESSION_COMMANDS:
            command = session_command(data.draw, kind, one, found, stored, others, every_template)
            if command is None:
                continue
            answer = apply(case.sessions, [command], case.editing)
            if kind in one.takes:
                named = [stored] + (
                    [held_by_id[command.other]] if isinstance(command, SwapSessions) else []
                )
                assert not isinstance(answer, Refusal) or (
                    answer.case == "changes_nothing"
                    and all(n.origin == "manual" and n.locked for n in named)
                ), (kind, answer)
            else:
                assert isinstance(answer, Refusal), (kind, answer)


@given(edit_cases(benchmark=True), st.data())
def test_a_session_added_from_the_options_is_applied_beside_a_benchmark(
    case: EditCase, data: st.DataObject
) -> None:
    found = options(case.sessions, case.editing, {})
    if not found.adds:
        return
    # The benchmark itself, when it is offered, then whatever is drawn.
    day = next(one.day for one in found.days if one.open)
    ride = AddSession(day, time(5, 0), shipped().ride.id, None, None)
    answer = apply(case.sessions, [ride], case.editing)
    if any(is_benchmark(one.id) for one in found.templates):
        assert isinstance(answer, tuple), answer
        assert case.editing.benchmark is not None
        assert answer[-1].session.snapshot == dataclasses.replace(
            case.editing.snapshot, ftp=float(case.editing.benchmark[1])
        )
    else:
        assert isinstance(answer, Refusal), answer
    templates = addable(found)
    if templates:
        drawn = apply(case.sessions, [add_command(data.draw, found, templates)], case.editing)
        assert not isinstance(drawn, Refusal), drawn
