"""Properties of the heart rate ceiling in the plan (the Norwegian step of stage 3).

Drawn by `tests.strategies`: sessions with ceilings (`sessions(hr_ceiling=True)`),
weeks of any sports on the shipped files and on made-up files
(`sports_week_inputs`), and the same weeks on files with a ceiling on their key
templates of the bike and the run (`sports_week_inputs(hr_ceiling=True)`,
`hr_ceilinged`). Every number in them is made up.
"""

import json
from dataclasses import replace
from datetime import timedelta

from hypothesis import given

from app.planner.model import (
    PlannedHrCeiling,
    PlannedRepeat,
    PlannedSession,
    PlannedStep,
    flat_steps,
)
from app.planner.stored import (
    snapshot_from_json,
    snapshot_to_json,
    steps_from_json,
    steps_to_json,
)
from app.planner.targets import hr_ceiling_beats
from app.planner.week import BuiltWeek, Refusal, WeekInputs, build_week
from app.validation.week import validate_week
from tests.planner.reference import context_of
from tests.planner.templates import template_of
from tests.strategies import (
    A_MONDAY,
    BELOW_LTHR,
    LTHRS,
    hr_ceilinged,
    sessions,
    shown_pyramidal,
    sports_week_inputs,
)

DAYS = [A_MONDAY + timedelta(days=offset) for offset in range(7)]


def _through_json(value: object) -> object:
    return json.loads(json.dumps(value))


@given(sessions(DAYS, hr_ceiling=True))
def test_stored_steps_and_snapshots_with_ceilings_come_back_as_they_were(
    session: PlannedSession,
) -> None:
    assert steps_from_json(_through_json(steps_to_json(session.steps))) == session.steps
    assert snapshot_from_json(_through_json(snapshot_to_json(session.snapshot))) == (
        session.snapshot
    )


def _with_snapshot(answer: BuiltWeek, inputs: WeekInputs) -> BuiltWeek:
    sessions = tuple(replace(one, snapshot=inputs.snapshot) for one in answer.week.sessions)
    return replace(answer, week=replace(answer.week, sessions=sessions))


@given(sports_week_inputs(), LTHRS)
def test_on_a_file_without_a_ceiling_the_runs_lthr_changes_nothing_but_the_snapshot(
    inputs: WeekInputs, run_lthr: float
) -> None:
    # The drawn file (the shipped Polarized or a made-up one) and the shipped
    # Pyramidal in its place: no ceiling in any.
    for methodology in (inputs.methodology, shown_pyramidal()):
        plain = replace(inputs, methodology=methodology)
        with_run = replace(plain, snapshot=replace(plain.snapshot, run_lthr=run_lthr))
        without, with_it = build_week(plain), build_week(with_run)
        if isinstance(without, Refusal):
            assert with_it == without
            continue
        assert isinstance(with_it, BuiltWeek)
        assert _with_snapshot(with_it, plain) == without
        for one in with_it.week.sessions:
            assert one.snapshot.run_lthr == run_lthr
            assert "hr_ceiling" not in json.dumps(steps_to_json(one.steps))


def _ceilings_of(session: PlannedSession) -> list[tuple[str, PlannedHrCeiling | None]]:
    return [(one.kind, one.hr_ceiling) for one in flat_steps(session.steps)]


@given(sports_week_inputs(hr_ceiling=True))
def test_a_week_on_a_file_with_ceilings_passes_every_check_and_carries_them(
    inputs: WeekInputs,
) -> None:
    answer = build_week(inputs)
    if not isinstance(answer, BuiltWeek):
        return

    assert validate_week(answer.week, context_of(inputs)) == []
    templates = {
        one.id: one for one in inputs.methodology.phase(answer.week.phase).key_sessions.templates
    }
    for session in answer.week.sessions:
        template = templates.get(template_of(session)) if session.key else None
        ceiling = None if template is None else template.hr_ceiling
        if ceiling is None:
            assert {held for _, held in _ceilings_of(session)} == {None}
            continue
        held = PlannedHrCeiling(
            below_lthr=ceiling.below_lthr,
            beats=hr_ceiling_beats(session.sport, ceiling.below_lthr, session.snapshot),
        )
        assert held.beats is not None
        for kind, one in _ceilings_of(session):
            assert one == (held if kind == "work" else None)


def _plain(session: PlannedSession) -> PlannedSession:
    def plain(one: PlannedStep) -> PlannedStep:
        return replace(one, hr_ceiling=None)

    return replace(
        session,
        steps=tuple(
            PlannedRepeat(item.count, tuple(plain(one) for one in item.steps))
            if isinstance(item, PlannedRepeat)
            else plain(item)
            for item in session.steps
        ),
    )


@given(sports_week_inputs(), BELOW_LTHR)
def test_a_ceiling_changes_nothing_of_a_week_but_the_ceilings(
    inputs: WeekInputs, below: int
) -> None:
    without = build_week(inputs)
    with_them = build_week(replace(inputs, methodology=hr_ceilinged(inputs.methodology, below)))
    if isinstance(without, Refusal):
        assert with_them == without
        return
    assert isinstance(with_them, BuiltWeek)
    sessions = tuple(_plain(one) for one in with_them.week.sessions)
    assert replace(with_them, week=replace(with_them.week, sessions=sessions)) == without
