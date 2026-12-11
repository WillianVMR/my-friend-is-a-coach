"""Properties of the commands that edit a week (spec 12.1, step 11 of stage 3).

Drawn by `tests.strategies.edit_cases`: a week with legs of bricks and every sport,
its sessions' flags and statuses, a today in or around it, and one to four commands,
some naming sessions and templates that exist and some that do not.
"""

from hypothesis import given

from app.editing.commands import SENTENCES, AddSession, Refusal, apply
from app.planner.model import PlannedHrCeiling, flat_steps
from app.planner.targets import hr_ceiling_beats
from tests.planner.templates import template_of
from tests.strategies import EditCase, edit_cases


@given(edit_cases())
def test_apply_answers_and_never_raises(case: EditCase) -> None:
    answer = apply(case.sessions, case.commands, case.editing)

    if isinstance(answer, Refusal):
        assert answer.case in SENTENCES
        assert 0 <= answer.at < max(len(case.commands), 1)
        return
    week = case.editing.week
    stored = case.sessions
    added = sum(isinstance(command, AddSession) for command in case.commands)
    assert len(answer) == len(stored) + added
    # Every session given is there once, in its order, with its id.
    assert [one.id for one in answer[: len(stored)]] == [one.id for one in stored]
    assert all(one.id is None for one in answer[len(stored) :])
    for before, after in zip(stored, answer, strict=False):
        if before.session.day < case.editing.today or before.status == "deleted":
            assert after == before
    for one in answer:
        assert week.first_day <= one.session.day <= week.last_day
    assert answer != stored


@given(edit_cases())
def test_apply_is_the_same_on_the_same_inputs(case: EditCase) -> None:
    assert apply(case.sessions, case.commands, case.editing) == apply(
        case.sessions, case.commands, case.editing
    )


@given(edit_cases(hr_ceiling=True))
def test_a_key_session_of_a_template_with_a_heart_rate_ceiling_carries_it_through(
    case: EditCase,
) -> None:
    # The Norwegian step of stage 3: a session a command makes anew (a replace, a
    # resize, a change of level, an add) is made by the planner's `key_session`, so a
    # key session of a template with a ceiling has it on every work step, against the
    # editing's snapshot, and a session moved, swapped or locked keeps its steps.
    answer = apply(case.sessions, case.commands, case.editing)
    if isinstance(answer, Refusal):
        return
    phase = case.editing.methodology.phase(case.editing.phase)
    ceilings = {one.id: one.hr_ceiling for one in phase.key_sessions.templates if one.hr_ceiling}
    assert ceilings, "every drawn file has a key template of the bike or the run"
    for held in answer:
        session = held.session
        ceiling = ceilings.get(template_of(session)) if session.key else None
        if ceiling is None:
            continue
        beats = hr_ceiling_beats(session.sport, ceiling.below_lthr, session.snapshot)
        expected = PlannedHrCeiling(below_lthr=ceiling.below_lthr, beats=beats)
        for one in flat_steps(session.steps):
            assert one.hr_ceiling == (expected if one.kind == "work" else None)
